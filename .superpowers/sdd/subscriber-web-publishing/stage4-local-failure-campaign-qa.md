# Stage 4 local failure campaign

Status: `PASS_LOCAL_FAILURE_CAMPAIGN`

The three-test campaign covers a Core timeout boundary, coordinator recreation
with shared publication storage, and managed-HMAC key unavailability. All tests
passed without provider calls, public publication, or channel sends.

The campaign is intentionally not presented as a real process-restart,
Firestore/GCS, managed-secret, or Cloud Armor proof. Those resource-backed
checks remain approval-gated.
