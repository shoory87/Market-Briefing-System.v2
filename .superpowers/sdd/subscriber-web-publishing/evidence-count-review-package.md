# Evidence-count and test-quality follow-up review

Review only the latest follow-up after `residual-review.md`. Do not modify
files or perform external/mutating operations.

## Required checks

- Confirm the canonical publication/Core command is exactly
  `python -m unittest tests.test_subscriber_publication tests.test_subscriber_core -q`
  and every current authoritative document/evidence source says **35** tests.
  Historical 31/34 records must be explicitly labeled historical.
- Confirm focused is 138, full discovery is 1,112, and the relocated
  `tests/test_subscriber_activity_boundaries.py` is discovered without
  weakening same-day-future coverage.
- Run the no-excuse checker on the affected files. The new boundary module must
  not introduce an oversized-module finding; distinguish pre-existing baseline
  violations from new findings.
- Recheck I-1/I-3 behavior, smoke counters, compileall, and JSON validity.
- Confirm production failure matrix, real browser, image/PDF, cloud/public
  rollout remain DEFERRED and Task 1 is transparently retrospective.

Write `.superpowers/sdd/subscriber-web-publishing/evidence-count-review.md`
with READY/NOT READY, exact evidence, and any residual finding.
