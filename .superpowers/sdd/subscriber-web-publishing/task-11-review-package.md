# Task 11 review package — full verification and handoff

Review the completed Task 11 against `task-11-brief.md` and the Task 11 plan
section. Do not modify implementation or evidence files during review and do
not perform any external or mutating operation.

## Review checks

1. Read `task-11-report.md`, the updated Phase 23 evidence document, and all
   `output/subscriber-web/` evidence referenced there. Check that commands,
   counts, exit codes, and paths are internally consistent and that no raw
   credential/token appears in evidence.
2. Independently inspect the focused and full unittest logs and confirm the
   stated PASS counts. Confirm the in-process smoke has all mutation/send
   counters at zero and is not presented as image/cloud evidence.
3. Check the static security review: every match is categorized/reviewed and
   no unreviewed high/critical direct send, listener, raw token, or unsafe
   route is claimed away.
4. Verify browser, container-image, approved Subscriber PDF/tagged-PDF, and
   cloud/public gates are explicitly `DEFERRED`, with concrete reasons, not
   falsely marked PASS. Existing non-Subscriber PDF toolchain evidence must be
   clearly separated.
5. Verify the requirement audit maps all approved design sections and stops at
   the next explicit user gate. No deployment, registry build/push, IAM/DNS/
   secret mutation, real subscriber/invite, or external send may have occurred.

## Required output

Write `task-11-review.md` with READY or NOT READY, any Important/Minor
findings, exact evidence checked, and the final local-vs-cloud verdict.
