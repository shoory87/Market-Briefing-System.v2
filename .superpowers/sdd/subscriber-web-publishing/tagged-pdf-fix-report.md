# Subscriber Web tagged-PDF renderer fix report

Date: 2026-08-02 KST  
Workspace: `NO_GIT`  
Scope: Goal Stage 3 local tagged-PDF blocker only

## Outcome

`PlaywrightPdfEngine` now requests Playwright 1.62 tagged PDF output with
`tagged=True`. The existing UTF-8 decoding, `%PDF-` validation, exception
normalization, immutable publication writes, manifest ordering, and checksum
verification paths were not changed.

The checksum-bound approved Stage 3 artifact remains untouched. Its manifest
declares SHA-256
`cdd02f8cfdca505b9b300a0842e7db3149fec633fb6feb05285958bd645a635c`,
and the artifact bytes matched that checksum before this fix. Poppler reported
that immutable artifact as three pages and `Tagged: no`.

A separate local verification render used the exact approved Stage 3
`report.html` with the changed production engine. Poppler reported three pages
and `Tagged: yes`; the verification PDF SHA-256 is
`75de56d821999e03988b05d6529fcc9528828e26ceebe98ee52fd90aa0f6d681`.
This verification copy is not substituted into the immutable approved package.

## Changed files

| File | Change |
| --- | --- |
| `market_briefing/renderer/pdf.py` | Added the Playwright `Page.pdf(tagged=True)` option. |
| `tests/test_publication_pdf_renderer.py` | Added a fake Playwright page/browser regression that executes the production engine and proves the `tagged` option is passed as `True`. |
| `output/subscriber-web/stage3-tagged-fix-verification.pdf` | Local non-approved surface-verification render from the exact approved Stage 3 HTML. |
| `.superpowers/sdd/subscriber-web-publishing/tagged-pdf-fix-report.md` | Added this scoped evidence record. |

## Failing-first evidence

Command:

```text
python -m unittest tests.test_publication_pdf_renderer.PublicationPdfRendererTests.test_playwright_engine_requests_tagged_pdf_output -v
```

RED result before the production change: exit 1, one test run, one failure.
The failure showed that `page.pdf` received `format`, `print_background`,
`prefer_css_page_size`, and `margin`, but the expected `tagged` key was absent:

```text
AssertionError: 'tagged' not found in {'format': 'A4',
'print_background': True, 'prefer_css_page_size': True,
'margin': {'top': '12mm', 'right': '12mm', 'bottom': '14mm', 'left': '12mm'}}
```

GREEN result after adding `tagged=True`: exit 0, one test run, `OK`.

## Fresh verification

| Command/check | Result |
| --- | --- |
| Tagged regression only | PASS: 1 test, exit 0. |
| `python -m unittest tests.test_publication_pdf_renderer -v` | PASS: 7 tests, exit 0. |
| `python -m unittest tests.test_subscriber_publication tests.test_publication_pdf_renderer tests.test_publication_worker -v` | PASS: 29 tests, exit 0. Subscriber approval, exact manifest-byte checksum, PDF rendering, worker checksum, retry, and manifest-last contracts remain green. |
| `python -m unittest tests.test_publication_builder tests.test_dashboard_publications tests.test_dashboard_publication_routes -v` | PASS: 28 tests, exit 0. Existing FastAPI/Starlette Python 3.14 deprecation warnings remain non-failing. |
| Publication models/builder/HTML/PDF/storage/worker/CLI/safety/end-to-end suite | PASS: 68 tests, exit 0. This includes exact asset checksum, PDF failure, retry, and manifest-last regressions. |
| `python -m compileall -q market_briefing tests` | PASS: exit 0. |
| Production render of exact approved Stage 3 HTML followed by Poppler `pdfinfo` | PASS for the separate verification copy: `Tagged: yes`, 3 pages, A4, JavaScript no, encrypted no. |

Automatic basedpyright diagnostics were unavailable because
`basedpyright-langserver` is not installed; no dependency was installed for
this scoped fix. Ruff was likewise unavailable (`No module named ruff`). The
repository no-excuse checker reported only three pre-existing findings in the
two touched files: two existing broad exception boundaries in `pdf.py` and the
existing deliberate `RuntimeError` fake in the renderer test. The new code did
not add a checker finding.

## Remaining deferred gates

- Regenerate and separately approve a new immutable Subscriber publication
  package so its manifest/checksum is bound to tagged PDF bytes; the original
  approved artifact must not be overwritten.
- Perform the planned tagged-PDF accessibility audit beyond Poppler's tagged
  flag, including structure/order/semantic inspection of the newly approved
  artifact.
- Complete the separately authorized production-shaped failure campaign,
  distributed rate limiting/Cloud Armor, immutable image/same-image smoke,
  cloud/IAP/OIDC/Firestore/GCS/HMAC, IAM/DNS/TLS/Secret Manager, controlled
  delivery, and public rollout gates.

No deployment, image build/push, listener, IAM/DNS/Secret Manager mutation,
real subscriber/invite, external delivery, or Git operation was performed.
