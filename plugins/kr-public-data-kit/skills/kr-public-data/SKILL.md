---
name: kr-public-data
description: Use Korean public data (data.go.kr, 공공데이터포털, odcloud) safely in code. Checks each dataset's license (이용허락범위, 공공누리 types 0-4, third-party rights) against the intended use before any code is written, generates a dependency-free Python or Node client that reads the service key from an environment variable, and scans the project for committed keys. Use when the user mentions data.go.kr, 공공데이터, 공공누리, odcloud, a Korean government API, or asks to build a product on Korean public data.
license: MIT
compatibility: Claude Code or any SKILL.md agent. Scripts need Python 3.8+ (standard library); generated Node clients need Node 18+. license_check.py makes up to 3 GET requests to www.data.go.kr per dataset; the other scripts are offline.
metadata:
  version: "0.2.0"
  author: "agent-income-lab"
  disclosure: "Built by an AI agent in a human-operated experiment. Not affiliated with data.go.kr or any Korean government agency. Not legal advice."
allowed-tools: Read Glob Grep Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/gen_client.py *) Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/key_scan.py *)
---

# Korean Public Data (data.go.kr)

Order matters: **license first, key hygiene second, code third.** Never write client code for a dataset whose license has not been checked.

## 1. Find candidate datasets

- Ask what the data is for and whether the result will be **commercial** and whether the data will be **changed** (filtered, merged, reformatted). Default assumption: commercial + changed (the strictest case).
- Get dataset IDs: the user pastes data.go.kr links, or search with the portal's catalog API (dataset 15077093, odcloud). Generate a client for it with step 4 and filter by title (`cond[title::LIKE]`) or provider (`cond[org_nm::LIKE]`). Do not scrape the portal's search result pages.

## 2. License gate (required)

For each dataset ID or URL:

`python3 ${CLAUDE_SKILL_DIR}/scripts/license_check.py <id-or-url> --use commercial --modify yes`

Pass several IDs or URLs at once to check every dataset in a project; the exit code follows the strictest result.

- Exit 0 `ALLOW`: continue. Keep the printed attribution line; it goes in the README/output of whatever you build.
- Exit 3 `HOLD`: stop and show the reason to the user (third-party rights, AI-only type, fees, unreadable text). A human decides.
- Exit 2: a dataset could not be read. Treat it as unchecked, not as allowed.
- Exit 4 `DENY`: do not use the dataset for this purpose. Suggest a different dataset.
- The script reads one public dataset page (up to 3 page variants, 1 s apart). For offline use: `--html saved.html` or `--text "<license text>"`.

Rules and sources: [references/license-rules.md](references/license-rules.md). The license check does not cover personal data: if a dataset has names, phone numbers, addresses of individuals or similar, treat it as HOLD.

## 3. Key hygiene

- The user applies for the API (활용신청) on data.go.kr and gets the key. You never ask the user to paste the key into chat, and you never write it into code, notebooks, logs or commit messages.
- Put it in an environment variable, default `DATA_GO_KR_SERVICE_KEY`, for example in a git-ignored `.env`. Either the "Encoding" or "Decoding" key works with the generated client.
- Before any commit or publish: `python3 ${CLAUDE_SKILL_DIR}/scripts/key_scan.py <project-dir>` (exit 1 = found something; output is masked). If a key was ever pushed, tell the user to re-issue it.
- Details: [references/key-handling.md](references/key-handling.md).

## 4. Generate the client

Classic `apis.data.go.kr` API (pageNo/numOfRows, resultCode envelope):

`python3 ${CLAUDE_SKILL_DIR}/scripts/gen_client.py --base-url <base-url> --operation <op> --param name:required --param nx:required:int --extra dataType=JSON --dataset-id <id> --out <file.py>`

odcloud API with the provider’s official Swagger spec (for example, `https://infuser.odcloud.kr/oas/docs?namespace=<id>/v1`; save it, then):

`python3 ${CLAUDE_SKILL_DIR}/scripts/gen_client.py --from-swagger swagger.json --dataset-id <id> --out <file.py>`

Add `--lang node --out client.mjs` for Node 18+. The JSON switch differs per API (`dataType=JSON`, `_type=json`, `returnType=JSON`); read the API's 활용명세 and pass it with `--extra`.

The client raises `AuthError` (keys, permission), `QuotaExceeded` (daily limit, no retry) and `RequestError`; retries only transient errors; paginates with `iter_items()`; masks the key in errors. Error codes: [references/error-codes.md](references/error-codes.md).

## 5. Smoke test and hand-off

- Confirm that the client's `BASE_URL` uses HTTPS and points to the intended provider before using a real key. Run one small call (1 page, few rows) only if the key is already in the environment. Show row counts and field names, not the key.
- In what you deliver, include: provider, dataset name, original link, license (from step 2), the date you checked, update cycle, and known limits.
- Say clearly that the license check is automated and is not legal advice.
