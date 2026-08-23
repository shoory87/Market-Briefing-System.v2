from __future__ import annotations

from copy import deepcopy
import unittest

from market_briefing.publication_models import PublicationPackage
from market_briefing.renderer.html import render_publication_html


class PublicationHtmlRendererTests(unittest.TestCase):
    def test_weekly_html_is_standalone_semantic_and_script_free(self) -> None:
        html = render_publication_html(_package()).decode("utf-8")

        self.assertTrue(html.lower().startswith("<!doctype html>"))
        self.assertIn('<html lang="ko">', html)
        self.assertIn('name="viewport"', html)
        self.assertIn("<main", html)
        self.assertIn("<article", html)
        self.assertIn("<section", html)
        self.assertIn("<style>", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("<link rel=", html.lower())
        self.assertNotIn("C:/Users/", html)
        self.assertNotIn("확인 필요", html)

    def test_strategy_report_has_cover_toc_and_print_contract(self) -> None:
        html = render_publication_html(_package()).decode("utf-8")

        self.assertIn('data-report-layout="strategy"', html)
        self.assertIn('aria-label="리포트 목차"', html)
        self.assertIn('class="publication-cover"', html)
        self.assertIn('class="publication-page-break"', html)
        self.assertIn("@media print", html)
        self.assertIn("@page", html)

    def test_strategy_print_contract_has_only_one_cover_page_break(self) -> None:
        html = render_publication_html(_package()).decode("utf-8")
        print_css = html.split("@media print", maxsplit=1)[1]

        self.assertEqual(print_css.count("break-after: page"), 1)

    def test_daily_report_uses_compact_layout_without_toc(self) -> None:
        html = render_publication_html(
            _package(briefing_type="closing_briefing")
        ).decode("utf-8")

        self.assertIn('data-report-layout="daily"', html)
        self.assertNotIn('aria-label="리포트 목차"', html)
        self.assertNotIn('class="publication-cover"', html)
        self.assertIn("장마감 브리핑", html)

    def test_html_escapes_untrusted_editorial_markup(self) -> None:
        payload = _payload()
        payload["editorial"]["title"] = '<img src=x onerror="alert(1)">'
        package = PublicationPackage.model_validate(payload)

        html = render_publication_html(package).decode("utf-8")

        self.assertNotIn('<img src=x onerror="alert(1)">', html)
        self.assertIn("&lt;img", html)
        self.assertIn("&#34;alert(1)&#34;", html)

    def test_html_shows_sources_disclosure_and_immutable_identity(self) -> None:
        package = _package()

        html = render_publication_html(package).decode("utf-8")

        self.assertIn("KRX 공식 데이터", html)
        self.assertIn("확인됨", html)
        self.assertIn(package.editorial.disclosure, html)
        self.assertIn(package.identity.namespace, html)
        self.assertIn(package.identity.content_hash, html)
        self.assertIn("수급과 거래대금", html)

    def test_same_package_renders_identical_html_bytes(self) -> None:
        package = _package()

        first = render_publication_html(package)
        second = render_publication_html(package)

        self.assertEqual(first, second)


def _package(
    *,
    briefing_type: str = "weekly_strategy_report",
) -> PublicationPackage:
    payload = _payload()
    payload["identity"]["briefing_type"] = briefing_type
    if briefing_type == "closing_briefing":
        payload["editorial"]["title"] = "장마감 브리핑"
    return PublicationPackage.model_validate(payload)


def _payload() -> dict[str, object]:
    return deepcopy(
        {
            "identity": {
                "schema_version": "publication_package.v1",
                "date_kst": "2026-08-03",
                "briefing_type": "weekly_strategy_report",
                "namespace": "market-briefing-weekly-strategy-report-abc12",
                "package_version": "publication-renderer.v1",
                "created_at": "2026-08-03T20:05:00+09:00",
                "source_artifact_hashes": {
                    "final_briefing.json": "a" * 64,
                    "quality_review.json": "b" * 64,
                },
                "content_hash": "c" * 64,
            },
            "editorial": {
                "title": "주간 전략 리포트",
                "summary": "수급과 거래대금의 지속성을 확인할 구간입니다.",
                "market_character": "대형주 수급 확인 장세",
                "core_judgment": "외국인 현물 수급의 지속성이 핵심입니다.",
                "liquidity_quality": "거래대금은 대형주에 집중됐습니다.",
                "base_case": "수급이 유지되면 선별 흐름이 이어질 수 있습니다.",
                "risk_case": "프로그램 매도가 확대되면 흐름이 약해질 수 있습니다.",
                "checkpoints": ["외국인 현물 순매수", "프로그램 매매 방향"],
                "sections": [
                    {
                        "section_id": "liquidity",
                        "title": "수급과 거래대금",
                        "lines": ["외국인 현물 수급의 지속성을 확인합니다."],
                        "analyst_comment": "수급의 폭이 시장 신뢰도를 좌우합니다.",
                        "data_refs": ["foreign_flow"],
                    }
                ],
                "sources": [
                    {
                        "label": "KRX 공식 데이터",
                        "title": "투자자별 매매동향",
                        "url": "https://data.krx.co.kr/",
                        "source_tier": "S",
                        "verification_status": "confirmed",
                    }
                ],
                "disclosure": "이 자료는 투자 판단을 위한 정보이며 투자 권유가 아닙니다.",
            },
            "safety": {
                "facts_locked": True,
                "quality_score": 97,
                "professional_score": 97,
                "analyst_score": 92,
                "unresolved_blocks": [],
                "publish_eligible": True,
            },
            "channel_assets": [],
        }
    )


if __name__ == "__main__":
    unittest.main()
