# Subscriber Web Read-only Security Review - Task 11

## Final-fix refresh

The numeric raw-match files below are the historical Task 11 snapshot. The
final-fix wave additionally reviewed every changed Subscriber file and the
current refresh ran the 18-test HTML/security subset plus the 140-test focused
and 1,126-test full suites. New executable coverage includes:

- exact Dashboard `#t=` invite JavaScript execution and same-origin-only CSP;
- same-origin double-submit CSRF for `/logout` and session revoke;
- typed local public/invite/subscriber HTML/search/PDF rate limits and bounded
  `429 Retry-After` handoff;
- durable no-secret invite terminal outcomes;
- typed 90-day timezone-aware instant-bounded subscriber activity reads; and
- typed Core-to-Web HTML/PDF metadata with client and Web digest validation.

No real browser, image, approved Subscriber PDF, distributed limiter, cloud
runtime, IAM, dependency penetration, or public endpoint was tested; these are
DEFERRED rather than covered by this static/local verdict.

Scope: `market_briefing/`, `configs/`, and `docs/`; subscriber route/sink
patterns were narrowed to subscriber and dashboard-subscriber implementation
files. The raw match lists are retained beside this report.

| Scan | Command result | Review |
| --- | --- | --- |
| Secret-like assignments | 61 matches; `security-secret-like.txt` | Reviewed every line. They are environment lookups, typed parameters, token/HMAC handling, redaction code, or documentation placeholders. No credential value, `.env` content, or raw key was found. |
| Subscriber routes | 35 matches; `security-subscriber-routes.txt` | Reviewed every route. Dashboard mutations are IAP/CSRF-gated in contract tests; Core routes are caller-gated; Web routes separate public teaser from protected app routes. No route opens a listener. |
| Sensitive sinks | 15 matches; `security-raw-token-sinks.txt` | Reviewed every line. All production matches raise fixed error codes; remaining values are local smoke fixtures. No logger/print/detail response reflects a raw token, secret, authorization header, or cookie. |
| Direct external send/listener | 3 matches; `security-direct-external-or-listener.txt` | Reviewed every line: `http.cookies.SimpleCookie` and two `urllib.parse` imports perform cookie/URL parsing only. No Telegram, SMTP, HTTP-client, Stripe/SendGrid, direct social-send, Uvicorn/Hypercorn serving, or socket call exists in subscriber code. |

Verdict: PASS for the defined read-only local static scan with zero unreviewed
high/critical findings. This does not replace cloud IAM, dependency, network,
or runtime penetration testing.
