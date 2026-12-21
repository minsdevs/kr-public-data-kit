#!/usr/bin/env python3
"""License gate for Korean public data (data.go.kr, 공공누리/KOGL).

Reads the license ("이용허락범위") of a data.go.kr dataset and decides whether
your intended use is allowed:

  ALLOW  - every license term present permits the use
  HOLD   - a human must check (third-party rights, AI-only type, unknown text)
  DENY   - a license term forbids the use (e.g. 제2유형 for commercial use)

Sources of the license text, in order of preference:
  1. --text "<license string>"           (no network)
  2. --html saved_dataset_page.html      (no network)
  3. dataset ID or data.go.kr URL        (one GET per page variant, max 3, 1 s apart)

The dataset page embeds schema.org JSON-LD with license.name, which is what this
script reads. Standard library only. Prints a ready-to-paste attribution line.

Usage:
  python3 license_check.py 15059094
  python3 license_check.py https://www.data.go.kr/data/15077093/openapi.do --json
  python3 license_check.py --text "공공저작물 : 출처표시 (제 1유형)" --use commercial --modify yes

Not legal advice. Not affiliated with the Ministry of the Interior and Safety,
the Korea Copyright Commission or data.go.kr.
"""

import argparse
import html as htmllib
import json
import re
import sys
import time
import urllib.error
import urllib.request

VERSION = "0.2.0"
USER_AGENT = "kr-public-data-kit/%s (license check; single page fetch)" % VERSION
PAGE_VARIANTS = ("openapi.do", "fileData.do", "standard.do")

# KOGL terms, from https://www.kogl.or.kr/info/licenseType{0..4}.do (read 2026-11-27)
TYPES = {
    "unrestricted": {"label": "이용허락범위 제한 없음 (no restriction)", "commercial": True, "modify": True,
                     "attribution": "recommended",
                     "url": "https://www.data.go.kr/ugs/selectPortalPolicyView.do"},
    "kogl0": {"label": "공공누리 제0유형 (free use)", "commercial": True, "modify": True,
              "attribution": "not required (recommended)", "url": "https://www.kogl.or.kr/info/licenseType0.do"},
    "kogl1": {"label": "공공누리 제1유형 (attribution)", "commercial": True, "modify": True,
              "attribution": "required", "url": "https://www.kogl.or.kr/info/licenseType1.do"},
    "kogl2": {"label": "공공누리 제2유형 (attribution + non-commercial)", "commercial": False, "modify": True,
              "attribution": "required", "url": "https://www.kogl.or.kr/info/licenseType2.do"},
    "kogl3": {"label": "공공누리 제3유형 (attribution + no derivatives)", "commercial": True, "modify": False,
              "attribution": "required", "url": "https://www.kogl.or.kr/info/licenseType3.do"},
    "kogl4": {"label": "공공누리 제4유형 (attribution + non-commercial + no derivatives)", "commercial": False,
              "modify": False, "attribution": "required", "url": "https://www.kogl.or.kr/info/licenseType4.do"},
}


class FetchError(Exception):
    pass


def parse_license_text(text):
    """Return (type keys, flags) found in a license string."""
    t = re.sub(r"\s+", " ", text or "").strip()
    found = []
    if re.search(r"제한\s*없음", t):
        found.append("unrestricted")
    for num in re.findall(r"제\s*([0-4])\s*유형", t):
        key = "kogl%s" % num
        if key not in found:
            found.append(key)
    for num in re.findall(r"(?:KOGL|공공누리)\s*(?:Type|타입|유형)?\s*([0-4])\b", t, flags=re.I):
        key = "kogl%s" % num
        if key not in found:
            found.append(key)
    flags = {
        "third_party_rights": bool(re.search(r"제\s*3\s*자\s*권리\s*(포함|있음)", t)),
        "ai_type": bool(re.search(r"AI\s*유형|AI\s*학습", t)),
        "fee": bool(re.search(r"유료|이용료|비용\s*부과\s*있음", t)),
    }
    return found, flags


def classify(text, use="commercial", modify=True):
    found, flags = parse_license_text(text)
    reasons = []
    verdict = "ALLOW"
    if not found and not flags["ai_type"]:
        verdict = "HOLD"
        reasons.append("License text not recognised; read it on the dataset page.")
    for key in found:
        spec = TYPES[key]
        if use == "commercial" and not spec["commercial"]:
            verdict = "DENY"
            reasons.append("%s forbids commercial use." % spec["label"])
        if modify and not spec["modify"]:
            verdict = "DENY"
            reasons.append("%s forbids changing the work or making derivatives." % spec["label"])
    if verdict != "DENY":
        if flags["third_party_rights"]:
            verdict = "HOLD"
            reasons.append("Includes third-party rights (제3자 권리 포함): those parts need separate permission; "
                           "check which fields or files are affected before reuse.")
        if flags["ai_type"]:
            verdict = "HOLD"
            reasons.append("AI-type license (AI 학습 한정) found: allows AI training only; other uses need review.")
        if flags["fee"]:
            verdict = "HOLD"
            reasons.append("The text mentions fees; check the dataset's 비용부과유무 field.")
    attribution = "not required"
    if any(TYPES[k]["attribution"] == "required" for k in found):
        attribution = "required"
    elif found:
        attribution = "recommended"
    if verdict == "ALLOW":
        reasons.append("All license terms found permit %s use%s." % (use, " with changes" if modify else ""))
    return {
        "verdict": verdict,
        "license_text": re.sub(r"\s+", " ", text or "").strip(),
        "types": [TYPES[k]["label"] for k in found],
        "type_urls": [TYPES[k]["url"] for k in found],
        "attribution": attribution,
        "flags": flags,
        "intended_use": {"use": use, "modify": modify},
        "reasons": reasons,
    }


def extract_jsonld_dataset(page_html):
    for block in re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', page_html, flags=re.S | re.I):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "Dataset":
                return item
    return None


def extract_license_fallback(page_html):
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page_html, flags=re.S | re.I)
    text = htmllib.unescape(re.sub(r"<[^>]+>", "\n", text))
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        if ln == "이용허락범위" and i + 1 < len(lines):
            return lines[i + 1][:200]
    return None


def dataset_info_from_html(page_html, url=None):
    ds = extract_jsonld_dataset(page_html)
    info = {"source_url": url}
    if ds:
        lic = ds.get("license") or {}
        info.update({
            "dataset_name": ds.get("name"),
            "dataset_id": ds.get("identifier"),
            "provider": (ds.get("creator") or {}).get("name"),
            "page_url": ds.get("url") or url,
            "license_text": lic.get("name") if isinstance(lic, dict) else str(lic),
            "license_url": lic.get("url") if isinstance(lic, dict) else None,
            "date_modified": ds.get("dateModified"),
            "free": ds.get("isAccessibleForFree"),
        })
    else:
        info["license_text"] = extract_license_fallback(page_html)
    return info


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError) as exc:
        raise FetchError("%s: %s" % (url, exc))


def candidate_urls(ref):
    ref = ref.strip()
    m = re.match(r"^https?://(?:www\.)?data\.go\.kr/data/(\d+)/", ref)
    if m:
        first = ref.split("?")[0]
        rest = ["https://www.data.go.kr/data/%s/%s" % (m.group(1), v) for v in PAGE_VARIANTS]
        return [first] + [u for u in rest if u != first]
    if re.match(r"^\d{4,10}$", ref):
        return ["https://www.data.go.kr/data/%s/%s" % (ref, v) for v in PAGE_VARIANTS]
    raise ValueError("expected a data.go.kr dataset ID or https://www.data.go.kr/data/<id>/... URL, got %r" % ref)


def lookup(ref, fetcher=fetch, pause=1.0):
    errors = []
    for i, url in enumerate(candidate_urls(ref)):
        if i:
            time.sleep(pause)
        try:
            page = fetcher(url)
        except FetchError as exc:
            errors.append(str(exc))
            continue
        info = dataset_info_from_html(page, url)
        if info.get("license_text"):
            return info
        errors.append("%s: no license field found" % url)
    raise FetchError("; ".join(errors) or "no page found")


def attribution_line(info):
    parts = []
    if info.get("provider"):
        parts.append(info["provider"])
    if info.get("dataset_name"):
        parts.append(info["dataset_name"])
    parts.append("공공데이터포털(data.go.kr)")
    if info.get("page_url"):
        parts.append(info["page_url"])
    lic = info.get("license_text") or "license unknown"
    return {
        "ko": "출처: %s, 이용허락: %s" % (", ".join(parts), lic),
        "en": "Source: %s. License: %s." % (", ".join(parts), lic),
    }


def render(result):
    lines = ["License check: %s" % result["verdict"]]
    if result.get("dataset_name"):
        lines.append("Dataset: %s (%s) - %s" % (result["dataset_name"], result.get("dataset_id"), result.get("provider")))
    lines.append("License text: %s" % (result["license_text"] or "-"))
    if result["types"]:
        lines.append("Terms: %s" % "; ".join(result["types"]))
    lines.append("Attribution: %s" % result["attribution"])
    for r in result["reasons"]:
        lines.append("- %s" % r)
    if result.get("attribution_line"):
        lines.append("Attribution line (ko): %s" % result["attribution_line"]["ko"])
        lines.append("Attribution line (en): %s" % result["attribution_line"]["en"])
    lines.append("Not legal advice. Check personal data and third-party rights in the data itself.")
    return "\n".join(lines)


EXIT_CODES = {"ALLOW": 0, "HOLD": 3, "DENY": 4}


def build_result(info, use, modify, with_attribution=True):
    result = classify(info.get("license_text") or "", use=use, modify=modify)
    for key in ("dataset_name", "dataset_id", "provider", "page_url", "license_url", "date_modified", "free"):
        if info.get(key) is not None:
            result[key] = info[key]
    if with_attribution:
        result["attribution_line"] = attribution_line(info)
    result["checked_at"] = time.strftime("%Y-%m-%d")
    return result


def check_many(refs, use, modify, fetcher=fetch, pause=1.0):
    """Check several datasets. A dataset that cannot be read becomes an ERROR row, not a pass."""
    results = []
    for i, ref in enumerate(refs):
        if i:
            time.sleep(pause)
        try:
            result = build_result(lookup(ref, fetcher=fetcher, pause=pause), use, modify)
        except (FetchError, ValueError) as exc:
            result = {"verdict": "ERROR", "error": str(exc)}
        result["ref"] = ref
        results.append(result)
    return results


def batch_exit_code(results):
    """The strictest outcome wins: DENY (4), then HOLD (3), then ERROR (2), then ALLOW (0)."""
    verdicts = {r["verdict"] for r in results}
    for verdict, code in (("DENY", 4), ("HOLD", 3), ("ERROR", 2)):
        if verdict in verdicts:
            return code
    return 0


def render_many(results):
    counts = ", ".join("%s %d" % (v, sum(r["verdict"] == v for r in results))
                       for v in ("ALLOW", "HOLD", "DENY", "ERROR"))
    blocks = ["Checked %d datasets: %s" % (len(results), counts)]
    for r in results:
        if r["verdict"] == "ERROR":
            blocks.append("[%s] could not be checked: %s" % (r["ref"], r["error"]))
        else:
            blocks.append("[%s]\n%s" % (r["ref"], render(r)))
    return "\n\n".join(blocks)


def main(argv=None):
    ap = argparse.ArgumentParser(description="License gate for data.go.kr datasets (공공누리/KOGL).")
    ap.add_argument("ref", nargs="*",
                    help="one or more dataset IDs (e.g. 15077093) or data.go.kr dataset URLs")
    ap.add_argument("--text", help="license string to classify (no network)")
    ap.add_argument("--html", help="saved dataset page HTML to read (no network)")
    ap.add_argument("--use", choices=["commercial", "noncommercial"], default="commercial")
    ap.add_argument("--modify", choices=["yes", "no"], default="yes",
                    help="will you transform, filter or combine the data? (default yes)")
    ap.add_argument("--json", action="store_true",
                    help="print JSON (an object for one dataset, a list for several)")
    args = ap.parse_args(argv)
    modify = args.modify == "yes"

    if len(args.ref) > 1 and not (args.text or args.html):
        results = check_many(args.ref, args.use, modify)
        print(json.dumps(results, ensure_ascii=False, indent=2) if args.json else render_many(results))
        return batch_exit_code(results)

    info = {}
    try:
        if args.text:
            info = {"license_text": args.text}
        elif args.html:
            with open(args.html, encoding="utf-8", errors="replace") as fh:
                info = dataset_info_from_html(fh.read())
        elif args.ref:
            info = lookup(args.ref[0])
        else:
            ap.error("give a dataset ID/URL, --html or --text")
    except (FetchError, ValueError, OSError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    result = build_result(info, args.use, modify, with_attribution=not args.text)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))
    return EXIT_CODES[result["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
