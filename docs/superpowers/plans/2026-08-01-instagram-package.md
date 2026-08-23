# Instagram Publication Package Implementation Plan

> **Execution rule:** Implement one task at a time with TDD. A failed gate is
> diagnosed and repeated until PASS before the next task starts.

**Goal:** Build Phase B of the approved publication design: deterministic,
facts-locked weekly/monthly Instagram carousel packages in 4:5, 1:1 and 9:16
formats, with caption, hashtags and alt text, available for IAP-admin preview
and download without any external Instagram posting capability.

**Architecture:** Consume an already validated `publication_package.v1`; map
only its existing editorial facts into a frozen Instagram sidecar package;
render fixed HTML/CSS card documents through an isolated Chromium screenshot
engine; validate dimensions, overflow, contrast, checksums and disclosure;
write every asset under the existing immutable content-hash prefix and commit
`instagram_manifest.json` last. Dashboard reads and audits only allowlisted
assets. The original publication package, Telegram state, Scheduler and Jobs
remain unchanged.

**Tech stack:** Python 3.11+, Pydantic 2, Jinja2, FastAPI, Playwright/Chromium,
standard-library PNG/ZIP validation, GCS create-only storage, `unittest`.

## Global constraints

- Initial eligibility is only `weekly_strategy_report` and
  `monthly_strategy_report`.
- Use only facts and sentences present in `publication_package.v1`; do not add
  numbers, stock judgments or unsupported claims.
- Never create buy/sell recommendations, targets, stop-losses or portfolio
  weights.
- Do not expose raw gap labels, Secret-like strings, local paths or unsafe URLs.
- Text and numbers are deterministic HTML/CSS layers. No generated-image model
  may draw them.
- A partial card/layout failure makes the whole Instagram package unavailable;
  no completed manifest is written.
- No `/post`, `/publish`, Meta API, Instagram credential, public link or
  automatic posting implementation is allowed.
- Keep `final_briefing.parts` and all Telegram delivery behavior unchanged.
- No GCP deployment, IAM mutation or external call is authorized by this plan.
- This workspace is not a Git repository; do not initialize or publish one.

## Immutable output layout

```text
publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/instagram/
  {renderer_version}/{instagram_package_hash}/
    4x5/carousel-01.png ... carousel-05.png
    1x1/carousel-01.png ... carousel-05.png
    9x16/carousel-01.png ... carousel-05.png
    caption.txt
    hashtags.txt
    alt-text.json
    instagram-package.zip
    instagram_package.json
    instagram_manifest.json
```

The exact card count may be 3-5 according to available approved content, but
all three layouts must contain the same ordered cards and facts.

---

### Task 1: Frozen Instagram Contract And Eligibility

**Files:**
- Create: `market_briefing/instagram_models.py`
- Create: `schemas/instagram-package.schema.json`
- Create: `tests/test_instagram_models.py`

**Contract:**
- `InstagramCard`: `card_id`, `sequence`, `role`, `eyebrow`, `title`, `body`,
  optional `bullets`, `source_labels`, `alt_text`.
- `InstagramEditorial`: ordered cards, caption, hashtags, disclosure.
- `InstagramPackage`: base publication identity/content hash, renderer version,
  editorial and expected layouts.
- `InstagramAsset` and `InstagramManifest`: fixed path, checksum, dimensions,
  generation/QA status.
- Allowed layouts are exactly `4x5`, `1x1`, `9x16`, mapped to 1080x1350,
  1080x1080 and 1080x1920.

- [x] Write RED tests for frozen models, safe IDs, layout/dimension mapping,
  checksum patterns, duplicate sequence/asset rejection and JSON schema parity.
- [x] Implement strict Pydantic models with `extra="forbid"`, bounded strings
  and arrays, and cross-field manifest validation.
- [x] Add eligibility tests: only weekly/monthly, facts locked, publish eligible,
  unresolved blocks 0; fixed non-echoing error codes on failure.
- [x] Run:

```powershell
python -m unittest tests.test_instagram_models
```

**PASS:** all positive/negative model and schema cases pass.

---

### Task 2: Deterministic Card, Caption, Hashtag And Alt-Text Builder

**Files:**
- Create: `market_briefing/instagram_builder.py`
- Create: `tests/test_instagram_builder.py`

**Mapping:**

```text
card 1: title + market character + summary
card 2: core judgment
card 3: liquidity quality and the highest-priority supply/turnover section
card 4: next highest-priority industry/CAPEX/event section when available
card 5: checkpoints + visible non-recommendation disclosure
caption: title, summary, core judgment, checkpoints, source labels, disclosure
hashtags: fixed project/topic allowlist derived from briefing type, max 15
alt text: card role and all visible facts in natural Korean
```

- [x] Write RED tests proving the same package produces byte-stable JSON and
  ordered 3-5 cards in all three layouts.
- [x] Test that every visible sentence is a substring or deterministic label
  derived from the source package; no new number may appear.
- [x] Test weekly/monthly fixtures, missing optional sections, source-less safe
  fallback, length boundaries and prohibited-language/raw-label rejection.
- [x] Implement the smallest builder using existing publication safety guards.
- [x] Run:

```powershell
python -m unittest tests.test_instagram_builder
```

**PASS:** deterministic source-faithful package, caption, hashtags and alt text.

---

### Task 3: Script-Free Card HTML/CSS And Chromium PNG Renderer

**Files:**
- Create: `market_briefing/renderer/instagram.py`
- Create: `market_briefing/publication_templates/instagram_card.html`
- Create: `market_briefing/publication_static/instagram_card.css`
- Create: `tests/test_instagram_renderer.py`
- Modify: `pyproject.toml`
- Modify: `Dockerfile.publisher` only if an additional deterministic font is
  required; do not alter the nine-Job `Dockerfile`.

**Interfaces:**
- `render_instagram_card_document(card, layout) -> bytes`
- `InstagramImageEngine.render(html, width, height) -> InstagramRenderResult`
- `PlaywrightInstagramImageEngine` screenshots only the fixed card root.
- `render_instagram_png(...)` validates PNG signature, IHDR dimensions, no
  horizontal/vertical overflow and no renderer exception.

- [x] Write fake-engine RED tests for exact HTML handoff, PNG signature,
  dimensions, overflow failure and fixed error normalization.
- [x] Implement autoescaped script-free template with embedded CSS, safe font
  stack, source marker, card position and disclosure treatment.
- [x] Add static contrast tests using WCAG relative luminance; normal text must
  be at least 4.5:1 and large text at least 3:1.
- [x] Add exact 4:5/1:1/9:16 tests and verify no network resource URL or script.
- [x] Run:

```powershell
python -m unittest tests.test_instagram_renderer
```

**PASS:** renderer contract passes with deterministic dimensions and overflow
fail-closed behavior.

---

### Task 4: Create-Only Instagram Worker, Manifest-Last And CLI

**Files:**
- Create: `market_briefing/instagram_worker.py`
- Create: `market_briefing/cli_parser_instagram.py`
- Create: `market_briefing/cli_handlers_instagram.py`
- Create: `tests/test_instagram_worker.py`
- Create: `tests/test_instagram_cli.py`
- Modify: `market_briefing/cli_parser.py`

**Flow:**

```text
read and checksum publication_package.json + publication_manifest.json
revalidate base package identity/status/checksum
build Instagram package
render every card in all three layouts in memory
build deterministic text/json/ZIP assets
write assets create-only
write instagram_package.json
write instagram_manifest.json last
```

- [x] Write RED tests for 3 layouts, exact asset checksums, deterministic ZIP
  entries/timestamps, manifest-last order and base identity mismatch.
- [x] Test that one PNG/overflow/write failure produces no completed Instagram
  manifest and never changes Phase A artifacts.
- [x] Reuse exact-byte idempotent collision handling; reject any differing
  pre-existing object.
- [x] Add local and GCS CLI commands with explicit `--publication-prefix` and no
  post/publish option.
- [x] Run:

```powershell
python -m unittest tests.test_instagram_worker tests.test_instagram_cli
```

**PASS:** complete immutable sidecar or fail-closed incomplete prefix only.

---

### Task 5: Dashboard Instagram Preview And Audited Downloads

**Files:**
- Create: `market_briefing/dashboard_instagram.py`
- Create: `market_briefing/dashboard_instagram_routes.py`
- Create: `market_briefing/dashboard_templates/instagram_detail.html`
- Create: `tests/test_dashboard_instagram.py`
- Create: `tests/test_dashboard_instagram_routes.py`
- Modify: `market_briefing/dashboard_app.py`
- Modify: `market_briefing/dashboard_app_factory.py`
- Modify: `market_briefing/dashboard_templates/publication_detail.html`
- Modify: `market_briefing/dashboard_static/dashboard.css`
- Modify: `market_briefing/dashboard_publication_audit.py`

**Routes:**

```text
GET /publications/{identity}/instagram
GET /publications/{identity}/instagram/card/{layout}/{sequence}
GET /publications/{identity}/instagram/download/{asset_id}
```

All `layout`, `sequence` and `asset_id` inputs are strict allowlists resolved
server-side. The download allowlist covers only package ZIP, caption, hashtags,
alt text and individual manifest-listed cards.

- [x] Write RED tests for available/unavailable UI, card grid, layout selector,
  alt text, safe filenames and no interactive post button.
- [x] Revalidate sidecar identity, base content hash, manifest-last state,
  checksums, dimensions and QA before preview/download.
- [x] Reuse the Phase A server-side IAP verifier and create-only access audit;
  authentication/audit failure must return 403/503 without asset body.
- [x] Add route inventory tests proving no post/publish route or method exists.
- [x] Run:

```powershell
python -m unittest tests.test_dashboard_instagram tests.test_dashboard_instagram_routes
```

**PASS:** IAP-admin review/download only; no external channel action.

---

### Task 6: Phase B End-To-End And Real Visual QA

**Files:**
- Create: `tests/test_instagram_phase_b_end_to_end.py`
- Create: `tests/instagram_phase_b_container_smoke.py`

- [x] Build weekly and monthly packages from immutable approved fixtures and
  assert source bytes and Phase A artifacts remain unchanged.
- [x] Load the output through Dashboard preview/download routes and verify all
  checksums, audit events and safe MIME/disposition values.
- [x] Build the final `Dockerfile.publisher` image and render every card in
  4:5, 1:1 and 9:16 with real Chromium.
- [x] At 375/768/1280 and light/dark verify card grid overflow 0, visible focus,
  readable alt text, no post control and console errors 0.
- [x] Inspect representative PNGs at original resolution and verify Korean
  glyphs, clipping, contrast, sources and disclosure.
- [x] Emit a bounded `instagram-phase-b-container-smoke.json` with card/layout
  counts, dimensions, checksums and external/GCP/Telegram call counts.

**PASS:** weekly/monthly package, 3 layouts, visual QA and audited downloads all
pass in the final image.

---

### Task 7: Security, Regression, Documentation And Phase B PASS

**Files:**
- Create: `docs/PHASE21_INSTAGRAM_PACKAGE.md`
- Modify: `README.md`
- Modify: `docs/ROADMAP.md`
- Modify: `docs/PLANS.md`
- Modify: `docs/BRIEFING_OUTPUT_CONTRACT.md`

- [x] Run the focused Phase B suite including affected Phase A publication and
  Dashboard audit tests.
- [x] Run `python -m unittest discover -s tests` and require zero failures and
  errors.
- [x] Run:

```powershell
rg -n -i "instagram.*(post|publish|token|api)|graph\.facebook|telegram.*send|secrets versions access|add-iam-policy-binding" market_briefing tests
```

- [x] Review every match. Only model/UI labels and explicit negative tests may
  appear in new Phase B files.
- [x] Record exact test counts, image ID, fixture content hashes, card counts,
  visual results, known limitations and zero mutation/publication/call evidence.
- [x] Mark Phase B `PASS` only when all gates below pass:

```text
focused suite PASS
full regression PASS
weekly/monthly deterministic package PASS
4:5, 1:1, 9:16 dimensions and overflow PASS
375/768/1280 light/dark Dashboard PASS
IAP and create-only download audit PASS
security scan reviewed
documentation synchronized
GCP mutation 0
Instagram API/post count 0
Telegram API call 0
```

After Phase B PASS, keep the Goal active and write the separate Phase C YouTube
package plan. Do not mark Phase C or the overall Goal complete early.
