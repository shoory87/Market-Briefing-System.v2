# Task 11 Report - Full Verification and Handoff Gate

## 2026-08-02 residual-fix refresh (authoritative current state)

The original Task 11 results below are retained as historical evidence for the
pre-final-fix package. They are superseded for current counts and control claims
by this refresh, `final-fix-report.md`, and `evidence-count-fix-report.md`.

- The prescribed focused suite passes **138 tests**; the full discovery suite
  passes **1,112 tests**.
- The HTML/SEO/accessibility/security/CSRF/local-rate-limit subset passes **18
  tests**, and the canonical publication/Core subset passes **35 tests** via
  `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q`.
- The standalone smoke is a two-app/TestClient exercise with a fake Web Core
  facade, not an image or end-to-end HTTP smoke; all five mutation/send counters
  are exactly zero.
- The browser fallback is a TestClient request matrix only. The exact
  Dashboard-generated invite URL is additionally executed through the shipped
  JavaScript in a Node DOM/fetch harness that models opaque manual redirects
  and browser-followed redirects. Neither is a real-browser verdict.
- Local controls now cover fragment-safe single-use invite exchange, durable
  non-replaying lifecycle idempotency outcomes, typed/scoped instant-bounded
  activity reads including same-day-future rejection,
  checksum-bound typed Core-to-Web HTML/PDF metadata, same-origin double-submit
  CSRF, and the approved single-process rate buckets.

**Current local verdict:** PASS for the demonstrated local contracts and fresh
regression suites only.

**Still DEFERRED:** the complete production-shaped failure matrix, a
shared/distributed limiter and Cloud Armor enforcement, image build/digest and
same-image smoke, a real browser, approved Subscriber HTML/PDF and tagged-PDF
evidence, cloud integration, and public exposure. The row-by-row boundary is in
`output/subscriber-web/requirement-audit.md`.

## Historical pre-final-fix Task 11 record

## Scope and changes

Task 11 made no implementation-file changes. It created only local evidence
under `output/subscriber-web/`, updated the Phase 23 evidence document, and
created this report. No Git, deployment, registry build/push, IAM/DNS/Secret
Manager mutation, listener, real subscriber/invite, or external message/API
was used.

## Commands and fresh results

| Command | Exit / count | Evidence |
| --- | --- | --- |
| `python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens tests.test_subscriber_store tests.test_subscriber_publication tests.test_subscriber_audit tests.test_subscriber_core tests.test_subscriber_web tests.test_dashboard_subscriber_routes tests.test_subscriber_security_headers tests.test_subscriber_seo_accessibility tests.test_subscriber_failure_injection tests.test_subscriber_deployment_plan -v` | exit 0; 121 tests PASS | `output/subscriber-web/focused-unittest.txt` |
| `python -m unittest discover -s tests -p "test_*.py" -v` | exit 0; 1,095 tests PASS | `output/subscriber-web/full-unittest.txt` |
| `python tests/subscriber_web_container_smoke.py` | exit 0; all mutation/send counters 0 | `output/subscriber-web/container-smoke-fallback.txt` |
| `python tests/subscriber_web_browser_smoke.py` | exit 0; TestClient fallback matrix PASS | `output/subscriber-web/browser-fallback.txt` |
| `python -m unittest tests.test_subscriber_seo_accessibility tests.test_subscriber_security_headers -v` | exit 0; 15 tests PASS | `output/subscriber-web/html-seo-accessibility.txt` |
| `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -v` | exit 0; 31 tests PASS | `output/subscriber-web/artifact-checksum-contract.txt` |
| Direct Poppler `pdfinfo.exe` and `pdftoppm.exe` on existing Phase 20 sample PDF | exit 0; 3 pages rendered | `output/subscriber-web/pdf-info.txt`, `pdf-checksum.txt`, `pdf-render/` |
| Prescribed read-only security scans with `rg` | 61 secret-like, 35 route, 15 sink matches, and 3 parsing-import matches reviewed; 0 direct-send/listener calls | `output/subscriber-web/security-review.md` and raw files |

The first attempt through the runtime `pdfinfo.cmd`/`pdftoppm.cmd` wrappers
returned exit 3, `The system cannot find the path specified.` The direct
runtime executables under the same bundled Poppler directory succeeded. The
successful direct command is the retained PDF evidence; no tool failure is
being counted as a PDF PASS.

## Exact read-only scan and PDF commands

```powershell
rg -n -i --glob '*.py' --glob '*.toml' --glob '*.yaml' --glob '*.yml' --glob '*.json' --glob '*.md' -- '(?i)\b(?:api[_-]?key|secret|password|token)\b\s*(?::|=)' market_briefing configs docs
rg -n --glob 'subscriber_*.py' --glob 'dashboard_subscriber_*.py' --glob 'subscriber_*.html' --glob 'subscriber_*.js' --glob 'subscriber_*.css' -- '@(?:router|app)\.(?:get|post|put|delete|patch)\(' market_briefing
rg -n -i --glob 'subscriber_*.py' --glob 'dashboard_subscriber_*.py' --glob 'subscriber_*.html' --glob 'subscriber_*.js' --glob 'subscriber_*.css' -- '(?:logger|print|raise|detail=).{0,120}(?:token|secret|authorization|cookie)|(?:token|secret|authorization|cookie).{0,120}(?:logger|print|raise|detail=)' market_briefing
rg -n -i --glob 'subscriber_*.py' --glob 'dashboard_subscriber_*.py' --glob 'subscriber_*.html' --glob 'subscriber_*.js' --glob 'subscriber_*.css' -- '^(?:from|import)\s+(?:telegram|smtplib|requests|httpx|stripe|sendgrid|urllib|http)|\b(?:telegram|email|payment|social)[A-Za-z_]*\.(?:send|post|publish)\s*\(|\b(?:urllib|requests|httpx)\.[A-Za-z_]+\s*\(|\b(?:uvicorn|hypercorn)\.(?:run|serve)\s*\(|\bsocket\.' market_briefing
& 'C:\Users\kimse\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\poppler\Library\bin\pdfinfo.exe' 'C:\Users\kimse\Documents\Codex\market-briefing-system.v2\output\pdf\phase20-dashboard-publication-foundation\weekly-strategy-report.pdf'
& 'C:\Users\kimse\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\poppler\Library\bin\pdftoppm.exe' -png -r 144 'C:\Users\kimse\Documents\Codex\market-briefing-system.v2\output\pdf\phase20-dashboard-publication-foundation\weekly-strategy-report.pdf' 'C:\Users\kimse\Documents\Codex\market-briefing-system.v2\output\subscriber-web\pdf-render\weekly-strategy-report'
```

## Fallbacks and deferred gates

- Docker is installed, but image build/push is explicitly prohibited. The
  approved fallback was the existing same-code in-process smoke; no digest or
  same-image claim is made.
- Playwright is not installed. Installing it, starting a listener, or
  fabricating screenshots was not allowed. The browser smoke retained its
  documented TestClient fallback; browser console, layout, and screenshot
  gates are DEFERRED.
- A real Subscriber Web approved PDF was unavailable. Poppler rendered an
  existing Phase 20 PDF only as a local toolchain check. It reports `Tagged:
  no`, so Subscriber PDF checksum-to-render and tagged accessibility remain
  DEFERRED.
- Cloud Run/IAP/OIDC, Firestore/GCS/audit/HMAC secrets, IAM, DNS, HTTPS load
  balancer, Cloud Armor, and public availability were not exercised and remain
  DEFERRED.

## Requirement audit and risks

`output/subscriber-web/requirement-audit.md` maps every top-level approved
design section (including its delivery/accessibility/security evidence matrix)
to direct local evidence or an explicit deferred gate. The Phase 23 document
records known Python 3.14 FastAPI/Starlette deprecation warnings and the
Starlette per-request-cookie test warning; neither caused a test failure.

## Final local-readiness verdict

**PASS for local code, contract, regression, static-security, and in-process
integration verification.**

**DEFERRED, not PASS: container image, real-browser, approved Subscriber PDF,
tagged-PDF, cloud integration, and public exposure.** Public availability has
not been established. Stop here for the next explicit user approval gate.
