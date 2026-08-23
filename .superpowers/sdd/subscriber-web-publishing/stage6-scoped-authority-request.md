# Stage 6 scoped-authority request template

Status: **TEMPLATE ONLY — NOT AUTHORIZATION**

This form records the smallest explicit scope needed to resume the Subscriber
Web pilot. Empty or unchecked fields do not authorize any provider call,
mutation, subscriber creation, invite delivery, or channel send.

## Values I confirmed read-only

- Project: `marketsignalnote-v2`
- Existing Cloud Run service region: `asia-northeast3`
- Cloud Run services / Jobs / Storage buckets: `2 / 9 / 2`
- Cloud Armor / URL-map / SSL resources: `0 / 0 / 0` in the available listing
- Subscriber Web/Core: not deployed

These are observations, not an approval to target or mutate them.

## Target resources

- GCP project: `________________________________`
- GCP region: `________________________________`
- Web/Core services: `subscriber-web` / `subscriber-core`
- URL map: `________________________________`
- SSL certificate: `________________________________`
- Cloud Armor policy: `________________________________`
- DNS zone or host: `________________________________`

## Read-only authority

- [ ] Credentialed provider probe
- [ ] Cloud Run/IAP/IAM resource reads
- [ ] URL-map/SSL/DNS/TLS resource reads
- [ ] Firestore/GCS/audit/HMAC validation
- [ ] Cloud Armor policy read

## Mutation authority (each item requires an explicit separate approval)

- [ ] Registry push of the recorded immutable image
- [ ] Cloud Run service creation/deploy
- [ ] IAM binding change
- [ ] Secret Manager change
- [ ] Load-balancer/URL-map/TLS change
- [ ] Cloud Armor change
- [ ] DNS change
- [ ] Rollback change

## Controlled pilot scope

- Audience / maximum cohort: `________________________________`
- Expiry (KST): `________________________________`
- Pilot owner: `________________________________`
- Rollback owner: `________________________________`
- Allowed channels: `________________________________`
- [ ] Real invite delivery approved
- [ ] Telegram/email/payment/social sends separately approved

## Immutable inputs to preserve

- Current local image evidence: `stage5b-container-revalidation-qa.json`
- Image ID: `sha256:b6baa7b5e203c7b74912b81b16ea6595ed694707468e2a8ac5ad1859909dfb98`
- Package checksum: `6f7b51bdfbce6f84e7c4ba468feee78abaa9cbccdd980dcd069cf765e4396b73`
- Tagged PDF SHA-256: `4843f614f6f2b0f2897f7f4d5de4a2e00e85c970d07dcfce530cc4df464c71a5`

The next execution step remains blocked until the filled scope is explicitly
approved. Until then, the provider mutation and send counters remain zero.
