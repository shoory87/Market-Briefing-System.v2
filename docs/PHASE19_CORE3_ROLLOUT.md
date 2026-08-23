# Phase 19 Core-3 Three-Business-Day Rollout

## Purpose

Phase 19 proves controlled Telegram operation for the approved core three
briefings before broader production completion:

- `morning_intraday_briefing`
- `afternoon_briefing`
- `closing_briefing`

The other six briefings remain in Telegram `dry_run`.

## Daily Contract

Each business day is isolated with exact-date Cloud Scheduler expressions.
The approved targets use live LLM mode, a run call budget of 10, zero retries,
and Telegram live mode. The non-target Jobs remain in sample mode, call budget
2, zero retries, and Telegram dry-run.

After the closing window, strict verification requires matching scheduled,
durable, and Telegram send manifests for all three targets. A live send from a
non-target briefing is a failure.

Only manifests whose evidence date matches the active day are eligible.
Durable output must match the namespace declared by the scheduled run; a newer
but unrelated durable manifest cannot be substituted.

## Recovery

Daily closeout restores all nine Cloud Run Jobs to sample mode, call budget 2,
zero retries, and Telegram dry-run. The regular Scheduler expressions are then
restored and kept enabled.

The primary closeout is a thread heartbeat. A date-specific Windows Task
Scheduler job is a local fallback. Exact-date Scheduler expressions prevent a
missed closeout from producing an unintended live run on a later day.

## Approval Boundaries

Phase 19 does not authorize:

- Telegram live operation outside the core three
- IAM or Secret changes
- PDF, web, or external report publication
- resource deletion

## Day 1 Status

`2026-07-27` is `FAIL_SAFE_RESTORED`; it does not count as an operating day.

- all three target pipelines completed and wrote matching scheduled, durable,
  and Telegram manifests;
- the three target Jobs had the intended live environment and call budget 10;
- each Telegram manifest recorded `blocked_by_policy`, zero API calls, and zero
  live-send confirmation because the generated Cloud Run args omitted
  `--confirm-live-send`;
- the strict verifier therefore failed 3/3 targets without sending a Telegram
  message;
- the first Windows closeout task exited nonzero during manifest processing and
  did not complete its own restore, so the operator immediately ran the
  approved safe-restore script;
- all nine Jobs are now `sample`, budget `2`, retries `0`, and Telegram
  `dry_run`; the three core Schedulers are enabled on their regular weekday
  expressions and no Job has `--confirm-live-send`;
- the plan generator now explicitly writes the confirmation arg for target
  live mode and rewrites all nine Job args without it during restore.

The next candidate day requires deployment of that generator fix, a fresh
exact-date Day 1 plan, and a new explicit controlled-live approval. Day 2 must
not be generated from this failed Day 1.

`2026-07-28` retry Day 1 is also `FAIL_SAFE_RESTORED`; it does not count as an
operating day. `afternoon_briefing` and `closing_briefing` each produced
namespace-matched live-send evidence, while `morning_intraday_briefing` ended
`repair_required` with `no_market_character` and no Telegram API call. The
strict verifier therefore failed 2/3 and the closeout restored every Job and
Scheduler to its safe base profile.

The root cause was local regular-repair effectiveness logic: an explicit
`no_market_character` instruction could be treated as complete when only a
narrative block changed. The repair path now requires the market-character
field itself to change before it accepts that route, allowing the configured
fallback route to run when the first repair is ineffective. This fix requires
an image-only deployment and a fresh Day 1 plan; Day 2 remains closed.

The repair was built as `phase19-market-character-20260728-r1` (digest
`sha256:577e5b91d6797c2c23b06ccafa83ab6e51eec973c97e578d4b505308561b5239`)
and applied image-only to all nine Jobs. The post-deploy safe-runtime guard
passed 9/9. A fresh Day 1 is armed for `2026-07-29 KST`: only the core three
use the exact-date live profile with budget 10 and `--confirm-live-send`; the
other six remain safe. This is still Day 1, not Day 2.

`2026-07-29` qualified as the first operating day: strict verification passed
3/3, all three target Telegram manifests were namespace-matched and
live-confirmed, and non-target live sends were zero. The closeout then restored
the nine Jobs and all Scheduler settings to their safe base profile. The next
business-day Day 2 plan for `2026-07-30` is generated as `READY_TO_ARM` only;
it has not changed any Cloud Run or Scheduler setting.

`2026-07-30` qualified as the second operating day under the same criteria:
strict verification passed 3/3, target live confirmations were 3/3, and
non-target live sends were zero. The all-nine safe restore passed again. The
final Day 3 plan for `2026-07-31` is generated as `READY_TO_ARM` only; no live
runtime or Scheduler setting has been changed for it.

Authoritative evidence:

```text
outputs/phase19_core3_rollout/2026-07-27/phase19_core3_day_plan.json
outputs/phase19_core3_rollout/2026-07-27/phase19_day1_arming_report.json
```

## Day 3 Safe Preparation - 2026-07-31

The generated `2026-07-31` Day 3 plan was not armed before its mandatory
10:30 KST deadline and is expired. No Cloud Run Job, Scheduler, IAM, Secret, or
Telegram state was changed for that plan. A read-only precheck confirmed all
nine Jobs at sample mode, call budget 2, zero retries, Telegram dry-run, with no
confirmation argument; all nine briefing Schedulers were enabled.

The next candidate is `2026-08-03 KST`. The approval-separated Phase 15BD plan
is `READY_FOR_OPERATOR_APPROVAL` and the Phase 19 plan is `READY_TO_ARM`. All six
generated PowerShell scripts parse with zero errors and the new read-only GCP
precheck passed. The plan remains non-mutating until a separate explicit
operator approval is given before 10:30 KST on the target day.

The target-day safety automation is now registered and verified without arming
Day 3. The active one-shot Codex heartbeat `phase19-day3-strict-closeout` wakes
this task at 16:40 KST. It runs the read-only safe precheck first and performs
strict closeout only when the runtime is not already at the safe base profile.
The Windows fallback `Phase19-20260803-1705-StrictCloseout` is `Ready` for
17:05 KST with `StartWhenAvailable` and `WakeToRun`. Its wrapper runs the
read-only precheck first, exits as a safe no-op when all nine Jobs already use
the safe base profile, and invokes the generated closeout script with explicit
confirmation only when restore is still required. The stale 2026-07-27 task
was not changed or deleted.

Registration did not arm a Job, update a Scheduler, execute Cloud Run, or call
Telegram. A post-registration read-only precheck remains PASS.

```text
outputs/phase15bd_controlled_production_rollout/2026-08-03/phase15bd_controlled_production_rollout_plan.json
outputs/phase19_core3_rollout/2026-08-03/phase19_core3_day_plan.json
```

## Day 3 Armed - 2026-07-31

The user approved the next step and Day 3 is now
`ARMED_WAITING_FOR_WINDOWS` for `2026-08-03 KST`. The core three Jobs alone use
live LLM mode, call budget 10, zero retries, Telegram live mode, and
`--confirm-live-send`. Their enabled Scheduler expressions are exact-date
10:40, 12:30, and 16:20 KST schedules for August 3.

The other six Jobs remain at sample mode, call budget 2, zero retries,
Telegram dry-run, and no confirmation argument. All nine briefing Schedulers
are enabled. Read-only post-arm verification passed target 3/3, non-target
6/6, and exact-date Scheduler 3/3. No Cloud Run execution or Telegram API call
was started by arming, and IAM and Secrets were unchanged.

Evidence:

```text
outputs/phase19_core3_rollout/2026-08-03/phase19_day3_arming_report.json
```

## Post-window Recovery and Automation Ownership - 2026-08-18

The `2026-08-10` Phase 15AB Core-3 batch was a scheduled dry-run evidence
window, not a new Phase 19 live operating day. On `2026-08-18`, the approved
restore script returned all nine briefing Jobs to `sample`, call budget `2`,
zero retries, and Telegram `dry_run`, then resumed the six non-target
Schedulers that had remained paused after that isolated window. A fresh
read-only all-nine inventory confirmed nine enabled Schedulers and nine safe
Job profiles. No IAM, Secret, image, or external-delivery change was made.

The date-scoped `2026-08-10` scheduled and durable manifests were fetched
locally for only morning intraday, afternoon, and closing. Phase 15H strict
verification passed `3/3`: each target completed with Telegram `dry_run` and
`api_call_performed=false`. The follow-up Phase 15I gate passed all five
checks with zero repository secret findings. This closes the evidence loop but
does not authorize any Telegram live, public-report, or Subscriber Web pilot
operation.

The local task inventory contains only the historical one-shot fallbacks
`Phase19-20260727-1705-StrictCloseout` and
`Phase19-20260803-1705-StrictCloseout`; both dates are past and neither is a
future restore safeguard. They were inspected read-only and left unchanged.
For every future isolated batch, arming is blocked until the operator records
and verifies both of the following for that exact date:

1. a same-day primary closeout heartbeat that runs the read-only precheck
   before a confirmed restore; and
2. a date-specific Windows fallback with a later deadline, `StartWhenAvailable`,
   a precheck-safe no-op path, a named owner, and an explicit expiry/rollback
   record.

If either protection is absent, expired, or not verifiable, keep all Jobs at
the safe profile and do not arm the batch. The recovery delay was caused by an
isolated-window restore not being completed after the scheduled date; it is
not evidence of a Telegram delivery failure.

Evidence:

```text
outputs/phase19_core3_rollout/2026-08-10/gcloud_15ab_restore.operator_run.ps1
outputs/phase15ab_limited_scheduled_dry_run_batch/2026-08-10/phase15h_first_window_verification_report.json
outputs/phase15ab_limited_scheduled_dry_run_batch/2026-08-10/phase15i_pre_live_security_gate_report.json
```
