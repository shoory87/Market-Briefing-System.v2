# Dashboard Publication Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build Phase A of the approved publication design: immutable `publication_package.v1`, HTML/PDF artifacts, a publication worker boundary, and an IAP-only Dashboard library with safe preview and download.

**Architecture:** Validated durable run artifacts are normalized into one facts-locked publication package. A separate publication worker renders standalone HTML and derives PDF through an optional Chromium engine, writes assets under a content-hash GCS prefix, and commits the manifest last. The Dashboard remains read-only for publication artifacts and exposes only allowlisted library, preview, and download routes.

**Tech Stack:** Python 3.11+, Pydantic 2, Jinja2, FastAPI, Google Cloud Storage, optional Playwright/Chromium for PDF, `unittest`, existing Dashboard CSS/Jinja conventions.

## Global Constraints

- Preserve `final_briefing.parts` as the only direct Telegram sender input.
- Never generate buy/sell recommendations, targets, stop-losses, or portfolio weights.
- Require facts lock, no unresolved BLOCK, passed professional review, and matching date/type/namespace before publication.
- Do not expose raw data-gap labels, local credential paths, Secrets, tokens, or authorization data.
- Do not add public routes, external posting APIs, Instagram posting, YouTube upload, or Telegram calls in Phase A.
- Do not expand existing Dashboard Cloud Run/Scheduler operation permissions.
- Publication worker writes immutable content-hash paths and writes `publication_manifest.json` last.
- A channel failure never changes the original briefing, Telegram state, Job profile, or Scheduler.
- No GCP deployment or IAM mutation is authorized by this implementation plan.
- This workspace is not a Git repository. Do not run `git init`, commit, push, or create a PR; the active Goal is the task checkpoint record.

---

## File Structure

### New publication domain files

- `market_briefing/publication_models.py`: frozen Pydantic package, section, source, safety, asset, and manifest contracts.
- `schemas/publication-package.schema.json`: external JSON contract for `publication_package.v1`.
- `market_briefing/publication_safety.py`: prohibited-language, internal-path, raw-label, and publish-eligibility guards.
- `market_briefing/publication_builder.py`: typed durable artifact loader and normalized package builder.
- `market_briefing/publication_storage.py`: safe local/GCS readers and create-only writers, object-key validation, immutable layout.
- `market_briefing/publication_worker.py`: build orchestration, renderer isolation, manifest-last behavior.
- `market_briefing/renderer/html.py`: standalone semantic HTML renderer.
- `market_briefing/renderer/pdf.py`: HTML-to-PDF engine protocol and lazy Playwright implementation.
- `market_briefing/publication_templates/report.html`: shared daily/strategy report document.
- `market_briefing/publication_static/report.css`: screen and print rules embedded into standalone HTML.
- `market_briefing/cli_parser_publication.py`: local and GCS publication commands.
- `market_briefing/cli_handlers_publication.py`: CLI boundary and safe error normalization.
- `Dockerfile.publisher`: optional Chromium publication worker image; does not alter the nine briefing Jobs image.

### New Dashboard files

- `market_briefing/dashboard_publications.py`: publication snapshots, GCS grouping, detail, and allowlisted asset lookup.
- `market_briefing/dashboard_publication_routes.py`: library, detail, report preview, and download routes.
- `market_briefing/dashboard_templates/library.html`: publication library.
- `market_briefing/dashboard_templates/publication_detail.html`: report metadata and format actions.
- `tests/dashboard_publications_preview_app.py`: local browser-QA fixture app.

### Modified files

- `pyproject.toml`: package publication templates/CSS and add optional PDF dependency.
- `market_briefing/cli_parser.py`: register publication commands.
- `market_briefing/dashboard_gcs_store.py`: safe byte reads without write capability.
- `market_briefing/dashboard_app.py`: optional publication route registration and asset-version inputs.
- `market_briefing/dashboard_app_factory.py`: construct publication read repository only.
- `market_briefing/dashboard_templates/base.html`: add `브리핑 라이브러리` desktop/mobile navigation.
- `market_briefing/dashboard_static/dashboard.css`: library/detail responsive styles.
- `README.md`, `docs/ROADMAP.md`, `docs/PLANS.md`, `docs/BRIEFING_OUTPUT_CONTRACT.md`: Phase A contract and status.
- `docs/PHASE20_DASHBOARD_PUBLICATION_FOUNDATION.md`: verification and deployment-approval boundary.

---

### Task 1: Publication Domain And Safety Contract

**Files:**
- Create: `market_briefing/publication_models.py`
- Create: `market_briefing/publication_safety.py`
- Create: `schemas/publication-package.schema.json`
- Create: `tests/test_publication_models.py`
- Create: `tests/test_publication_safety.py`

**Interfaces:**
- Produces: `PublicationPackage`, `PublicationIdentity`, `PublicationEditorial`, `PublicationSection`, `PublicationSource`, `PublicationSafety`, `PublicationAsset`, `PublicationManifest`.
- Produces: `validate_publication_text(text: str) -> None` and `safe_source_ref(source: str, title: str) -> PublicationSource`.
- Raises: `PublicationContractError(code: str)` without embedding rejected content.

- [x] **Step 1: Write failing frozen-model and canonical-hash tests**

```python
def test_package_hash_is_stable_when_mapping_order_changes() -> None:
    left = publication_payload(source_hashes={"final": "a", "quality": "b"})
    right = publication_payload(source_hashes={"quality": "b", "final": "a"})

    assert canonical_content_hash(left) == canonical_content_hash(right)


def test_publication_package_is_frozen() -> None:
    package = PublicationPackage.model_validate(publication_payload())
    with self.assertRaises(ValidationError):
        package.editorial.title = "changed"
```

The test class derives from `unittest.TestCase`.

- [x] **Step 2: Run the model tests and confirm RED**

Run:

```powershell
python -m unittest tests.test_publication_models -v
```

Expected: import failure for `market_briefing.publication_models`.

- [x] **Step 3: Implement frozen Pydantic models and canonical hashing**

```python
class PublicationIdentity(BaseModel):
    model_config = ConfigDict(frozen=True)
    schema_version: Literal["publication_package.v1"]
    date_kst: date
    briefing_type: str
    namespace: str
    package_version: str
    created_at: datetime
    source_artifact_hashes: dict[str, str]
    content_hash: str


def canonical_content_hash(payload: Mapping[str, object]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()
```

The content-hash input excludes `created_at`, `channel_assets`, and the `content_hash` field itself.

- [x] **Step 4: Write failing safety tests**

```python
def test_safety_rejects_investment_instruction_without_echoing_it() -> None:
    with self.assertRaisesRegex(PublicationContractError, "prohibited_language"):
        validate_publication_text("매수" + " 추천")


def test_local_source_path_is_replaced_by_safe_label() -> None:
    source = safe_source_ref(
        "C:/Users/person/project/private/input.json",
        "주간 전략 입력 근거",
    )
    self.assertIsNone(source.url)
    self.assertEqual(source.label, "내부 검증 근거")
```

- [x] **Step 5: Implement safety checks and safe source normalization**

Block direct investment instructions, raw `확인 필요`/`데이터 없음` labels, `Authorization`, API-key/token assignments, Windows/Unix local paths, and credential filenames. Error objects contain only fixed codes.

- [x] **Step 6: Verify Task 1 PASS**

Add a schema parity test using the existing `SchemaRegistry` and
`JsonSchemaValidator`. It validates the schema file itself and a serialized
`PublicationPackage` instance:

```python
registry = SchemaRegistry(Path("schemas"))
validator = JsonSchemaValidator(registry)
self.assertEqual(
    validator.validate_schema_file("publication-package.schema.json"),
    [],
)
self.assertEqual(
    validator.validate(package.model_dump(mode="json"), schema),
    [],
)
```

Run:

```powershell
python -m unittest tests.test_publication_models tests.test_publication_safety -v
```

Expected: all tests PASS. Record the Task 1 PASS in the active Goal before Task 2.

---

### Task 2: Durable Artifact Loader And Publication Package Builder

**Files:**
- Create: `market_briefing/publication_builder.py`
- Create: `tests/test_publication_builder.py`

**Interfaces:**
- Consumes: Task 1 models and safety functions.
- Produces: `PublicationSourceBundle.from_directory(path: Path, namespace: str) -> PublicationSourceBundle`.
- Produces: `build_publication_package(bundle: PublicationSourceBundle, *, created_at: datetime) -> PublicationPackage`.
- Raises: fixed codes such as `identity_mismatch`, `facts_not_locked`, `unresolved_block`, `review_not_passed`, `durable_not_completed`, and `missing_publication_artifact`.

- [x] **Step 1: Write a minimal approved-run fixture helper and failing happy-path test**

The helper writes these exact files under a temporary namespace directory:

```text
scheduled_job_run_manifest.json
durable_output_manifest.json
structured_briefing.json
final_briefing.json
quality_review.json
analyst_review.json
```

Test:

```python
def test_builder_normalizes_approved_weekly_run() -> None:
    bundle = PublicationSourceBundle.from_directory(run_dir, namespace=NAMESPACE)
    package = build_publication_package(bundle, created_at=NOW)

    self.assertEqual(package.identity.briefing_type, "weekly_strategy_report")
    self.assertEqual(package.editorial.title, "주간 전략 리포트")
    self.assertTrue(package.safety.publish_eligible)
    self.assertEqual(package.safety.unresolved_blocks, ())
    self.assertEqual(len(package.editorial.sections), 1)
```

- [x] **Step 2: Run the builder test and confirm RED**

```powershell
python -m unittest tests.test_publication_builder -v
```

Expected: import failure for `publication_builder`.

- [x] **Step 3: Implement strict typed input models and identity matching**

Validate all of the following before normalizing editorial content:

```python
scheduled.date_kst == durable.date_kst
scheduled.briefing_type == final.briefing_type == structured.briefing_type
scheduled.durable_output_namespace == namespace
durable.namespace == namespace
scheduled.status == "completed"
durable.status == "completed"
final.facts_locked is True
quality.block_issues == ()
quality.delivery_decision == "send"
quality.professional_quality.passed is True
analyst.passed is True
analyst.facts_locked is True
```

- [x] **Step 4: Implement normalized editorial mapping**

Map:

```text
title <- final.title
summary <- structured.one_line
market_character <- structured.analyst_take.market_character
core_judgment <- structured.analyst_take.core_judgment
liquidity_quality <- optional structured.analyst_take.liquidity_quality
base_case/risk_case <- optional analyst_take values
checkpoints <- next_checkpoints / next_week_checkpoints / next_month_checkpoints
sections <- structured.sections ordered by importance descending
sources <- safe normalized structured.source_refs
disclosure <- fixed project non-recommendation disclosure
```

- [x] **Step 5: Add failing negative boundary tests and implement fixed errors**

Required tests:

```text
date mismatch -> identity_mismatch
namespace mismatch -> identity_mismatch
facts_locked false -> facts_not_locked
one block issue -> unresolved_block
professional review failed -> review_not_passed
durable status failed -> durable_not_completed
missing final_briefing.json -> missing_publication_artifact
```

- [x] **Step 6: Verify Task 2 PASS**

```powershell
python -m unittest tests.test_publication_models tests.test_publication_safety tests.test_publication_builder -v
```

Expected: all tests PASS. Do not proceed while any negative-boundary test fails.

---

### Task 3: Standalone HTML Renderer

**Files:**
- Create: `market_briefing/renderer/html.py`
- Create: `market_briefing/publication_templates/report.html`
- Create: `market_briefing/publication_static/report.css`
- Create: `tests/test_publication_html_renderer.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: `PublicationPackage`.
- Produces: `render_publication_html(package: PublicationPackage) -> bytes`.
- HTML output is UTF-8, standalone, script-free, and contains embedded CSS.

- [x] **Step 1: Write failing semantic HTML tests**

```python
def test_weekly_html_is_standalone_semantic_and_safe() -> None:
    html = render_publication_html(approved_package()).decode("utf-8")

    self.assertIn("<!doctype html>", html.lower())
    self.assertIn("<main", html)
    self.assertIn("<article", html)
    self.assertIn("<section", html)
    self.assertIn("<style>", html)
    self.assertNotIn("<script", html)
    self.assertNotIn("C:/Users/", html)
    self.assertNotIn("확인 필요", html)
```

- [x] **Step 2: Run the renderer test and confirm RED**

```powershell
python -m unittest tests.test_publication_html_renderer -v
```

- [x] **Step 3: Implement Jinja environment with autoescape and embedded CSS**

```python
_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=select_autoescape(("html",)),
    undefined=StrictUndefined,
)


def render_publication_html(package: PublicationPackage) -> bytes:
    css = (_STATIC_DIR / "report.css").read_text(encoding="utf-8")
    rendered = _ENV.get_template("report.html").render(
        publication=package,
        report_css=css,
        strategy_layout=package.identity.briefing_type
        in {"weekly_strategy_report", "monthly_strategy_report"},
    )
    return rendered.encode("utf-8")
```

- [x] **Step 4: Implement daily and strategy layout branches**

Both branches render the same package fields. Strategy layout adds cover, table of contents, and page-break hints; daily layout stays compact. Both include sources, fixed disclosure, namespace, content hash, and generation timestamp.

- [x] **Step 5: Add escaping, mobile, and print contract tests**

Assert that injected `<img onerror=...>` content is escaped, `@media print` exists, viewport metadata exists, headings are ordered, and every source has visible verification text.

- [x] **Step 6: Register publication package data and verify Task 3 PASS**

Add to `pyproject.toml`:

```toml
"publication_templates/*.html",
"publication_static/*.css",
```

Run:

```powershell
python -m unittest tests.test_publication_html_renderer -v
```

Expected: all tests PASS and no network/resource URL appears in HTML.

---

### Task 4: PDF Renderer With Isolated Chromium Dependency

**Files:**
- Create: `market_briefing/renderer/pdf.py`
- Create: `tests/test_publication_pdf_renderer.py`
- Create: `Dockerfile.publisher`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: exact bytes from `render_publication_html`.
- Produces: `render_publication_pdf(html: bytes, engine: HtmlToPdfEngine) -> bytes`.
- Produces: `PlaywrightPdfEngine.render(html: str) -> bytes`, with lazy `playwright` import.

- [x] **Step 1: Write a failing fake-engine content-preservation test**

```python
class CapturingPdfEngine:
    def __init__(self) -> None:
        self.html = ""

    def render(self, html: str) -> bytes:
        self.html = html
        return b"%PDF-1.7\nfixture"


def test_pdf_renderer_passes_exact_html_to_engine() -> None:
    engine = CapturingPdfEngine()
    html = b"<!doctype html><main>facts locked</main>"

    pdf = render_publication_pdf(html, engine)

    self.assertEqual(engine.html, html.decode("utf-8"))
    self.assertTrue(pdf.startswith(b"%PDF-"))
```

- [x] **Step 2: Run the PDF test and confirm RED**

```powershell
python -m unittest tests.test_publication_pdf_renderer -v
```

- [x] **Step 3: Implement engine protocol and PDF signature validation**

```python
class HtmlToPdfEngine(Protocol):
    def render(self, html: str) -> bytes: ...


def render_publication_pdf(html: bytes, engine: HtmlToPdfEngine) -> bytes:
    pdf = engine.render(html.decode("utf-8"))
    if not pdf.startswith(b"%PDF-"):
        raise PublicationPdfError("invalid_pdf_output")
    return pdf
```

- [x] **Step 4: Implement lazy Playwright engine**

Use `sync_playwright`, `page.set_content(html, wait_until="load")`, and:

```python
page.pdf(
    format="A4",
    print_background=True,
    prefer_css_page_size=True,
    margin={"top": "12mm", "right": "12mm", "bottom": "14mm", "left": "12mm"},
)
```

Do not import Playwright at module import time. Normalize missing runtime to `PublicationPdfError("pdf_engine_unavailable")`.

- [x] **Step 5: Isolate dependency and container**

Add:

```toml
[project.optional-dependencies]
publication-pdf = ["playwright>=1.50,<2"]
```

`Dockerfile.publisher` installs `.[publication-pdf]`, then runs:

```dockerfile
RUN python -m playwright install --with-deps chromium
```

Keep the existing `Dockerfile` unchanged so the nine briefing Jobs do not inherit Chromium.

- [x] **Step 6: Verify Task 4 PASS**

```powershell
python -m unittest tests.test_publication_pdf_renderer -v
```

When Chromium is available, also run one real weekly fixture smoke and assert PDF signature, page count greater than zero, and no renderer exception. If unavailable, Task 4 unit PASS is valid but Phase A final gate remains open until the publisher container smoke passes.

---

### Task 5: Immutable Storage, Worker, And CLI

**Files:**
- Create: `market_briefing/publication_storage.py`
- Create: `market_briefing/publication_worker.py`
- Create: `market_briefing/cli_parser_publication.py`
- Create: `market_briefing/cli_handlers_publication.py`
- Create: `tests/test_publication_storage.py`
- Create: `tests/test_publication_worker.py`
- Create: `tests/test_publication_cli.py`
- Modify: `market_briefing/cli_parser.py`

**Interfaces:**
- Produces: `publication_prefix(package) -> str`.
- Produces: `PublicationArtifactReader.read_text(key: str) -> str` and `read_bytes(key: str) -> bytes` for safe local/GCS source reads.
- Produces: `PublicationArtifactWriter.write_create_only(key: str, payload: bytes, content_type: str) -> None`.
- Produces: `build_publication(request: PublicationBuildRequest, services: PublicationBuildServices) -> PublicationManifest`.
- Produces CLI: `publication-build --input-dir PATH --namespace NAME --output-dir PATH [--pdf]`.
- Produces CLI: `publication-build-gcs --bucket NAME --source-prefix PREFIX --namespace NAME --publication-prefix publications [--pdf]`.

- [x] **Step 1: Write failing immutable-path and traversal tests**

```python
def test_publication_prefix_is_content_addressed() -> None:
    self.assertEqual(
        publication_prefix(package),
        "publications/2026-06-08/weekly_strategy_report/run-abc/"
        + package.identity.content_hash,
    )


def test_writer_rejects_parent_segment() -> None:
    with self.assertRaisesRegex(ValueError, "invalid publication object key"):
        writer.write_create_only("publications/../secret", b"x", "text/plain")
```

- [x] **Step 2: Implement local and GCS create-only writers**

Local writer uses exclusive `xb` mode. GCS writer uses:

```python
blob.upload_from_string(
    payload,
    content_type=content_type,
    if_generation_match=0,
)
```

Normalize generation conflict to `PublicationStorageError("artifact_already_exists")` and provider errors to `PublicationStorageError("publication_write_failed")` without raw response text.

Implement matching local/GCS readers with the same object-key validator. The
GCS reader has read methods only; the GCS writer has create-only upload only.

- [x] **Step 3: Write failing manifest-last worker test**

Use a recording writer and assert the final call is exactly:

```text
.../{content_hash}/publication_manifest.json
```

When PDF rendering raises, assert `report.html` may exist but no completed manifest is written.

- [x] **Step 4: Implement worker orchestration**

Define the orchestration boundary explicitly:

```python
@dataclass(frozen=True, slots=True)
class PublicationBuildRequest:
    source_prefix: str
    namespace: str
    publication_prefix: str
    include_pdf: bool


@dataclass(frozen=True, slots=True)
class PublicationBuildServices:
    reader: PublicationArtifactReader
    writer: PublicationArtifactWriter
    pdf_engine: HtmlToPdfEngine | None
```

Order:

```text
load source bundle
build and validate package
render HTML
optionally render PDF
write publication_package.json
write report.html
write report.pdf when requested
build asset checksums
write publication_manifest.json last
```

Manifest status is `QA_PASS` only when all requested assets succeed.

- [x] **Step 5: Add CLI parsers and handlers**

Register `register_publication_commands(subparsers)` in `cli_parser.py`. Handlers construct only server-defined readers/writers; no arbitrary object key is accepted. Print only status, safe prefix, asset IDs, and checksums.

- [x] **Step 6: Verify Task 5 PASS**

```powershell
python -m unittest tests.test_publication_storage tests.test_publication_worker tests.test_publication_cli -v
python -m market_briefing publication-build --help
python -m market_briefing publication-build-gcs --help
```

Expected: tests PASS and help shows no publish/post/upload-to-channel command.

---

### Task 6: Dashboard Publication Read Model And Repository

**Files:**
- Create: `market_briefing/dashboard_publications.py`
- Create: `tests/test_dashboard_publications.py`
- Modify: `market_briefing/dashboard_gcs_store.py`
- Modify: `tests/test_dashboard_gcs_store.py`

**Interfaces:**
- Produces: `DashboardPublicationIdentity`, `DashboardPublication`, `DashboardPublicationAsset`, `DashboardPublicationSnapshot`.
- Produces: `DashboardPublicationRepository.load_date(date_kst: date) -> DashboardPublicationSnapshot`.
- Produces: `DashboardPublicationRepository.load_detail(identity: DashboardPublicationIdentity) -> DashboardPublication`.
- Produces: `DashboardPublicationRepository.read_asset(identity, asset_id: Literal["html", "pdf"]) -> bytes`.

- [x] **Step 1: Write failing grouping and manifest-boundary tests**

Fixture keys use this exact shape:

```text
publications/2026-06-08/weekly_strategy_report/run-abc/hash123/publication_manifest.json
publications/2026-06-08/weekly_strategy_report/run-abc/hash123/publication_package.json
publications/2026-06-08/weekly_strategy_report/run-abc/hash123/report.html
publications/2026-06-08/weekly_strategy_report/run-abc/hash123/report.pdf
```

Assert incomplete prefixes without `publication_manifest.json` do not appear. Assert malformed date/type/namespace/hash segments become safe load issues.

- [x] **Step 2: Add safe byte reads to the existing read-only GCS store**

Extend `_Blob` with `download_as_bytes()` and add:

```python
def read_bytes(self, key: str) -> bytes:
    _validate_object_key(key)
    try:
        return self._client.bucket(self._bucket_name).blob(key).download_as_bytes()
    except GoogleAPIError as exc:
        raise OSError("dashboard artifact read failed") from exc
```

Do not add upload, delete, rewrite, compose, or metadata mutation methods.

- [x] **Step 3: Implement typed manifest and package parsing**

Reject assets unless manifest asset checksum, MIME type, and object key match the same immutable prefix. List only `QA_PASS` and `APPROVED`; keep `NEEDS_REVIEW` visible only with an explicit status label and disable download.

- [x] **Step 4: Implement allowlisted asset resolution**

`html` maps only to manifest asset `report_html`, and `pdf` maps only to `report_pdf`. Browser input never becomes an object key. Recompute SHA-256 after read and fail with `asset_checksum_mismatch` if it differs.

- [x] **Step 5: Verify Task 6 PASS**

```powershell
python -m unittest tests.test_dashboard_gcs_store tests.test_dashboard_publications -v
```

Expected: all tests PASS; repository API contains no write method.

---

### Task 7: Dashboard Library, Detail, Preview, And Download

**Files:**
- Create: `market_briefing/dashboard_publication_routes.py`
- Create: `market_briefing/dashboard_templates/library.html`
- Create: `market_briefing/dashboard_templates/publication_detail.html`
- Create: `tests/test_dashboard_publication_routes.py`
- Create: `tests/dashboard_publications_preview_app.py`
- Modify: `market_briefing/dashboard_app.py`
- Modify: `market_briefing/dashboard_app_factory.py`
- Modify: `market_briefing/dashboard_templates/base.html`
- Modify: `market_briefing/dashboard_static/dashboard.css`
- Modify: relevant existing Dashboard app/factory tests.

**Interfaces:**
- Adds: `GET /library`.
- Adds: `GET /publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}`.
- Adds: `GET /publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/report`.
- Adds: `GET /publications/{date_kst}/{briefing_type}/{namespace}/{content_hash}/download/{asset_id}` where `asset_id` is only `html` or `pdf`.

- [x] **Step 1: Write failing route tests**

Required assertions:

```python
response = client.get("/library?date_kst=2026-06-08")
self.assertEqual(response.status_code, 200)
self.assertIn("브리핑 라이브러리", response.text)
self.assertIn("주간 전략 리포트", response.text)
self.assertNotIn("raw-secret", response.text)

download = client.get(PUBLICATION_PATH + "/download/pdf")
self.assertEqual(download.headers["content-type"], "application/pdf")
self.assertIn("attachment;", download.headers["content-disposition"])
self.assertTrue(download.content.startswith(b"%PDF-"))
```

Also test invalid briefing type, path traversal-shaped namespace/hash, unknown asset ID, checksum mismatch, missing PDF, and `NEEDS_REVIEW` download rejection.

- [x] **Step 2: Register optional publication services without breaking existing app callers**

Add an optional `publication_reader` parameter to `create_dashboard_app`. Build it in `dashboard_app_factory` from the existing read-only GCS store and `DASHBOARD_PUBLICATION_GCS_PREFIX`, default `publications`.

- [x] **Step 3: Implement routes with fixed security behavior**

- `/report` returns verified standalone HTML with `Content-Security-Policy`, `no-store`, `X-Robots-Tag: noindex, nofollow`, and `Content-Disposition: inline`.
- `/download/html` and `/download/pdf` return fixed MIME types and sanitized filenames derived from date and briefing label.
- No route accepts a GCS key, URL, MIME type, filename, or disposition from the user.
- `PUBLISHED` and public access behavior are absent.

- [x] **Step 4: Implement templates and navigation**

Add `브리핑 라이브러리` to desktop and mobile navigation. Library shows date, type, quality, status, and available formats. Detail shows source identity, facts lock, checksums, preview, and HTML/PDF actions. Disabled future-channel rows explicitly say `Phase B 이후` and do not submit forms.

- [x] **Step 5: Implement responsive CSS matching the approved concept**

At 1280px use sidebar plus dense library/detail layout. At 768px stack metadata and actions. At 375px use one-column cards and full-width download buttons. Preserve the current teal neutral palette, dark mode, 44px touch targets, keyboard focus, and reduced motion.

- [x] **Step 6: Verify Task 7 PASS**

```powershell
python -m unittest tests.test_dashboard_publication_routes tests.test_dashboard_app tests.test_dashboard_app_actions tests.test_dashboard_app_operations_factory -v
```

Expected: all tests PASS and all pre-existing Dashboard routes remain available.

---

### Task 8: Phase A End-To-End, Security, Visual QA, And Documentation

**Files:**
- Create: `tests/test_publication_phase_a_end_to_end.py`
- Create: `docs/PHASE20_DASHBOARD_PUBLICATION_FOUNDATION.md`
- Modify: `README.md`
- Modify: `docs/ROADMAP.md`
- Modify: `docs/PLANS.md`
- Modify: `docs/BRIEFING_OUTPUT_CONTRACT.md`

**Interfaces:**
- Consumes all Task 1-7 contracts.
- Produces one local immutable weekly publication fixture with package, manifest, HTML, and PDF.
- Produces a Phase A verification record without deploying or publishing externally.

- [x] **Step 1: Write the failing end-to-end test**

Use the existing weekly strategy approved artifact fixture directory. The test builds a package, renders HTML/PDF with a deterministic test engine, writes immutable files, loads them through `DashboardPublicationRepository`, and exercises library/detail/report/download routes.

Assert:

```text
same content hash in package and manifest
HTML source sentences present
PDF signature present
library/detail HTTP 200
HTML/PDF download HTTP 200
no Secret/local path/raw gap label
no public/publish/post route
original source fixture bytes unchanged
```

- [x] **Step 2: Run end-to-end RED, implement missing glue, and rerun GREEN**

```powershell
python -m unittest tests.test_publication_phase_a_end_to_end -v
```

- [x] **Step 3: Run focused Phase A suite**

```powershell
python -m unittest `
  tests.test_publication_models `
  tests.test_publication_safety `
  tests.test_publication_builder `
  tests.test_publication_html_renderer `
  tests.test_publication_pdf_renderer `
  tests.test_publication_storage `
  tests.test_publication_worker `
  tests.test_publication_cli `
  tests.test_dashboard_gcs_store `
  tests.test_dashboard_publications `
  tests.test_dashboard_publication_routes `
  tests.test_publication_phase_a_end_to_end
```

Expected: zero failures and zero errors.

- [x] **Step 4: Run full regression suite**

```powershell
python -m unittest discover -s tests
```

Expected: zero failures and zero errors. If any failure occurs, stop progression, use systematic debugging, fix the cause, and rerun both the focused and full suites.

- [x] **Step 5: Run browser and real PDF smoke**

Start `tests/dashboard_publications_preview_app.py` locally. Verify 375px, 768px, and 1280px in light/dark mode:

```text
no horizontal page overflow
library and detail navigation visible
HTML/PDF buttons at least 44px
keyboard focus visible
report source/disclosure readable
future channel actions disabled
console errors 0
```

Build `Dockerfile.publisher` and run one real weekly Playwright PDF smoke. This is mandatory for Phase A PASS; a unit fake engine alone is insufficient.

- [x] **Step 6: Run security boundary scan**

```powershell
rg -n -i "publish|instagram.*post|youtube.*upload|telegram.*send|secrets versions access|add-iam-policy-binding" market_briefing tests
```

Review each match. Only documentation labels, explicit negative tests, and existing out-of-scope modules may match. New Phase A routes and worker must contain no external publish or Telegram call.

- [x] **Step 7: Synchronize documentation**

Record exact test counts, browser widths, publisher image smoke result, immutable fixture path, known non-blocking limitations, and the no-deployment/no-publication boundary in `docs/PHASE20_DASHBOARD_PUBLICATION_FOUNDATION.md`. Update the four authority docs listed above without marking Phase B or C complete.

- [x] **Step 8: Phase A PASS gate**

Phase A is PASS only when:

```text
focused suite PASS
full regression PASS
real Chromium PDF smoke PASS
375/768/1280 browser QA PASS
security boundary scan reviewed
documentation synchronized
GCP mutation 0
external publication 0
Telegram API call 0
```

Record the Phase A PASS in the active Goal. Only then create the separate Phase B Instagram implementation plan. If any item is blocked, keep Phase A active, diagnose, amend this plan where necessary, and repeat the failed gate.

---

## Goal Execution Loop

For every task in this plan:

```text
1. Mark exactly one task in progress.
2. Write the failing test.
3. Run it and confirm the expected failure.
4. Implement the smallest code that satisfies the contract.
5. Run the task tests.
6. If FAIL/BLOCK: diagnose, modify, and rerun the same gate.
7. If PASS: run affected regression tests and record evidence.
8. Mark the task complete and advance to the next task.
```

Do not mark the Goal complete at Phase A. The Goal remains active through the separately planned Phase B and Phase C PASS gates.
