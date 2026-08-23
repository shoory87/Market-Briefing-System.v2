from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import os
import unittest
from unittest.mock import patch

from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseConfirmationError,
    ChannelReleaseIntent,
)
from market_briefing.dashboard_iap import DashboardIapError, IapIdentity
from market_briefing.dashboard_publications import (
    DashboardPublication,
    DashboardPublicationError,
    DashboardPublicationIdentity,
    DashboardPublicationSnapshot,
)
from tests.test_dashboard_channel_release_routes import (
    PUBLICATION_PATH,
    RouteHarness,
    _release_publication,
)


MONTHLY_PATH = (
    "/publications/2026-08-04/monthly_strategy_report/"
    "market-briefing-monthly-strategy-report-def34/" + "d" * 64
)
NOW = datetime(2026, 8, 23, 12, 0, tzinfo=timezone(timedelta(hours=9)))
ACTOR = IapIdentity(subject="iap-subject-123", email="operator@example.com")


class MultiPublicationReader:
    def __init__(self) -> None:
        weekly = _release_publication()
        monthly_identity = DashboardPublicationIdentity(
            date_kst=date(2026, 8, 4),
            briefing_type="monthly_strategy_report",
            namespace="market-briefing-monthly-strategy-report-def34",
            content_hash="d" * 64,
        )
        monthly = weekly.model_copy(update={"identity": monthly_identity})
        self.publications = {
            weekly.identity: weekly,
            monthly.identity: monthly,
        }
        self.loaded_identities: list[DashboardPublicationIdentity] = []

    def load_date(self, date_kst: date) -> DashboardPublicationSnapshot:
        publications = tuple(
            publication
            for publication in self.publications.values()
            if publication.identity.date_kst == date_kst
        )
        return DashboardPublicationSnapshot(date_kst, publications, ())

    def load_detail(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardPublication:
        self.loaded_identities.append(identity)
        try:
            return self.publications[identity]
        except KeyError as exc:
            raise DashboardPublicationError("publication_not_found") from exc

    def read_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: str,
    ) -> bytes:
        del identity
        return b"%PDF-1.7" if asset_id == "pdf" else b"<main>verified</main>"


class DashboardChannelReleaseRouteSecurityTests(unittest.TestCase):
    def test_service_rejects_consumed_intent_for_another_expected_identity(
        self,
    ) -> None:
        reader = MultiPublicationReader()
        harness = RouteHarness(reader)
        weekly, monthly = tuple(reader.publications.values())
        token = harness.service.issue(
            ChannelReleaseIntent(
                request_id="identity-mismatch",
                actor_id=ACTOR.subject,
                transition="REQUEST_REVIEW",
                identity=weekly.identity,
                expected_release_id=None,
                package_checksum=weekly.package_checksum,
                channels=("html_pdf",),
                expires_at=NOW + timedelta(seconds=120),
            ),
            now=NOW,
        )
        reader.loaded_identities.clear()

        with self.assertRaisesRegex(
            ChannelReleaseConfirmationError,
            "confirmation_identity_mismatch",
        ):
            harness.service.request_review(
                token,
                expected_identity=monthly.identity,
                actor=ACTOR,
                now=NOW,
            )

        self.assertEqual(harness.release_store.objects, {})
        self.assertEqual(harness.audit_store.events, [])
        self.assertEqual(reader.loaded_identities, [])

    def test_token_for_weekly_cannot_execute_through_monthly_url(self) -> None:
        reader = MultiPublicationReader()
        harness = RouteHarness(reader)
        weekly, monthly = tuple(reader.publications.values())
        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            token = harness.confirm("REQUEST_REVIEW", channels="html_pdf")
            reader.loaded_identities.clear()
            mismatch = harness.client.post(
                MONTHLY_PATH + "/release/request-review",
                data={"confirmation_token": token},
                headers=harness.headers,
                follow_redirects=False,
            )
            consumed = harness.client.post(
                PUBLICATION_PATH + "/release/request-review",
                data={"confirmation_token": token},
                headers=harness.headers,
                follow_redirects=False,
            )

        self.assertEqual((mismatch.status_code, consumed.status_code), (409, 409))
        self.assertNotIn("location", mismatch.headers)
        self.assertEqual(harness.release_store.objects, {})
        self.assertEqual(harness.audit_store.events, [])
        self.assertEqual(
            reader.loaded_identities,
            [monthly.identity, weekly.identity],
        )

    def test_malformed_paths_verify_iap_before_returning_generic_forbidden(
        self,
    ) -> None:
        harness = RouteHarness()
        harness.verifier.error = DashboardIapError("invalid_iap_assertion")
        malformed = (
            PUBLICATION_PATH.replace("2026-08-03", "not-a-date"),
            PUBLICATION_PATH.replace("weekly_strategy_report", "bad_type"),
            PUBLICATION_PATH[:-1],
        )

        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            responses = tuple(
                harness.client.post(
                    path + "/release/confirm",
                    headers=harness.headers,
                )
                for path in malformed
            )

        self.assertEqual(tuple(item.status_code for item in responses), (403, 403, 403))
        self.assertEqual(len(harness.verifier.calls), 3)
        self.assertTrue(all("invalid_iap_assertion" not in item.text for item in responses))

    def test_authenticated_malformed_paths_return_safe_conflict_without_writes(
        self,
    ) -> None:
        harness = RouteHarness()
        malformed = (
            PUBLICATION_PATH.replace("2026-08-03", "not-a-date"),
            PUBLICATION_PATH.replace("weekly_strategy_report", "bad_type"),
            PUBLICATION_PATH[:-1],
        )

        with patch.dict(os.environ, {"DASHBOARD_IAP_AUDIENCE": "server-audience"}):
            responses = tuple(
                harness.client.post(
                    path + "/release/confirm",
                    headers=harness.headers,
                )
                for path in malformed
            )

        self.assertEqual(tuple(item.status_code for item in responses), (409, 409, 409))
        self.assertEqual(harness.release_store.objects, {})
        self.assertEqual(harness.audit_store.events, [])


if __name__ == "__main__":
    unittest.main()
