# Subscriber Web Requirement Audit - Final-review fix refresh

Evidence paths are relative to the repository root. `PASS (local)` means the
named executable local contract passed. `DEFERRED` means the approved control
was not fully demonstrated and must not be promoted by an aggregate local
suite result. Neither label authorizes cloud or public rollout.

Fresh current suite evidence is recorded in
`output/subscriber-web/verification-summary.json` and the Stage 1-6 evidence
bundle: 140 focused tests and 1,126 full tests, both exit 0. The canonical
publication/Core command passes 35 tests. The older
`focused-unittest.txt`/`full-unittest.txt` files and 31/34 publication/Core
records are historical snapshots, not current count sources.

| Design section | Evidence | Verdict |
| --- | --- | --- |
| 1-4 Decision, goals, scope/exclusions | deployment tests; exercised `SmokeCounters`; final-fix report | **PASS (local)** for code scope and zero fake mutation/send counters; external delivery/rollout remains prohibited. |
| 5 Invariants | publication, audit, Core, asset-handoff tests | **PASS (local)** for immutable source, no `final_briefing.parts` rewrite, and protected-byte gates. |
| 6 Repository compatibility | publication tests; 1,126-test full regression | **PASS (local)**. |
| 7.1-7.5 Architecture/network | Core/Web/deployment tests | **PASS (local)** for injected service/IAM contracts. **DEFERRED:** actual Cloud Run, IAP/OIDC, LB, DNS, TLS, Cloud Armor, and IAM. |
| 8.1-8.4 Data contracts/audit | model/store/audit tests; typed 90-day instant-bounded Core activity end-to-end | **PASS (local/fake)**, including durable Firestore-shaped invite terminal outcomes and subscriber-scoped same-day-future rejection. **DEFERRED:** real Firestore/GCS execution. |
| 9, 9.1-9.3 Lifecycle | publication/Dashboard tests | **PASS (local/component)** for correction, pointer conflict, withdrawal blocking, and immutable state. Full operational recovery drill is **DEFERRED**. |
| 10, 10.1-10.3 Auth/authorization | exact Dashboard URL JavaScript harness; token/store/Core/Web tests; `stage1-browser-qa.json` | **PASS (local plus targeted real Chromium)** for `#t=` parsing, one-time invite/session, safe replay, cookie, caller, entitlement, clean `/app`, and zero page errors. A broader manual cohort journey remains deferred. |
| 11, 11.1-11.5 URL/UX/SEO/accessibility | 18 HTML/security tests; TestClient fallback; targeted Chromium | **PASS for the targeted invite/cookie/CSP/responsive journey.** Full screenshot, performance, and overflow matrix remains **DEFERRED**. |
| 12.1 Headers/rendering | security-header and asset tests | **PASS (local)**, including same-origin invite `connect-src`. |
| 12.2 Rate limits | approved five-bucket limiter tests; Web/Core 429 tests; seven-test fake-Firestore distributed contract | **PASS (local and fake-distributed contracts)**. **DEFERRED:** real provider multi-instance proof and Cloud Armor/production-IP enforcement. |
| 12.3-12.4 Audit/privacy | audit/redaction/activity tests | **PASS (local/fake)**. **DEFERRED:** managed audit pseudonymization key and real retention lifecycle. |
| 13.1 Failure matrix | `stage4-failure-matrix-qa.json`; local campaign evidence | **PASS for the demonstrated local campaign.** Real process restart, provider outages, and complete production-shaped state preservation remain **DEFERRED**. |
| 13.2-13.3 Monitoring/recovery | runbook and deployment plan | **DEFERRED:** no production alert/recovery exercise. |
| 14.1-14.8 Evidence matrix | 140 focused; 1,126 full; 35 publication/Core; Stage 1-6 evidence bundle | **PASS for local/targeted stages 1-5 and the Stage 6 read-only contract/execution;** complete cloud-shaped failure report and public rollout remain **DEFERRED**. |
| 15 Accepted v1 risks | browser/PDF verification; Phase 23 | Recorded, not waived. |
| 16 Self-review | current audit/final-fix report | **PASS** only for demonstrated local statements; deferred gates remain explicit. |
| 17 Approval gate | approved design header; progress ledger; final-fix report | **STOP:** separate user approval is required for every image/cloud/public/external action. |

## Failure/state-preservation matrix

| Required injection | Current evidence | Verdict |
| --- | --- | --- |
| Firestore/state failure | fake Firestore retry/rollback and Core read-state failure tests | PASS component; full real-Firestore path DEFERRED |
| GCS/artifact failure | publication source/read failures and Core reader fail-closed tests | PASS component; real GCS outage DEFERRED |
| Audit write failure | protected bytes remain zero; lifecycle `AUDIT_PENDING` tests | PASS local/fake |
| Core timeout | `stage4-local-failure-campaign-qa.json` | PASS local; real provider timeout DEFERRED |
| Checksum/identity mismatch | Core, HTTP-client, and Web handoff reject HTML/PDF mismatches | PASS local/fake |
| Missing PDF | approval eligibility rejects missing required PDF | PASS component |
| Release pointer conflict | injected conflict preserves existing current release | PASS component |
| Concurrent invite consumption/creation | local/Firestore consume and same-key creation tests | PASS local/fake |
| Interrupted withdrawal | atomic/second-withdrawal tests plus coordinator recreation with shared storage | PASS local restart-shaped; real process interruption DEFERRED |
| HMAC key error | invalid/retired-key token tests plus managed-key outage fail-closed campaign | PASS local; managed provider outage/rotation drill DEFERRED |
| Unrelated Telegram/Scheduler/LLM/Dashboard preservation for every row | exercised smoke counters are zero, but not rerun for every injected row | DEFERRED as a complete matrix |

## Explicit non-PASS gates

- Full browser screenshot/console/layout/performance matrix
- Full PDF/UA conformance certification (structural tagged-PDF audit passes)
- Full production-shaped failure campaign
- Real distributed provider rate limiting and edge Cloud Armor enforcement
- Cloud Run/IAP/OIDC/Firestore/GCS/audit/HMAC/IAM/DNS/LB/Cloud Armor
- Real subscriber, invite delivery, external send, or public availability
