# Browser, HTML, PDF, and Checksum Verification - Final-fix refresh

## Completed local checks

- `browser-fallback.txt`: TestClient matrix PASS for 375, 768, and 1280 pixel
  request hints in light and dark themes. It also checks responsive and
  reduced-motion CSS markers, 44px target declaration, protected no-store
  responses, and zero fake external-call counters.
- Current command `python -m unittest tests.test_subscriber_seo_accessibility
  tests.test_subscriber_security_headers -v`: 18 tests PASS for public metadata, canonical,
  OpenGraph cover allowlist, robots, sitemap, JSON escaping, semantic
  landmarks, Korean language declaration, skip link, focus/contrast/target
  CSS, protected noindex/no-store, hostile HTML sanitization, safe errors,
  cookie-authenticated POST CSRF, same-origin invite CSP, and local rate limits.
- Current command `python -m unittest tests.test_subscriber_publication
  tests.test_subscriber_core -v`: 35 tests PASS for exact immutable
  manifest/package/HTML/PDF checksum and identity verification, typed Core
  metadata, 90-day instant-bounded activity, rate limits, and fail-closed delivery.
- The exact Dashboard-generated `/auth/invite#t=<opaque-token>` is executed
  against the shipped JavaScript in a Node DOM/fetch harness. This verifies
  named-fragment parsing, immediate URL/token clearing, opaque manual-redirect
  failure semantics, and normal followed-redirect `/app` navigation without a
  listener; it is executable JavaScript evidence, not real-browser evidence.
- `pdf-info.txt`, `pdf-checksum.txt`, and `pdf-render/`: a pre-existing Phase
  20 weekly PDF rendered successfully at 144 DPI (three pages) and all pages
  were visually inspected. No clipping, overlap, or unreadable text was seen.

## Deferred gates

- Playwright import is unavailable. No browser package was installed.
- This task prohibits opening a network listener; no actual browser session,
  screenshots, browser-console capture, or measured horizontal-overflow/LCP/
  CLS check was run. The fallback is not browser evidence.
- No approved Subscriber Web release/artifact exists locally. The PDF rendered
  above is not a subscriber-approved package, and `pdfinfo` says `Tagged: no`.
  Subscriber release checksum-to-render evidence and tagged-PDF accessibility
  are DEFERRED.
