# Changelog

## 0.2.0 (2026-12-22)

- `license_check.py` accepts several dataset IDs or URLs in one run and prints one report. The exit code follows the strictest result (DENY, HOLD, ERROR, ALLOW), and a dataset that cannot be read is reported as ERROR instead of passing. Checking one dataset works as before.

## 0.1.0 (2026-11-27)

- First public distribution adds synthetic offline fixtures and keeps Swagger documentation text inside generated comments and docstrings.
- `license_check.py`: reads 이용허락범위 from the dataset page JSON-LD; ALLOW / HOLD / DENY by intended use; KOGL types 0-4, third-party rights, AI type; attribution line.
- `gen_client.py`: Python (urllib) and Node 18+ clients for classic data.go.kr and odcloud (Swagger) APIs; env-var key, single encoding, error mapping, retries, pagination, key masking.
- `key_scan.py`: masked scan for committed service keys and un-ignored .env files.
