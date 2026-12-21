"""Tests for license_check.py, gen_client.py and key_scan.py (offline; a local mock server stands in for the API).

Run: python3 -m unittest discover -s tests -v
"""

import http.server
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from contextlib import redirect_stdout, redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "kr-public-data", "scripts")
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, SCRIPTS)

import gen_client  # noqa: E402
import key_scan  # noqa: E402
import license_check  # noqa: E402

FAKE_KEY = "FAKEkey+with/slash=and%sign0123456789"  # not a real key; has characters that need encoding


class LicenseTests(unittest.TestCase):
    def test_types_and_uses(self):
        c = license_check.classify
        self.assertEqual(c("이용허락범위 제한 없음")["verdict"], "ALLOW")
        self.assertEqual(c("공공누리 제0유형")["verdict"], "ALLOW")
        r1 = c("공공저작물 : 출처표시 (제 1유형)")
        self.assertEqual(r1["verdict"], "ALLOW")
        self.assertEqual(r1["attribution"], "required")
        self.assertEqual(c("제2유형: 출처표시 + 상업적 이용금지")["verdict"], "DENY")
        self.assertEqual(c("제2유형", use="noncommercial")["verdict"], "ALLOW")
        self.assertEqual(c("제3유형: 출처표시 + 변경금지")["verdict"], "DENY")
        self.assertEqual(c("제3유형", modify=False)["verdict"], "ALLOW")
        self.assertEqual(c("제4유형", use="noncommercial", modify=False)["verdict"], "ALLOW")
        self.assertEqual(c("제4유형", use="noncommercial")["verdict"], "DENY")
        self.assertEqual(c("KOGL Type 2")["verdict"], "DENY")
        self.assertEqual(c("")["verdict"], "HOLD")
        self.assertEqual(c("something else")["verdict"], "HOLD")
        self.assertEqual(c("공공누리 AI유형 (AI 학습 한정)")["verdict"], "HOLD")

    def test_most_restrictive_wins_and_third_party_holds(self):
        self.assertEqual(license_check.classify("제1유형, 제2유형")["verdict"], "DENY")
        r = license_check.classify("제3자 권리 포함 : 저작권 표시, 공공저작물 : 출처표시 (제 1유형)")
        self.assertEqual(r["verdict"], "HOLD")
        self.assertTrue(r["flags"]["third_party_rights"])
        self.assertNotIn("kogl3", r["types"])  # '제3자' must not be read as 제3유형

    def test_html_jsonld_and_fallback(self):
        with open(os.path.join(FIX, "dataset_free.html"), encoding="utf-8") as fh:
            info = license_check.dataset_info_from_html(fh.read())
        self.assertEqual(info["license_text"], "이용허락범위 제한 없음")
        self.assertEqual(info["provider"], "예제 공공기관")
        line = license_check.attribution_line(info)
        self.assertIn("data.go.kr", line["ko"])
        with open(os.path.join(FIX, "dataset_nojsonld.html"), encoding="utf-8") as fh:
            info2 = license_check.dataset_info_from_html(fh.read())
        self.assertIn("제 2유형", info2["license_text"])

    def test_lookup_uses_fetcher_without_network(self):
        calls = []

        def fake_fetch(url, timeout=15):
            calls.append(url)
            if url.endswith("openapi.do"):
                raise license_check.FetchError("404")
            with open(os.path.join(FIX, "dataset_thirdparty.html"), encoding="utf-8") as fh:
                return fh.read()

        info = license_check.lookup("90000002", fetcher=fake_fetch, pause=0)
        self.assertEqual(info["dataset_id"], "90000002")
        self.assertEqual(len(calls), 2)
        self.assertEqual(license_check.classify(info["license_text"])["verdict"], "HOLD")

    def test_candidate_urls(self):
        urls = license_check.candidate_urls("https://www.data.go.kr/data/90000001/fileData.do?x=1")
        self.assertEqual(urls[0], "https://www.data.go.kr/data/90000001/fileData.do")
        self.assertEqual(len(urls), 3)
        with self.assertRaises(ValueError):
            license_check.candidate_urls("https://example.com/data/1/openapi.do")

    def test_cli_exit_codes(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(license_check.main(["--html", os.path.join(FIX, "dataset_free.html")]), 0)
            self.assertEqual(license_check.main(["--html", os.path.join(FIX, "dataset_thirdparty.html"), "--json"]), 3)
            self.assertEqual(license_check.main(["--html", os.path.join(FIX, "dataset_nojsonld.html")]), 4)

    def test_batch_reports_each_dataset_and_strictest_exit(self):
        def page(name):
            with open(os.path.join(FIX, name), encoding="utf-8") as fh:
                return fh.read()

        def fetcher(url):
            if "/11111111/" in url:
                return page("dataset_free.html")
            if "/22222222/" in url:
                return page("dataset_thirdparty.html")
            raise license_check.FetchError("offline")

        check = lambda refs: license_check.check_many(refs, "commercial", True, fetcher=fetcher, pause=0)
        results = check(["11111111", "22222222", "33333333", "not-an-id"])
        self.assertEqual([r["verdict"] for r in results], ["ALLOW", "HOLD", "ERROR", "ERROR"])
        self.assertEqual(license_check.batch_exit_code(results), 3)
        self.assertEqual(license_check.batch_exit_code(check(["11111111", "33333333"])), 2)
        self.assertEqual(license_check.batch_exit_code(check(["11111111"])), 0)
        self.assertEqual(license_check.batch_exit_code(results + [{"verdict": "DENY"}]), 4)
        text = license_check.render_many(results)
        self.assertIn("Checked 4 datasets: ALLOW 1, HOLD 1, DENY 0, ERROR 2", text)
        self.assertIn("[33333333] could not be checked", text)


class MockHandler(http.server.BaseHTTPRequestHandler):
    seen_keys = []
    flaky_calls = {"n": 0}

    def log_message(self, *args):
        pass

    def _send(self, body, ctype="application/json", status=200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        raw_query = parsed.query
        q = urllib.parse.parse_qs(raw_query)
        MockHandler.seen_keys.append(q.get("serviceKey", [None])[0])
        op = parsed.path.rsplit("/", 1)[-1]
        if op == "ok":
            page = int(q.get("pageNo", ["1"])[0])
            items = [{"n": 1}, {"n": 2}] if page == 1 else ([{"n": 3}] if page == 2 else [])
            body = {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."},
                                 "body": {"items": {"item": items}, "totalCount": 3, "pageNo": page}}}
            self._send(json.dumps(body))
        elif op == "xmlok":
            self._send("<response><header><resultCode>00</resultCode><resultMsg>OK</resultMsg></header><body>"
                       "<items><item><a>1</a></item></items><totalCount>1</totalCount></body></response>",
                       "application/xml")
        elif op == "quota":
            self._send("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg>"
                       "<returnAuthMsg>LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR</returnAuthMsg>"
                       "<returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>",
                       "application/xml")
        elif op == "auth":
            self._send("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg>"
                       "<returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR %s</returnAuthMsg>"
                       "<returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"
                       % q.get("serviceKey", [""])[0], "application/xml")
        elif op == "flaky":
            MockHandler.flaky_calls["n"] += 1
            if MockHandler.flaky_calls["n"] == 1:
                self._send(json.dumps({"response": {"header": {"resultCode": "23", "resultMsg": "TOO FAST"}}}))
            else:
                self._send(json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": [{"ok": 1}]}, "totalCount": 1}}}))
        elif op == "nodata":
            self._send(json.dumps({"response": {"header": {"resultCode": "03", "resultMsg": "NODATA_ERROR"}, "body": {}}}))
        elif op == "standard-data-list":
            page = int(q.get("page", ["1"])[0])
            self._send(json.dumps({"page": page, "perPage": 2, "totalCount": 3, "currentCount": 2 if page == 1 else 1,
                                   "data": [{"list_title": "a"}, {"list_title": "b"}] if page == 1 else [{"list_title": "c"}]}))
        elif op == "odauth":
            self._send(json.dumps({"code": -4, "msg": "등록되지 않은 인증키 입니다."}), status=401)
        else:
            self._send("{}", status=404)


class GeneratedClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.tmp = tempfile.mkdtemp(prefix="krpd-test-")
        cls.base = "http://127.0.0.1:%d/svc" % cls.port
        out = os.path.join(cls.tmp, "client_dg.py")
        with redirect_stdout(io.StringIO()):
            rc = gen_client.main(["--base-url", cls.base, "--operation", "ok", "--operation", "xmlok",
                                  "--operation", "quota", "--operation", "auth", "--operation", "flaky",
                                  "--operation", "nodata", "--param", "base_date:required", "--param", "nx:int",
                                  "--extra", "dataType=JSON", "--env-var", "TEST_DG_KEY", "--out", out])
        assert rc == 0
        spec = importlib.util.spec_from_file_location("client_dg", out)
        cls.client = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.client)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        os.environ["TEST_DG_KEY"] = FAKE_KEY
        MockHandler.seen_keys.clear()

    def test_missing_key(self):
        del os.environ["TEST_DG_KEY"]
        with self.assertRaises(self.client.AuthError):
            self.client.ok(base_date="20261127")

    def test_required_param(self):
        with self.assertRaises(self.client.RequestError):
            self.client.ok()

    def test_key_encoded_once_for_both_key_forms(self):
        self.client.ok(base_date="20261127", nx=60)
        os.environ["TEST_DG_KEY"] = urllib.parse.quote(FAKE_KEY, safe="")  # the "Encoding" key form
        self.client.ok(base_date="20261127")
        self.assertEqual(MockHandler.seen_keys, [FAKE_KEY, FAKE_KEY])

    def test_pagination(self):
        items = list(self.client.iter_items("ok", page_size=2, base_date="20261127"))
        self.assertEqual([i["n"] for i in items], [1, 2, 3])

    def test_xml_parsing(self):
        data = self.client.xmlok(base_date="1")
        items, total = self.client.extract_items(data)
        self.assertEqual(items, [{"a": "1"}])
        self.assertEqual(total, 1)

    def test_quota_raises_without_retry(self):
        with self.assertRaises(self.client.QuotaExceeded):
            self.client.quota(base_date="1")
        self.assertEqual(len(MockHandler.seen_keys), 1)

    def test_auth_error_is_masked(self):
        with self.assertRaises(self.client.AuthError) as ctx:
            self.client.auth(base_date="1")
        self.assertNotIn(FAKE_KEY, str(ctx.exception))
        self.assertIn("***", str(ctx.exception))

    def test_transient_retry(self):
        MockHandler.flaky_calls["n"] = 0
        data = self.client.flaky(base_date="1")
        self.assertEqual(self.client.extract_items(data)[0], [{"ok": 1}])
        self.assertEqual(MockHandler.flaky_calls["n"], 2)

    def test_nodata_is_empty(self):
        data = self.client.nodata(base_date="1")
        self.assertEqual(self.client.extract_items(data), ([], None))

    def test_swagger_odcloud_client(self):
        with open(os.path.join(FIX, "odcloud_swagger.json"), encoding="utf-8") as fh:
            doc = json.load(fh)
        doc["host"] = "127.0.0.1:%d" % self.port
        doc["schemes"] = ["http"]
        doc["basePath"] = "/api"
        doc["paths"]["/odauth"] = {"get": {"operationId": "odauth", "parameters": []}}
        sw = os.path.join(self.tmp, "sw.json")
        with open(sw, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        out = os.path.join(self.tmp, "client_od.py")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(gen_client.main(["--from-swagger", sw, "--env-var", "TEST_DG_KEY", "--out", out]), 0)
        spec = importlib.util.spec_from_file_location("client_od", out)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.STYLE, "odcloud")
        titles = [i["list_title"] for i in mod.iter_items("getstandard-data-list", page_size=2)]
        self.assertEqual(titles, ["a", "b", "c"])
        mod.getstandard_data_list(extra={"cond[title::LIKE]": "버스"})
        with self.assertRaises(mod.AuthError):
            mod.odauth()

    def test_generator_rejects_key_in_extra(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(gen_client.main(["--base-url", self.base, "--operation", "ok",
                                              "--extra", "serviceKey=abc"]), 2)

    def test_spec_documentation_fields_stay_inside_generated_comments(self):
        base, ops, title = gen_client.operations_from_swagger({
            "host": "api.example.invalid",
            "info": {"title": "Sample __SOURCE__"},
            "paths": {"/sample": {"get": {"operationId": "sample", "parameters": [
                {"name": "label", "in": "query", "type": "text\nwith a quoted example"},
            ]}}},
        })
        source = "https://example.invalid/docs\nAdditional information"
        python_code = gen_client.render("python", title, source, base, "odcloud", "TEST_DG_KEY", {}, ops)
        compile(python_code, "<generated client>", "exec")
        self.assertIn("Client for Sample __SOURCE__", python_code)
        self.assertIn("label (text with a quoted example)", python_code)
        node_code = gen_client.render("node", title, source, base, "odcloud", "TEST_DG_KEY", {}, ops)
        self.assertIn("// Source: https://example.invalid/docs Additional information\n", node_code)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_node_client(self):
        out = os.path.join(self.tmp, "client.mjs")
        with redirect_stdout(io.StringIO()):
            gen_client.main(["--base-url", self.base, "--operation", "ok", "--operation", "quota",
                             "--operation", "auth", "--param", "base_date:required", "--env-var", "TEST_DG_KEY",
                             "--lang", "node", "--out", out])
        script = os.path.join(self.tmp, "run.mjs")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write("""
import * as c from './client.mjs';
const rows = [];
for await (const it of c.iterItems('ok', { base_date: '1' }, { pageSize: 2 })) rows.push(it.n);
let quota = '', auth = '';
try { await c.quota({ base_date: '1' }); } catch (e) { quota = e.constructor.name; }
try { await c.auth({ base_date: '1' }); } catch (e) { auth = e.constructor.name + '|' + e.message; }
let missing = '';
try { await c.ok({}); } catch (e) { missing = e.constructor.name; }
console.log(JSON.stringify({ rows, quota, auth, missing }));
""")
        env = dict(os.environ, TEST_DG_KEY=urllib.parse.quote(FAKE_KEY, safe=""))
        res = subprocess.run(["node", script], cwd=self.tmp, capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout.strip().splitlines()[-1])
        self.assertEqual(out["rows"], [1, 2, 3])
        self.assertEqual(out["quota"], "QuotaExceeded")
        self.assertTrue(out["auth"].startswith("AuthError|"))
        self.assertNotIn(FAKE_KEY, out["auth"])
        self.assertEqual(out["missing"], "RequestError")
        self.assertIn(FAKE_KEY, MockHandler.seen_keys)


class KeyScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="krpd-scan-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_finds_and_masks(self):
        url_key = urllib.parse.quote(FAKE_KEY, safe="")
        assignment_key = "FAKE" + "abcde0123456789abcde"
        header_key = "FAKE" + "fghij0123456789fghij"
        self.write("a.py", f'URL = "https://apis.data.go.kr/x/y?serviceKey={url_key}&pageNo=1"\n'
                           f'service_key = "{assignment_key}"\n')
        self.write("b.js", f'headers: {{ Authorization: "Infuser {header_key}" }}\n')
        self.write("ok.py", 'key = os.environ["DATA_GO_KR_SERVICE_KEY"]\nserviceKey = "your-service-key-here-xxxxxxxx"\n')
        findings, warnings = key_scan.scan([self.tmp])
        kinds = sorted(f["kind"] for f in findings)
        self.assertEqual(kinds, ["assignment", "infuser-header", "url-param"])
        text = json.dumps(findings)
        for sample_key in (url_key, assignment_key, header_key):
            self.assertNotIn(sample_key, text)

    def test_env_file_rules(self):
        self.write(".env", f"DATA_GO_KR_SERVICE_KEY={FAKE_KEY}\n")
        findings, warnings = key_scan.scan([self.tmp])
        self.assertTrue(warnings)          # .env not ignored
        self.assertTrue(findings)          # and its key is reported
        self.write(".gitignore", ".env\n")
        findings, warnings = key_scan.scan([self.tmp])
        self.assertEqual((findings, warnings), ([], []))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(key_scan.main([self.tmp]), 0)


if __name__ == "__main__":
    unittest.main()
