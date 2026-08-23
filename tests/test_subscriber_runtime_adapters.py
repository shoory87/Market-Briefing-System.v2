from datetime import date
from pathlib import Path
import unittest
from unittest.mock import patch

from market_briefing.dashboard_publications import DashboardPublicationRepository
from market_briefing.subscriber_runtime_adapters import GcsSubscriberPublicationReader
from market_briefing.subscriber_runtime_adapters import GoogleServiceIdentityVerifier


class _FilesystemPublicationStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def list_keys(self, prefix: str) -> tuple[str, ...]:
        return tuple(
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if path.is_file() and path.relative_to(self.root).as_posix().startswith(prefix)
        )

    def read_text(self, key: str) -> str:
        return (self.root / key).read_text(encoding="utf-8")

    def read_bytes(self, key: str) -> bytes:
        return (self.root / key).read_bytes()


class SubscriberRuntimePublicationTests(unittest.TestCase):
    def test_google_identity_verifier_classifies_scheduler_separately(self) -> None:
        class _Certificates:
            def json(self):
                return {"kid": "certificate"}

            def raise_for_status(self) -> None:
                return None

        claims = {
            "email": "scheduler@example.iam.gserviceaccount.com",
            "iss": "https://accounts.google.com",
            "aud": "https://core.example",
            "exp": 4102444800,
        }
        with patch("requests.get", return_value=_Certificates()), patch(
            "google.auth.jwt.decode", return_value=claims
        ):
            verifier = GoogleServiceIdentityVerifier(
                audience="https://core.example",
                dashboard_accounts=frozenset({"dashboard@example.iam.gserviceaccount.com"}),
                web_accounts=frozenset({"web@example.iam.gserviceaccount.com"}),
                scheduler_accounts=frozenset({"scheduler@example.iam.gserviceaccount.com"}),
            )

            actor = verifier.verify("opaque-test-token")

        self.assertIsNotNone(actor)
        self.assertEqual(actor.kind, "subscriber_scheduler")

    def test_google_id_token_provider_uses_compute_engine_contract(self) -> None:
        from market_briefing.subscriber_runtime_adapters import GoogleIdTokenProvider

        captured: dict[str, str] = {}

        class _Credentials:
            def __init__(self, request, *, target_audience, use_metadata_identity_endpoint) -> None:
                del request
                captured["audience"] = target_audience
                captured["metadata"] = str(use_metadata_identity_endpoint)
                self.token = None

            def refresh(self, request) -> None:
                del request
                self.token = "id-token"

        with patch("google.auth.compute_engine.IDTokenCredentials", _Credentials):
            token = GoogleIdTokenProvider().id_token(audience="https://core.example")

        self.assertEqual(token, "id-token")
        self.assertEqual(captured, {"audience": "https://core.example", "metadata": "True"})

    def test_gcs_reader_uses_public_issue_id_contract(self) -> None:
        root = Path("output/subscriber-web/stage3-tagged-package")
        store = _FilesystemPublicationStore(root)
        repository = DashboardPublicationRepository(store, "publications")
        reader = GcsSubscriberPublicationReader(store=store, repository=repository)

        releases = reader.recent(date(2026, 8, 3), 100)

        self.assertEqual(len(releases), 1)
        self.assertEqual(releases[0].issue_id, "weekly-2026-08-03")


if __name__ == "__main__":
    unittest.main()
