# Task 10 Fix Report — IAM Allowlist and Package-Data Evidence

The review reproduction showed the original validator could accept some
over-privileged grant combinations because it used substring-based rejection.

Remediation:

- Added explicit `web_runtime_service_account` and
  `core_runtime_service_account` plan fields; the approved runtime identities
  are distinct.
- Replaced substring rejection with an exact set comparison. The only valid
  grants are Web/Dashboard Core invocation, Core Firestore/artifact/audit
  access, and Core access to each named current/previous invite/session HMAC
  secret. Duplicates and every other principal/resource/role combination are
  rejected.
- Added reproduced negative coverage for Core invocation, Core owner role, Web
  secret access, Dashboard data access, public Core access, and shared Web/Core
  identity.
- Strengthened package-data coverage: every on-disk subscriber template/static
  file is checked against the `pyproject.toml` package-data patterns without
  building or writing an artifact.

Verification:

```text
python -m unittest tests.test_subscriber_deployment_plan -v
PASS — 7 tests

python tests/subscriber_web_container_smoke.py
PASS — all five counters are zero

python -m unittest tests.test_publication_builder tests.test_dashboard_publications tests.test_dashboard_publication_routes -v
PASS — 28 tests

python -c "import importlib.util; print('python_build_available=' + str(importlib.util.find_spec('build') is not None))"
python_build_available=True
```

`build` is available, but no wheel/sdist was built: the required offline source
package-data inspection is the review evidence and this task does not create
artifacts. Existing publication-route tests emitted the already-known Python
3.14 Starlette/FastAPI deprecation warnings.

NO_GIT: no Git, network, gcloud, deploy, IAM/DNS/secret mutation, or external
send was performed.
