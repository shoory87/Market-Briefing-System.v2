# Goal Stage 5 — current-code immutable image revalidation

Date: 2026-08-02 KST  
Scope: local Docker image only; no registry push or deployment

## Verdict

**PASS.** The current code was rebuilt as
`market-briefing-subscriber:stage5` with image ID
`sha256:b2e3370ef6262963c2a81bffd1e0f63dc4dd4bb73c52598c2829ffa6a4f97339`.
The same image ran the deterministic Subscriber Web smoke, included templates
and static package data, and imported the distributed limiter. All five
external mutation/send counters were zero.

Earlier revalidation evidence: `output/subscriber-web/stage5-container-revalidation-qa.json`.
The current post-allowlist image is recorded at
`output/subscriber-web/stage5b-container-revalidation-qa.json`.
