# License rules for data.go.kr datasets

Checked 2026-11-27. Re-read the linked pages when in doubt.

## Where the license is

Each dataset page on data.go.kr shows **이용허락범위** under "이용 조건 및 라이선스 정보" and embeds the same text in
schema.org JSON-LD (`license.name`). Examples seen on 2026-11-27:

| Dataset | license.name |
|---|---|
| 15077093 공공데이터활용지원센터_목록조회서비스 | `이용허락범위 제한 없음` |
| 15059094 기상청_해양기상월보 조회서비스 | `제3자 권리 포함 : 저작권 표시, 공공저작물 : 출처표시 (제 1유형)` |

## Terms

| Text on the page | Commercial use | Change / derivatives | Attribution | Source |
|---|---|---|---|---|
| 이용허락범위 제한 없음 | yes | yes | recommended | https://www.data.go.kr/ugs/selectPortalPolicyView.do |
| 공공누리 제0유형 (자유 이용, new 2026-01-28) | yes | yes | not required | https://www.kogl.or.kr/info/licenseType0.do |
| 공공누리 제1유형 (출처표시) | yes | yes | required | https://www.kogl.or.kr/info/licenseType1.do |
| 공공누리 제2유형 (+ 상업적 이용금지) | no | yes | required | https://www.kogl.or.kr/info/licenseType2.do |
| 공공누리 제3유형 (+ 변경금지) | yes | no | required | https://www.kogl.or.kr/info/licenseType3.do |
| 공공누리 제4유형 (+ 상업적 이용금지 + 변경금지) | no | no | required | https://www.kogl.or.kr/info/licenseType4.do |
| 공공누리 AI유형 (AI 학습 한정, new 2026-01-28) | AI training only | - | - | news: https://mobile.newsis.com/view/NISX20260128_0003492894 |

## Verdict logic (license_check.py)

1. Collect every type in the text. The most restrictive term decides (`제1유형, 제2유형` -> DENY for commercial use).
2. DENY if any term forbids the intended use (`--use commercial|noncommercial`, `--modify yes|no`).
3. Otherwise HOLD if the text says `제3자 권리 포함` (third-party rights), mentions the AI type, mentions fees, or no known type is found.
4. Otherwise ALLOW, with attribution `required` / `recommended` / `not required`.

## Beyond the license text

- Public Data Act art. 3(4) says agencies may not restrict commercial use of public data, but the license type, third-party rights, personal data and usage terms (quotas) still apply.
- Third-party rights: only some fields or files may be affected. Ask the provider or skip those parts.
- Personal data: do not republish data about identifiable individuals even if the license allows it.
- The license can change. Record the date you checked and re-check before each release.
- Attribution format the kit prints: `출처: {기관}, {데이터명}, 공공데이터포털(data.go.kr), {URL}, 이용허락: {license}`.
