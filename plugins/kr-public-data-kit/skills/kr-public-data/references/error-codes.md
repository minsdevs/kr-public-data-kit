# data.go.kr Open API error codes

Current table from the portal's error code page (https://www.data.go.kr/tcs/dss/selectErrCodePopupView.do, read 2026-11-27).
Gateway errors usually arrive as XML even when JSON was requested:

```xml
<OpenAPI_ServiceResponse><cmmMsgHeader>
  <errMsg>SERVICE ERROR</errMsg>
  <returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg>
  <returnReasonCode>30</returnReasonCode>
</cmmMsgHeader></OpenAPI_ServiceResponse>
```

Provider-level results use `response.header.resultCode` / `resultMsg` (`00` = OK). The generated client checks both.

| Code | Message | Meaning (portal text, summarised) | Client behaviour |
|---|---|---|---|
| 01 | APPLICATION_ERROR | Unexpected gateway error; retry, then contact the help desk | retry with backoff |
| 04 | HTTP_ERROR | Disallowed HTTP request or provider response failure; check method and URL | retry, then RequestError |
| 05 | SERVICETIMEOUT_ERROR | Provider/gateway connection failed or timed out | retry with backoff |
| 10 | INVALID_REQUEST_PARAMETER_ERROR | Parameter value or format is wrong | RequestError |
| 12 | NO_OPENAPI_SERVICE_ERROR | API does not exist or was retired; check the URL | RequestError |
| 20 | SERVICE_KEY_IS_NULL | No key in the request | AuthError |
| 20 | PERMISSION_DENIED / SERVICE_ACCESS_DENIED_ERROR | No permission: check 활용신청 approval or suspension | AuthError |
| 22 | LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR | Daily quota exceeded; wait for reset or request more traffic | QuotaExceeded (no retry) |
| 23 | LIMITED_NUMBER_OF_SERVICE_REQUESTS_PER_SECOND_EXCEEDS_ERROR | Per-second limit; call again shortly | retry with backoff |
| 29 | BLACKLIST_IP_ACCESS_ERROR | Calling IP is blocked | AuthError |
| 30 | SERVICE_KEY_IS_NOT_REGISTERED_ERROR | Key not registered: check the key and that 활용신청 is complete | AuthError |
| 31 | DEADLINE_HAS_EXPIRED_ERROR | Key usage period expired; renew on the portal | AuthError |

Older provider guides also use `03 NODATA_ERROR` (treated as an empty result), `11` (missing required parameter),
`32 UNREGISTERED_IP_ERROR` and `99 UNKNOWN_ERROR`. These are not on the portal's current table; the client handles
03 and 32 and treats the rest as RequestError.

odcloud (`api.odcloud.kr`) APIs return JSON `{page, perPage, totalCount, currentCount, matchCount, data:[...]}` and
take the key as `serviceKey` query or `Authorization: Infuser <key>` header (Swagger for dataset 15077093).
On auth failure they return HTTP 401 with a `{code, msg}` body; the client raises AuthError.

New keys can take some time before the gateway accepts them; a fresh key returning 30 is common right after approval.
This is widely reported by users but not stated on the error page, so treat it as a hint, not a rule.
