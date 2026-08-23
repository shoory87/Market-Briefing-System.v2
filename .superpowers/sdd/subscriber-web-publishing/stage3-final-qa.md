# Goal Stage 3 — immutable HTML/PDF artifact QA

Date: 2026-08-02 KST  
Scope: local approved fixture only; no cloud/public rollout

## Verdict

**PASS for the local artifact gate.** A new immutable publication package was
generated after the tagged-PDF renderer fix. Its manifest binds the exact HTML
and PDF bytes, the PDF checksum matches independently, and Poppler confirms a
tagged three-page A4 PDF. The previous non-tagged package was not overwritten.

## Evidence

| Check | Evidence |
| --- | --- |
| Package schema/status | `publication_manifest.json`: `publication_manifest.v1`, `QA_PASS` |
| Immutable package checksum | `6f7b51bdfbce6f84e7c4ba468feee78abaa9cbccdd980dcd069cf765e4396b73` |
| PDF manifest checksum | `4843f614f6f2b0f2897f7f4d5de4a2e00e85c970d07dcfce530cc4df464c71a5` |
| Independent PDF checksum | matches manifest (`true`) |
| PDF structure | `Tagged: yes`, `Pages: 3`, `Page size: A4` via Poppler `pdfinfo` |
| Render smoke | `pdftoppm` rendered all 3 pages to `output/subscriber-web/stage3-tagged-pdf-render/` |
| Regression suite | 29 publication/PDF/worker tests passed; compileall passed |
| Original package preservation | `original_immutable_package_overwritten: false` |

Machine-readable evidence: `output/subscriber-web/stage3-tagged-package-qa.json`.

## Deferred boundary

The broader semantic accessibility audit (structure/order/semantic inspection
beyond the Poppler tagged flag) remains a later QA sub-gate. Cloud storage,
public publication, and production rollout remain deferred by the external-side
effect boundary.
