# Task 4 Fix 2 Report — Direct Source Immutability Evidence

Date: 2026-08-01 KST

The normal successful approval test now snapshots the exact
`FakeVerifiedSource.verified.package` and `.manifest` values before calling
`SubscriberReleaseCoordinator.approve()`, then compares both snapshots after
approval. This proves the production approval path does not mutate the source
package or manifest. The separate Dashboard adapter test continues to cover
immutable raw-byte verification.

## Verification

```text
python -m unittest tests.test_subscriber_publication -v
Ran 15 tests in 0.062s — OK

python -m unittest tests.test_dashboard_publications tests.test_dashboard_publication_routes tests.test_publication_builder -v
Ran 28 tests in 1.231s — OK
```

The existing FastAPI route test emitted two upstream Python 3.14 deprecation
warnings for `asyncio.iscoroutinefunction`; all tests passed.

No external calls, deployment, automatic publication, credential access,
commit, or other Git action occurred.

`NO_GIT`
