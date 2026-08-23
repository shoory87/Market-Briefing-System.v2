# Goal Stage 5 — distributed rate-limit contract

Date: 2026-08-02 KST  
Scope: fake Firestore only; no provider call or mutation

## Verdict

**PASS for the production-shaped local contract.** The new
`FirestoreSubscriberRateLimiter` reuses the existing database-scoped
Firestore transaction/retry boundary. Seven tests cover atomic windows,
concurrent adapter instances, retry behavior, hashed subjects, corrupt-state
fail-closed behavior, database mismatch rejection, and the rate-limit
collection allowlist.

Machine-readable evidence: `output/subscriber-web/stage5-distributed-rate-limit-qa.json`.

## Remaining boundary

The adapter has not contacted real Firestore and Cloud Armor enforcement is not
implemented in application code. Resource-level provider validation and the
edge-policy gate remain separate approval-gated steps.
