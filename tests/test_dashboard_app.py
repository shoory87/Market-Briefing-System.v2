from __future__ import annotations

from datetime import date, datetime, UTC
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from market_briefing.dashboard_app import (
    create_dashboard_app,
    create_default_dashboard_app,
)
from market_briefing.dashboard_app_factory import build_default_dashboard_app
from market_briefing.dashboard_app_factory import DashboardAppConfigError
from market_briefing.dashboard_models import DashboardRun, DashboardStatus
from market_briefing.dashboard_repository import DashboardSnapshot


def _run() -> DashboardRun:
    return DashboardRun(
        namespace="market-briefing-closing-briefing-pk2mx",
        briefing_type="closing_briefing",
        date_kst=date(2026, 7, 21),
        as_of_kst="2026-07-21 16:10",
        status=DashboardStatus.NORMAL,
        pipeline_status="completed",
        quality_score=98,
        professional_score=98,
        analyst_score=98,
        delivery_decision="send",
        telegram_dispatch_status="ready",
        telegram_api_call_performed=False,
        live_send_confirmed=False,
        durable_status="completed",
        issue_codes=(),
        updated_at=datetime(2026, 7, 21, 14, 8, 44, tzinfo=UTC),
    )


class FakeDashboardReader:
    def __init__(self, snapshot: DashboardSnapshot) -> None:
        self._snapshot = snapshot
        self.requested_dates: list[date] = []

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        self.requested_dates.append(date_kst)
        return self._snapshot


class FailingDashboardReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        del date_kst
        raise OSError("credential-like provider detail must stay hidden")


class DashboardAppTests(unittest.TestCase):
    def test_release_queue_end_to_end_preserves_assets_and_external_boundaries(
        self,
    ) -> None:
        from tests.dashboard_publications_preview_app import exercise_release_queue

        with tempfile.TemporaryDirectory() as temp_dir:
            evidence_path = Path(temp_dir) / "verification.json"

            result = exercise_release_queue(evidence_path)
            evidence = json.loads(evidence_path.read_text(encoding="utf-8"))

        self.assertEqual(
            result.states,
            ("NEEDS_REVIEW", "APPROVED", "REVIEW_RESET"),
        )
        self.assertTrue(result.asset_checksums_unchanged)
        self.assertEqual(result.external_channel_call_count, 0)
        self.assertEqual(result.scheduler_mutation_count, 0)
        self.assertTrue(result.audit_sensitive_values_absent)
        self.assertEqual(
            set(evidence),
            {
                "schema_version",
                "result_status",
                "release_states",
                "http_status_counts",
                "package_asset_count",
                "asset_checksums_unchanged",
                "release_record_count",
                "audit_event_count",
                "audit_sensitive_field_count",
                "external_channel_call_count",
                "scheduler_mutation_count",
                "static_scan_exit_code",
                "static_scan_match_count",
                "static_scan_status",
            },
        )
        self.assertEqual(evidence["static_scan_exit_code"], 1)
        self.assertEqual(evidence["static_scan_match_count"], 0)
        self.assertEqual(evidence["static_scan_status"], "EXPECTED_NO_MATCH")
        self.assertNotRegex(
            json.dumps(evidence, sort_keys=True),
            r"(?i)token|note|raw|payload|assertion|actor|email|secret",
        )

    def test_default_factory_wires_publication_audit_only_from_audit_bucket(
        self,
    ) -> None:
        fake_audit_store = object()
        fake_verifier = object()
        captured: dict[str, object] = {}

        def app_factory(
            repository,
            action_services,
            content_reader,
            operation_services,
            publication_reader,
            publication_audit_services,
        ) -> FastAPI:
            del (
                repository,
                action_services,
                content_reader,
                operation_services,
                publication_reader,
            )
            captured["services"] = publication_audit_services
            return FastAPI()

        with (
            patch.dict(
                os.environ,
                {
                    "DASHBOARD_ACTIONS_ENABLED": "false",
                    "DASHBOARD_OPERATIONS_ENABLED": "false",
                    "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
                    "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                },
                clear=True,
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=object(),
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardAuditStore.from_default_credentials",
                return_value=fake_audit_store,
            ) as audit_store_factory,
            patch(
                "market_briefing.dashboard_app_factory."
                "GoogleIapIdentityVerifier",
                return_value=fake_verifier,
            ) as verifier_factory,
        ):
            build_default_dashboard_app(app_factory)

        services = captured["services"]
        self.assertIs(services.audit_store, fake_audit_store)
        self.assertIs(services.identity_verifier, fake_verifier)
        audit_store_factory.assert_called_once_with(
            "dashboard-audit-bucket",
            project_id="marketsignalnote-v2",
        )
        verifier_factory.assert_called_once_with()

    def test_default_factory_omits_publication_audit_without_audit_bucket(
        self,
    ) -> None:
        captured: dict[str, object] = {}

        def app_factory(
            repository,
            action_services,
            content_reader,
            operation_services,
            publication_reader,
            publication_audit_services,
        ) -> FastAPI:
            del (
                repository,
                action_services,
                content_reader,
                operation_services,
                publication_reader,
            )
            captured["services"] = publication_audit_services
            return FastAPI()

        with (
            patch.dict(
                os.environ,
                {
                    "DASHBOARD_ACTIONS_ENABLED": "false",
                    "DASHBOARD_OPERATIONS_ENABLED": "false",
                    "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                },
                clear=True,
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=object(),
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardAuditStore.from_default_credentials",
            ) as audit_store_factory,
            patch(
                "market_briefing.dashboard_app_factory."
                "GoogleIapIdentityVerifier",
            ) as verifier_factory,
        ):
            build_default_dashboard_app(app_factory)

        self.assertIsNone(captured["services"])
        audit_store_factory.assert_not_called()
        verifier_factory.assert_not_called()

    def test_cloud_factory_requires_publication_audit_and_iap_audience(
        self,
    ) -> None:
        for env, expected_code in (
            (
                {"APP_ENV": "cloud"},
                "dashboard_audit_gcs_bucket_required",
            ),
            (
                {
                    "APP_ENV": "cloud",
                    "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
                },
                "dashboard_iap_audience_required",
            ),
        ):
            with self.subTest(expected_code=expected_code):
                with patch.dict(os.environ, env, clear=True):
                    with self.assertRaisesRegex(
                        DashboardAppConfigError,
                        expected_code,
                    ):
                        build_default_dashboard_app(lambda *args: FastAPI())

    def test_default_app_passes_explicit_gcp_project_to_gcs_store(self) -> None:
        fake_store = object()
        env = {
            "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
            "DASHBOARD_ACTIONS_ENABLED": "false",
            "GCP_PROJECT_ID": "marketsignalnote-v2",
        }

        with (
            patch.dict(os.environ, env, clear=False),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=fake_store,
            ) as store_factory,
        ):
            app = create_default_dashboard_app()

        self.assertIsNotNone(app)
        store_factory.assert_called_once_with(
            "briefing-artifacts",
            project_id="marketsignalnote-v2",
        )

    def test_enabled_actions_pass_project_to_audit_store(self) -> None:
        fake_store = object()
        env = {
            "DASHBOARD_ACTIONS_ENABLED": "true",
            "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
            "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
            "GCP_PROJECT_ID": "marketsignalnote-v2",
            "GCP_REGION": "asia-northeast3",
        }

        with (
            patch.dict(os.environ, env, clear=False),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=fake_store,
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardAuditStore.from_default_credentials",
                return_value=object(),
            ) as audit_store_factory,
            patch(
                "market_briefing.dashboard_app_factory."
                "CloudRunDryRunLauncher.from_default_credentials",
                return_value=object(),
            ),
        ):
            app = create_default_dashboard_app()

        self.assertIsNotNone(app)
        audit_store_factory.assert_called_once_with(
            "dashboard-audit-bucket",
            project_id="marketsignalnote-v2",
        )

    def test_overview_renders_safe_operational_summary(self) -> None:
        snapshot = DashboardSnapshot(
            date_kst=date(2026, 7, 21),
            runs=(_run(),),
            issues=(),
        )
        reader = FakeDashboardReader(snapshot)
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 200)
        self.assertIn("오늘의 운영", response.text)
        self.assertIn("장마감", response.text)
        self.assertIn("98", response.text)
        self.assertIn("정상", response.text)
        self.assertIn("발송 가능", response.text)
        self.assertEqual(reader.requested_dates, [date(2026, 7, 21)])
        self.assertNotIn("must-not-cross-boundary", response.text)

    def test_overview_renders_four_pipeline_states_and_safe_detail_action(
        self,
    ) -> None:
        snapshot = DashboardSnapshot(
            date_kst=date(2026, 7, 21),
            runs=(_run(),),
            issues=(),
        )
        client = TestClient(create_dashboard_app(FakeDashboardReader(snapshot)))

        response = client.get("/?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text.count('class="pipeline-stage"'), 4)
        self.assertIn('data-stage="pipeline"', response.text)
        self.assertIn('data-stage="quality"', response.text)
        self.assertIn('data-stage="telegram"', response.text)
        self.assertIn('data-stage="durable"', response.text)
        self.assertIn('class="status-icon" aria-hidden="true"', response.text)
        self.assertIn('class="row-action">상세 보기</span>', response.text)
        self.assertIn("<span>품질 98</span>", response.text)
        self.assertIn("<span>전문성 98</span>", response.text)
        self.assertIn("<span>검수 98</span>", response.text)
        self.assertNotIn("Q 98", response.text)

    def test_run_detail_renders_scores_and_dry_run_delivery_state(self) -> None:
        run = _run()
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=run.date_kst, runs=(run,), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get(
            "/runs/2026-07-21/closing_briefing/"
            "market-briefing-closing-briefing-pk2mx"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("실행 상세", response.text)
        self.assertIn("파이프라인", response.text)
        self.assertIn("완료", response.text)
        self.assertIn("발송 가능", response.text)
        self.assertIn("발송 준비 완료", response.text)
        self.assertIn("저장 완료", response.text)
        self.assertIn("Telegram API 호출 없음", response.text)
        self.assertIn(run.namespace, response.text)
        self.assertNotIn(">completed<", response.text)
        self.assertNotIn(">send<", response.text)
        self.assertNotIn(">ready<", response.text)

    def test_overview_renders_intentional_empty_state(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 200)
        self.assertIn("예약된 실행을 기다리고 있습니다", response.text)

    def test_invalid_date_is_rejected_without_loading_artifacts(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/?date_kst=not-a-date")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(reader.requested_dates, [])

    def test_health_endpoint_does_not_read_gcs(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(reader.requested_dates, [])

    def test_dynamic_responses_include_admin_security_headers(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/?date_kst=2026-07-21")

        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["referrer-policy"], "no-referrer")
        self.assertEqual(response.headers["x-robots-tag"], "noindex, nofollow")
        self.assertIn(
            "frame-ancestors 'none'",
            response.headers["content-security-policy"],
        )
        self.assertIn(
            "form-action 'self'",
            response.headers["content-security-policy"],
        )
        self.assertIn(
            "object-src 'none'",
            response.headers["content-security-policy"],
        )

    def test_static_assets_use_bounded_cache_and_security_headers(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/static/favicon.svg")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "public, max-age=3600")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")

    def test_html_uses_versioned_origin_relative_static_asset_urls(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/?date_kst=2026-07-21")

        self.assertRegex(
            response.text,
            r'href="/static/dashboard\.css\?v=[0-9a-f]{12}"',
        )
        self.assertRegex(
            response.text,
            r'href="/static/favicon\.svg\?v=[0-9a-f]{12}"',
        )
        self.assertNotIn('href="/static/dashboard.css"', response.text)
        self.assertNotIn("http://testserver/static/", response.text)

    def test_css_uses_documented_breakpoints_and_compact_status_tokens(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = TestClient(create_dashboard_app(reader))

        response = client.get("/static/dashboard.css")

        self.assertEqual(response.status_code, 200)
        self.assertIn("@media (max-width: 1023px)", response.text)
        self.assertIn("@media (max-width: 1279px)", response.text)
        self.assertIn(
            ".runtime-row { grid-template-columns: 1fr;",
            response.text,
        )
        self.assertIn("@media (max-width: 639px)", response.text)
        self.assertNotIn("@media (max-width: 900px)", response.text)
        self.assertNotIn("@media (max-width: 600px)", response.text)
        self.assertIn(
            ".detail-header > .status-badge { align-self: flex-start; }",
            response.text,
        )
        self.assertIn(
            ".history-namespace { grid-area: namespace; "
            "color: var(--text-tertiary); font-size: 12px; }",
            response.text,
        )
        self.assertIn(
            ".pipeline-stage dd { margin: var(--space-1) 0 0; "
            "font-size: 14px; font-weight: 700; line-height: 1.45; "
            "word-break: keep-all; overflow-wrap: break-word; }",
            response.text,
        )
        self.assertIn(
            ".quality-values span { white-space: nowrap; }",
            response.text,
        )

    def test_initial_storage_failure_renders_safe_service_state(self) -> None:
        client = TestClient(create_dashboard_app(FailingDashboardReader()))

        response = client.get("/?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 503)
        self.assertIn("운영 데이터를 불러오지 못했습니다", response.text)
        self.assertIn("잠시 후 다시 조회해 주세요", response.text)
        self.assertNotIn("credential-like", response.text)


if __name__ == "__main__":
    unittest.main()
