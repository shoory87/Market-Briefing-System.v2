# Goal Stage 5 — edge policy readiness

Date: 2026-08-02 KST  
Scope: design contract only; no Cloud Armor, load-balancer, DNS, or TLS mutation

The design contract is now recorded as machine-readable evidence. It keeps
Cloud Armor limited to edge IP-abuse mitigation, leaves subscriber entitlement
to Core, requires the two-host public/private split, restricts Cloud Run
ingress to load-balancer paths, disables the default `run.app` URL, and excludes
Core from public routing.

Evidence: `output/subscriber-web/stage5-edge-policy-readiness.json`.

Provider verification remains deferred because the inspected project has no
`subscriber-web` or `subscriber-core` services and URL-map/SSL probes were not
authorized/successful. No external mutation occurred.
