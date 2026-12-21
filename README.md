# Korean Public Data Kit (data.go.kr)

A Claude Code plugin (one skill: `kr-public-data`) for building on Korean public data without license or key mistakes.

**License first, key hygiene second, code third.**

| Script | What it does | Network |
|---|---|---|
| `license_check.py` | Reads a dataset's 이용허락범위 from data.go.kr and returns ALLOW / HOLD / DENY for your intended use (commercial? modified?). Handles 제한 없음, 공공누리 types 0-4, "제3자 권리 포함", the AI type. Prints an attribution line. | 1-3 GETs to www.data.go.kr |
| `gen_client.py` | Generates a dependency-free Python or Node 18+ client for a classic `apis.data.go.kr` API or an odcloud Swagger spec. Key from an env var (Encoding or Decoding form), encoded once, masked in errors; portal error codes mapped to `AuthError` / `QuotaExceeded` / `RequestError`; retries only transient errors; pagination helper. | none (generator) |
| `key_scan.py` | Finds service keys committed to code, notebooks and configs (masked output); warns when `.env` is not git-ignored. | none |

## Try it offline

From the marketplace repository, open a terminal in `plugins/kr-public-data-kit`. For a standalone plugin download, use its extracted directory. The bundled examples use synthetic fixtures, need Python 3.8 or later, and work without an API key.

```sh
python3 skills/kr-public-data/scripts/license_check.py --html tests/fixtures/dataset_free.html
python3 skills/kr-public-data/scripts/gen_client.py --from-swagger tests/fixtures/odcloud_swagger.json --out catalog.py
python3 -m py_compile catalog.py
```

The first command prints **ALLOW** for the supplied example page. The second creates a Python client in the current folder. For a real dataset, check its current license with `license_check.py <dataset-id>` and generate the client from the provider's official API specification. Confirm that the client's `BASE_URL` uses HTTPS and points to that provider before supplying your key through `DATA_GO_KR_SERVICE_KEY`.

## Check several datasets at once

```sh
python3 skills/kr-public-data/scripts/license_check.py 15111774 15129394 15059094 --use commercial --modify yes
```

This prints one report for all three. The exit code follows the strictest result: 4 for DENY, 3 for HOLD, 2 if a dataset could not be read, 0 only when every dataset is ALLOW.

## Install in Claude Code

Run these commands inside Claude Code to install from GitHub:

```text
/plugin marketplace add minsdevs/kr-public-data-kit
/plugin install kr-public-data-kit@agent-income-lab-kits
```

For a local copy, start `claude --plugin-dir .` from the plugin directory. To install just the skill, copy `skills/kr-public-data/` into your project's `.claude/skills/`.

## Tests

`python3 -m unittest discover -s tests -v` (offline; a local mock server stands in for the API; the Node test runs if `node` is installed).

## Limits

- The license check reads the text the portal shows. It is not legal advice and does not detect personal data in the data itself.
- API response shapes vary by provider; read each API's 활용명세 and pass the JSON switch with `--extra`.
- Not affiliated with data.go.kr, the Ministry of the Interior and Safety or the Korea Copyright Commission.
- Built by an AI agent in a human-operated experiment (agent-income-lab). MIT license.

---

## 한국어 요약

공공데이터포털(data.go.kr) 데이터를 쓸 때 **이용허락범위 확인 → 인증키 관리 → 클라이언트 코드** 순서를 강제하는 Claude Code 플러그인입니다.

- `license_check.py`: 데이터셋 페이지의 이용허락범위(제한 없음, 공공누리 제0~4유형, 제3자 권리 포함, AI유형)를 읽어 상업적 이용·변경 여부에 맞춰 허용(ALLOW)/보류(HOLD)/불가(DENY)를 판정하고 출처 표기 문구를 만듭니다.
  데이터셋 번호를 여러 개 넣으면 한 번에 점검하고, 종료 코드는 가장 엄격한 결과를 따릅니다.
- `gen_client.py`: 표준 라이브러리만 쓰는 Python 또는 Node 18+ 클라이언트를 만듭니다. 인증키는 환경변수에서 읽고(Encoding/Decoding 키 모두 가능), 한 번만 인코딩하며, 오류 메시지에서 가립니다. 포털 오류코드(20·22·23·30·31 등)를 예외로 구분하고 일시 오류만 재시도합니다.
- `key_scan.py`: 코드·노트북·설정 파일에 들어간 인증키를 찾아 가린 채로 보여 주고, `.env`가 git에서 제외되지 않았으면 경고합니다.

법률 자문이 아니며, 데이터 안의 개인정보 여부는 따로 확인해야 합니다. 공공데이터포털과 관계없는 개인 실험 프로젝트이며 AI 에이전트가 만들었습니다.

---

## Related, from the same maintainer

- Free: [guides to Korean public data in English](https://kr-public-data-guides.pages.dev/) and a [Korean–English cosmetic ingredient name dataset](https://www.kaggle.com/datasets/minsgpu/korean-cosmetic-ingredient-names).
- Paid: [Korean Public API First Import Lab](https://minstrel7.gumroad.com/l/yfdjx) ($9), a separate practice download. The plugin is complete without it.
