from __future__ import annotations

import unittest
from datetime import date

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)
from tests.dashboard_app_test_support import (
    FailingDashboardReader,
    FakeDashboardReader,
    dashboard_run,
)
from tests.dashboard_telegram_recovery_http_types import recovery_test_client

_run = dashboard_run


class DashboardAppTests(unittest.TestCase):
    def test_overview_renders_safe_operational_summary(self) -> None:
        snapshot = DashboardSnapshot(
            date_kst=date(2026, 7, 21),
            runs=(_run(),),
            issues=(),
        )
        reader = FakeDashboardReader(snapshot)
        client = recovery_test_client(create_dashboard_app(reader))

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
        client = recovery_test_client(
            create_dashboard_app(FakeDashboardReader(snapshot))
        )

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
        client = recovery_test_client(create_dashboard_app(reader))

        response = client.get(
            "/runs/2026-07-21/closing_briefing/"
            + "market-briefing-closing-briefing-pk2mx"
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
        client = recovery_test_client(create_dashboard_app(reader))

        response = client.get("/?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 200)
        self.assertIn("예약된 실행을 기다리고 있습니다", response.text)

    def test_invalid_date_is_rejected_without_loading_artifacts(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = recovery_test_client(create_dashboard_app(reader))

        response = client.get("/?date_kst=not-a-date")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(reader.requested_dates, [])

    def test_health_endpoint_does_not_read_gcs(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = recovery_test_client(create_dashboard_app(reader))

        response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'{"status":"ok"}')
        self.assertEqual(reader.requested_dates, [])

    def test_recovery_surface_is_safely_unavailable_without_dependencies(
        self,
    ) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = recovery_test_client(
            create_dashboard_app(
                reader,
                telegram_recovery=DashboardTelegramRecoveryRouteContext.disabled(),
            )
        )

        response = client.get(
            "/operations/telegram-recovery",
            headers={"Accept": "application/json"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b'{"error":"recovery_unavailable"}')
        self.assertEqual(reader.requested_dates, [])

    def test_dynamic_responses_include_admin_security_headers(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = recovery_test_client(create_dashboard_app(reader))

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
        client = recovery_test_client(create_dashboard_app(reader))

        response = client.get("/static/favicon.svg")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "public, max-age=3600")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")

    def test_html_uses_versioned_origin_relative_static_asset_urls(self) -> None:
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        client = recovery_test_client(create_dashboard_app(reader))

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
        client = recovery_test_client(create_dashboard_app(reader))

        response = client.get("/static/dashboard.css")

        self.assertEqual(response.status_code, 200)
        self.assertIn("@media (max-width: 1023px)", response.text)
        self.assertIn("@media (max-width: 1279px)", response.text)
        self.assertIn(".runtime-row { grid-template-columns: 1fr;", response.text)
        self.assertIn("@media (max-width: 639px)", response.text)
        self.assertNotIn("@media (max-width: 900px)", response.text)
        self.assertNotIn("@media (max-width: 600px)", response.text)
        self.assertIn(
            ".detail-header > .status-badge { align-self: flex-start; }",
            response.text,
        )
        self.assertIn(
            ".history-namespace { grid-area: namespace; "
            + "color: var(--text-tertiary); font-size: 12px; }",
            response.text,
        )
        self.assertIn(
            ".pipeline-stage dd { margin: var(--space-1) 0 0; "
            + "font-size: 14px; font-weight: 700; line-height: 1.45; "
            + "word-break: keep-all; overflow-wrap: break-word; }",
            response.text,
        )
        self.assertIn(".quality-values span { white-space: nowrap; }", response.text)

    def test_initial_storage_failure_renders_safe_service_state(self) -> None:
        client = recovery_test_client(create_dashboard_app(FailingDashboardReader()))

        response = client.get("/?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 503)
        self.assertIn("운영 데이터를 불러오지 못했습니다", response.text)
        self.assertIn("잠시 후 다시 조회해 주세요", response.text)
        self.assertNotIn("credential-like", response.text)


if __name__ == "__main__":
    _ = unittest.main()
