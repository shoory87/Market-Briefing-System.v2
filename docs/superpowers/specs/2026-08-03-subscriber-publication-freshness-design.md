# Subscriber Publication Freshness and Incident-Alert Design

Date: 2026-08-03 KST  
Goal stage: Stage 8 after dependency-aware readiness PASS

## Goal

Add a read-only, testable freshness monitor for weekly and monthly subscriber
publications. It must produce a redacted evidence record and a channel-neutral
incident event without sending Telegram, email, payment, or social messages.

## Scope

The monitor consumes the existing `SubscriberPublicationReader.recent(now,
limit)` contract and an injected KST clock. It evaluates only verified release
metadata; it never reads subscriber sessions, invites, raw assets, or secrets.

The first policy is intentionally explicit:

- `weekly`: latest release is fresh when its issue date is 0–14 calendar days
  before the evaluation date.
- `monthly`: latest release is fresh when its issue date is 0–45 calendar days
  before the evaluation date.
- A future issue date is `future` and never fresh.
- No release is `missing`.
- Adapter/read failures are `dependency_error` and include only a bounded
  category name.

Freshness is an operator signal and is separate from `/readyz`; stale or missing
content must not make a healthy process appear dependency-unready.

## Architecture

Create a small `subscriber_freshness` module with immutable policy, result, and
incident types. `SubscriberPublicationFreshnessMonitor.evaluate()` returns a
typed report for both briefing kinds. The report can be serialized to JSON with
only evaluation date, policy age, status, latest issue date, age, and safe
counts. No title, summary, release identifier, URL, checksum, token, or secret
is included.

The monitor derives a deterministic SHA-256 `event_digest` from the safe report
fields. A `SubscriberFreshnessIncident` contains `event_type`, `severity`,
`status`, `briefing_type`, `reason`, and `event_digest`. It is an evidence/event
boundary only; it has no transport or Telegram dependency.

The first delivery surface is a local/operator probe callable from tests and
the private Core operator route `GET /core/ops/publication-freshness`, which
requires the existing verified `dashboard_admin` caller. Cloud Scheduler,
Pub/Sub, alert-policy creation, and any external channel delivery are
explicitly out of this stage and require a later Goal with separate approval.

The route is never installed on Subscriber Web/public hosts. When the monitor
is unavailable it returns a generic 503; otherwise it returns only the safe
report fields described above.

## Status and failure rules

The aggregate report is `fresh` only when both weekly and monthly checks are
fresh. Otherwise it is `attention_required`. Individual statuses are one of
`fresh`, `stale`, `missing`, `future`, or `dependency_error`.

The monitor must catch only known adapter/configuration failures and convert
them to `dependency_error` with category `publication_store`. It must not catch
or expose arbitrary payload text. A stale/missing/future report is a normal
read-only result, not an exception and not an external send trigger.

## Evidence and acceptance

Stage 8 PASS requires:

1. Unit tests prove fresh, stale, missing, future, dependency-error, stable
   digest, redaction, and no-transport behavior.
2. The full existing test suite remains green.
3. A machine-readable Stage 8 evidence JSON records the policy, result shape,
   test counts, and zero external sends.
4. The runbook records this monitor as PASS and names Scheduler/alert wiring as
   the next separate stage.

No Cloud DNS, Load Balancer, SSL, Cloud Armor, IAM, Secret Manager, Telegram,
email, payment, or social mutation is part of this design.
