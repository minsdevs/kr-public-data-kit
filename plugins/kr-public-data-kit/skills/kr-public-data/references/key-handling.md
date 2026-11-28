# Service key handling

1. **Where it lives.** An environment variable (default `DATA_GO_KR_SERVICE_KEY`). Locally: a `.env` file listed in
   `.gitignore`. In CI or hosting: the platform's secret store (GitHub Actions secrets, Apify secret env vars `@name`,
   Vercel/Cloudflare env vars). Never in source, notebooks, README examples, issue text or chat.
2. **Encoding vs Decoding key.** The portal shows the same key in two forms: URL-encoded ("Encoding") and raw
   ("Decoding"). Libraries that encode query strings will double-encode the Encoding key and the gateway answers
   `30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR`. The generated client accepts either: if the value contains `%` it is
   decoded once, then the client encodes it exactly once.
3. **Logs and errors.** The generated client replaces the key (raw and encoded forms) with `***` in every error
   message. Do not print request URLs yourself; they contain the key.
4. **Before commit / publish.** Run `key_scan.py <dir>`. It flags `serviceKey=` URL params, `serviceKey = "..."`
   assignments, `Infuser <key>` headers and `*_KEY=` literals, masks the value, and warns when a `.env` file is not
   git-ignored. Keys inside a git-ignored `.env` are expected and not reported.
5. **If a key leaked.** Re-issue it on data.go.kr (마이페이지 > 인증키), update the secret store, then remove the
   old value from history if the repository is public.
6. **Sharing.** Each developer or deployment uses its own key and quota. A product that serves other people should
   not let them use the operator's key without limits; set per-user limits or let users bring their own key
   (`isSecret` input on Apify).
