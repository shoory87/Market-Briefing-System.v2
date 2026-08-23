# Subscriber Web controlled pilot runbook (approval-gated)

Status: **NOT EXECUTED**  
This document is a stop-gated handoff for a separately authorized operator.
It contains no credentials, subscriber identifiers, or executable cloud command.

## Preconditions

- [ ] Written approval names the pilot audience, maximum cohort, expiry, owner,
  rollback owner, and allowed external channels.
- [ ] Immutable image digest and publication package checksum are recorded from
  the current PASS evidence; mutable tags are rejected.
- [ ] Resource-level Cloud Run/IAP/URL-map/SSL and audit-storage checks pass in
  a credentialed read-only session.
- [ ] Real Firestore limiter provider behavior and Cloud Armor enforcement are
  evidenced or explicitly accepted as documented pilot exceptions.
- [ ] No Telegram/email/payment/social send is included unless separately
  approved; this project currently remains zero-send.

## Execution gates

1. Run the approved preflight and stop on any digest, IAM, IAP, TLS, audit, or
   limiter mismatch.
2. Create only the approved pilot subscriber(s), with bounded expiry and a
   one-time invite. Never paste raw invite tokens into logs or documents.
3. Verify public teaser, authenticated HTML, and PDF access from the approved
   browser path; capture checksums and audit events.
4. Exercise revocation and expiry, then verify the old session and assets are
   denied without exposing provider details.
5. Record zero-send counters and evidence before deciding whether to extend or
   roll back. Rollback is a separate approved action, not an automatic retry.

## Stop conditions

Stop immediately for any public core access, missing IAP identity, mutable
artifact, checksum mismatch, audit failure, unbounded error detail, cross-
subscriber read, limiter bypass, unexpected external call, or counter above
zero. Preserve the evidence and escalate to the named owner.
