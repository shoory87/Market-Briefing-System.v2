# Task 4 scoped re-review package

Base: `NO_GIT`; inspect current files directly.

Prior review: `.superpowers/sdd/subscriber-web-publishing/task-4-review.md`.
Fix report: `.superpowers/sdd/subscriber-web-publishing/task-4-fix-report.md`.

## Required re-checks

1. `VerifiedPackage` carries the SHA-256 of exact immutable manifest bytes and package bytes; Dashboard adapter calculates those from the bytes it validates; approval persists them without model reserialization or artifact copying.
2. The storage protocol exposes an atomic publish/current-pointer operation and atomic withdrawal. Coordinator publication no longer sequences independent list/create/replace calls. In-memory operation preserves prior current release on failure, supersedes exactly one predecessor, rejects conflicts, and concurrent corrections leave one `PUBLISHED` release.
3. Required tests cover package checksum/prefix/read failures, exact manifest checksum, source immutability, Dashboard adapter path, invalid repeat withdrawal, pointer conflict, failure injection, and concurrency.
4. Metadata-only storage has no artifact byte container, and existing publication tests remain green.

Do not edit files. Run focused/existing tests if useful. Write verdict to `.superpowers/sdd/subscriber-web-publishing/task-4-re-review.md` with Important/Minor/None findings and release-blocking status. Note any regression or remaining atomicity/provenance gap.
