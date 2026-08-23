# YouTube Review Package Implementation Plan

> **For Codex:** Use `superpowers:executing-plans` and
> `superpowers:test-driven-development`. Complete each task RED -> GREEN ->
> focused PASS before moving to the next task. If a gate fails, stop Phase C,
> diagnose with `superpowers:systematic-debugging`, amend this plan if needed,
> and repeat the same gate. Do not mark the active Goal complete before Task 7.

**Goal:** Build Phase C of the approved publication design: deterministic,
facts-locked weekly/monthly YouTube long-form and Shorts review packages that
an IAP administrator can inspect and download without generating a video,
uploading to YouTube, publishing a link, mutating GCP, or calling Telegram.

**Architecture:** Consume an already validated `publication_package.v1` and
derive a frozen YouTube sidecar. Store source-exact claims with stable fact
references and render only deterministic connective language around them.
Write Markdown, JSON and deterministic ZIP assets under an adapter/package-hash
immutable prefix, then write `youtube_manifest.json` last. Dashboard discovers
current or previous valid versions and audits allowlisted preview/download
access. Original publication, Instagram, Telegram, Scheduler and Job state are
read-only inputs.

**Tech stack:** Python 3.11+, Pydantic 2, FastAPI/Jinja2, standard-library
JSON/Markdown/ZIP handling, GCS create-only storage, `unittest`, final
`Dockerfile.publisher` smoke.

## Global constraints

- Eligibility is only `weekly_strategy_report` and
  `monthly_strategy_report`.
- Use only facts, numbers, judgments, source labels and data refs already in
  `publication_package.v1`. Do not call an LLM or external research tool.
- Every factual narration claim must be stored source-exact with a stable
  source path/fact ID. Only enumerated neutral transitions may be generated.
- Long-form target is 5-8 minutes and Shorts target is at most 60 seconds under
  one documented deterministic Korean speaking-rate estimator. Insufficient
  approved material must fail with `insufficient_youtube_facts`; never pad by
  repeating or inventing claims.
- Provide exactly three title candidates and two or three thumbnail phrases,
  all source-exact or deterministic joins of source-exact fragments.
- Chapters, pinned comment, description, B-roll and chart suggestions may add
  structure but not facts. A chart suggestion requires at least one existing
  `data_ref`; no chart or media file is generated.
- Reuse publication safety for investment instructions, target/stop/allocation,
  raw gap labels, Secret-like strings, local paths and unsafe URLs.
- No video/audio/image generation, YouTube Data API, OAuth credential, upload,
  publish, scheduling, public link or automatic posting implementation.
- Keep `final_briefing.parts` and all Telegram behavior unchanged.
- No GCP deployment, IAM mutation or external call is authorized by this plan.
- This workspace is not a Git repository; do not initialize or publish one.

## Immutable output layout

```text
publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/youtube/
  {adapter_version}/{youtube_package_hash}/
    youtube_package.json
    long_script.md
    shorts_script.md
    video_prompt.md
    youtube-package.zip
    youtube_manifest.json
```

`youtube_manifest.json` is the completion marker and is always written last.
The ZIP contains the four review artifacts, uses a fixed timestamp and sorted
entry order, and must be byte-identical on retry.

---

### Task 1: Frozen YouTube Contract, Schema And Eligibility

**Files:**
- Create: `market_briefing/youtube_models.py`
- Create: `schemas/youtube-package.schema.json`
- Create: `schemas/youtube-manifest.schema.json`
- Create: `tests/test_youtube_models.py`
- Modify: `market_briefing/schema_validation.py` only if a cross-field keyword
  is unavoidable; preserve every existing schema test.

**Contract:**
- `YouTubeFact`: stable fact ID, source path, exact text, source/data refs.
- `YouTubeSegment`: sequence, role, exact fact IDs, neutral transition ID and
  estimated seconds.
- `YouTubeChapter`: monotonic start seconds/timecode, title and segment IDs.
- `YouTubeSceneSuggestion`: segment ID, B-roll category, optional chart refs;
  chart refs must be a subset of input `data_refs`.
- `YouTubeEditorial`: exactly three titles, 2-3 thumbnail phrases,
  description, long/Shorts segment sets, chapters, pinned comment, scenes,
  sources and disclosure.
- `YouTubePackage`: base identity, adapter version, deterministic duration
  profile, editorial and canonical package hash.
- `YouTubeAsset` and `YouTubeManifest`: fixed object key, MIME, checksum,
  GENERATED/QA status and identity-bound immutable prefix.

- [x] Write RED tests for frozen/extra-forbid models, safe IDs, exact candidate
  counts, segment/fact uniqueness, monotonic chapters, duration bounds,
  chart/data-ref subset, checksums, manifest status/prefix parity and schema
  parity.
- [x] Add eligibility RED tests for non-weekly/monthly, unlocked facts,
  unresolved blocks, non-publishable input and insufficient fact material.
- [x] Implement the smallest strict models and canonical hash. All failures use
  fixed non-echoing codes.
- [x] Run:

```powershell
python -m unittest tests.test_youtube_models
```

**PASS:** model and JSON Schema accept/reject the same valid and adversarial
payloads; no artifact is written.

---

### Task 2: Facts-Locked Editorial Builder And Duration QA

**Files:**
- Create: `market_briefing/youtube_builder.py`
- Create: `tests/test_youtube_builder.py`
- Modify: `market_briefing/publication_safety.py`
- Modify: `tests/test_publication_safety.py`

- [x] Write RED tests that extract every visible/narrated claim and prove it is
  byte-for-byte present at its declared source path in the base package.
- [x] Test exactly three bounded title candidates, 2-3 thumbnail phrases,
  long-form 300-480 estimated seconds, Shorts 1-60 seconds, monotonic chapters,
  description, pinned comment, source list and disclosure.
- [x] Test semantic coverage and ordering: opening/market character, core
  judgment, liquidity/flow, industry/event context, risk/base cases, next
  checkpoints and disclosure. Missing optional sections may be skipped but
  required roles may not be fabricated.
- [x] Test insufficient approved text, duplicate facts, source-less safe label,
  unsupported numbers, investment-language variants, raw labels, paths and
  Secret corpus. Fixed errors must not echo input.
- [x] Implement a documented deterministic duration estimator and enumerated
  transition catalog. Repetition cannot be used to satisfy a duration bound.
- [x] Run:

```powershell
python -m unittest tests.test_youtube_builder tests.test_publication_safety
```

**PASS:** weekly/monthly packages are deterministic, source-faithful, in the
duration bounds and free of unsupported claims.

---

### Task 3: Deterministic Markdown And Facts-Locked Video Prompt

**Files:**
- Create: `market_briefing/youtube_renderer.py`
- Create: `market_briefing/publication_templates/youtube_long_script.md`
- Create: `market_briefing/publication_templates/youtube_shorts_script.md`
- Create: `market_briefing/publication_templates/youtube_video_prompt.md`
- Create: `tests/test_youtube_renderer.py`

- [x] Write RED tests for exact UTF-8 bytes, stable headings/order, LF newlines,
  no raw HTML/script, no local path, and no network/resource URL introduced by
  the renderer.
- [x] Test long script includes chapters/timecodes, source-exact narration and
  disclosure; Shorts includes hook, key facts, checkpoints and disclosure
  without exceeding its duration contract.
- [x] Test video prompt declares exact narration/on-screen-text lock, scene
  order, B-roll categories, chart `data_ref`s and explicit no-invention/no-
  investment-advice/no-upload boundaries.
- [x] Implement minimal deterministic template rendering; do not use Markdown
  extensions that execute or fetch content.
- [x] Run:

```powershell
python -m unittest tests.test_youtube_renderer
```

**PASS:** all four canonical review artifacts are stable and facts-locked.

---

### Task 4: Create-Only Worker, Manifest-Last, ZIP And CLI

**Files:**
- Create: `market_briefing/youtube_worker.py`
- Create: `market_briefing/cli_parser_youtube.py`
- Create: `market_briefing/cli_handlers_youtube.py`
- Create: `tests/test_youtube_worker.py`
- Create: `tests/test_youtube_cli.py`
- Modify: `market_briefing/cli_parser.py`
- Modify: `market_briefing/cli.py`
- Modify: `tests/test_cli_command_surface.py`

- [x] Write RED tests for six expected objects, exact checksums/MIME, sorted
  fixed-timestamp ZIP, source immutability and manifest-last write order.
- [x] Test render/write/ZIP/checksum failure writes no completed manifest;
  retry accepts exact bytes only and rejects differing collisions.
- [x] Implement `youtube-build` and `youtube-build-gcs` with explicit
  `--publication-prefix`; credentials remain ambient and no credential flag is
  accepted.
- [x] Add command/help inventory tests proving there is no video generate,
  upload, publish, schedule, OAuth, API-key or Telegram option.
- [x] Run:

```powershell
python -m unittest tests.test_youtube_worker tests.test_youtube_cli tests.test_cli_command_surface
```

**PASS:** local/GCS review-package generation is create-only, deterministic
and isolated from external channel actions.

---

### Task 5: Dashboard YouTube Review And Audited Downloads

**Files:**
- Create: `market_briefing/dashboard_youtube.py`
- Create: `market_briefing/dashboard_youtube_routes.py`
- Create: `market_briefing/dashboard_templates/youtube_detail.html`
- Create: `tests/test_dashboard_youtube.py`
- Create: `tests/test_dashboard_youtube_routes.py`
- Modify: `market_briefing/dashboard_publications.py`
- Modify: `market_briefing/dashboard_publication_audit.py`
- Modify: `market_briefing/dashboard_app.py`
- Modify: `market_briefing/dashboard_templates/publication_detail.html`
- Modify: `market_briefing/dashboard_static/dashboard.css`

- [x] Write RED tests for unavailable/available YouTube status, title and
  thumbnail candidates, long/Shorts/prompt text panels, chapters, sources and
  disabled upload/publication notice.
- [x] Discover current or previous valid manifest versions. Revalidate base
  identity, canonical package hash, adapter version, prefix, status, asset set,
  checksum, MIME and bounded UTF-8 text before display/download.
- [x] Reuse server-side IAP verification and create-only access audit for the
  detail preview and each allowlisted asset. Audit failure returns 503 and no
  asset body; unauthenticated access returns 403.
- [x] Use fixed asset IDs and safe filenames/dispositions. Browser input may
  never become an object key, MIME, filename or path.
- [x] Add route/method inventory tests proving no generate/upload/post/publish/
  schedule route or mutation method exists.
- [x] Run:

```powershell
python -m unittest tests.test_dashboard_youtube tests.test_dashboard_youtube_routes tests.test_dashboard_publication_audit
```

**PASS:** IAP-admin preview/download only; no external channel action.

---

### Task 6: Phase C End-To-End, Browser And Final-Image QA

**Files:**
- Create: `tests/test_youtube_phase_c_end_to_end.py`
- Create: `tests/youtube_phase_c_container_smoke.py`

- [x] Build weekly and monthly packages from sufficiently rich immutable
  approved fixtures and prove base, Phase A and Phase B assets are unchanged.
- [x] Verify source-exact claim/fact mapping, 5-8 minute long estimate, <=60
  second Shorts estimate, deterministic Markdown/JSON/ZIP and audited download.
- [x] Run Dashboard at 375/768/1280 and light/dark. Require overflow 0, console
  errors 0, missing labels 0, visible focus, minimum 44px actions and upload/
  publish controls 0.
- [x] Use a Python socket guard and browser route guard. Any external attempt
  must make `status=FAIL`; derive GCP/YouTube/Telegram counts from observed
  targets rather than constants.
- [x] Build the final `Dockerfile.publisher` image and run Phase A, Phase B and
  Phase C smokes using application code baked under `/app`.
- [x] Emit bounded `youtube-phase-c-container-smoke.json` with duration,
  artifact, hash, browser and measured call/mutation counts.

**PASS:** weekly/monthly YouTube review packages and all prior publication
channels pass in the final image.

---

### Task 7: Security, Regression, Documentation And Goal PASS

**Files:**
- Create: `docs/PHASE22_YOUTUBE_REVIEW_PACKAGE.md`
- Modify: `README.md`
- Modify: `docs/ROADMAP.md`
- Modify: `docs/PLANS.md`
- Modify: `docs/BRIEFING_OUTPUT_CONTRACT.md`

- [x] Run the focused Phase C suite plus affected Phase A/B publication,
  Dashboard IAP/audit, safety and schema tests.
- [x] Run `python -m unittest discover -s tests` with zero failures/errors.
- [x] Run:

```powershell
rg -n -i "youtube.*(upload|publish|post|oauth|token|api|schedule)|youtu\.be|youtube\.com/(?:upload|watch)|telegram.*send|secrets versions access|add-iam-policy-binding" market_briefing tests
```

- [x] Review every match. New Phase C runtime may contain only review-package
  model/UI labels; mutation/API terms may appear only in explicit negative
  tests and measured smoke fields.
- [x] Obtain independent code review with no Critical/Important findings.
- [x] Record exact test counts, final image ID, adapter/package/base hashes,
  duration estimates, artifacts, browser results, known limitations and
  measured zero mutation/publication/call evidence.
- [x] Mark Phase C and the overall active Goal complete only when all gates pass:

```text
focused suite PASS
full regression PASS
weekly/monthly deterministic package PASS
long 5-8 minute and Shorts <=60 second contracts PASS
source-exact facts and prompt lock PASS
375/768/1280 light/dark Dashboard PASS
IAP and create-only access audit PASS
security scan and independent review PASS
documentation synchronized
GCP mutation 0
YouTube API/generate/upload/publish count 0
Instagram API/post count 0
Telegram API call 0
```

If any item is blocked, keep the Goal active, fix the cause and repeat the same
gate. Do not complete the Goal merely because the plan or an intermediate task
finished.
