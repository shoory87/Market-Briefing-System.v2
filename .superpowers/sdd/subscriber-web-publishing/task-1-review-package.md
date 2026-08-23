# Task 1 Review Package (shared workspace, no Git)

Plan: `docs/superpowers/plans/2026-08-01-subscriber-web-publishing.md`
Brief: `.superpowers/sdd/subscriber-web-publishing/task-1-brief.md`
Implementer report: `.superpowers/sdd/subscriber-web-publishing/task-1-report.md`
Base: `NO_GIT`

The workspace is not a Git repository, so no commit diff exists. Review the
current contents of the changed files below as the complete Task 1 change:

- `market_briefing/subscriber_models.py`
- `market_briefing/subscriber_tokens.py`
- `tests/test_subscriber_models.py`
- `tests/test_subscriber_tokens.py`

The implementer reports the following verified commands:

```text
python -m unittest tests.test_subscriber_models -v
PASS: 5 tests

python -m unittest tests.test_subscriber_models tests.test_subscriber_tokens -v
PASS: 10 tests
```

The approved security correction requires:

- No module/process-local issuance key.
- `issue_opaque_token` receives durable `key_id` and `key: bytes`.
- `IssuedToken`, `SubscriberInvite`, and `SubscriberSession` preserve `key_id`.
- HMAC verification supports current and retired key material through a later
  `TokenKeyRing` integration.
- Raw token/secret values never appear in repr, errors, or test output.

Reviewer: read the brief first, then the report and the four changed files.
Return two explicit verdicts: (1) spec compliance, (2) task quality. Flag
Critical/Important findings and any concrete Minor findings. Do not assume
Git history exists and do not request external calls or credential access.
