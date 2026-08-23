from __future__ import annotations

from copy import deepcopy
import json
import re
import unittest

from market_briefing.instagram_builder import build_instagram_package
from market_briefing.instagram_models import (
    InstagramContractError,
    canonical_instagram_hash,
)
from market_briefing.publication_models import PublicationPackage
from market_briefing.publication_safety import PublicationContractError
from tests.test_publication_models import _publication_payload


class InstagramBuilderTests(unittest.TestCase):
    def test_weekly_builder_is_deterministic_and_source_faithful(self) -> None:
        publication = _publication()

        left = build_instagram_package(publication)
        right = build_instagram_package(publication)

        self.assertEqual(left, right)
        self.assertEqual(left.package_hash, canonical_instagram_hash(left))
        self.assertEqual(left.layouts, ("4x5", "1x1", "9x16"))
        self.assertEqual(
            [card.role for card in left.editorial.cards],
            ["cover", "judgment", "liquidity", "checkpoints"],
        )
        source_text = json.dumps(
            publication.editorial.model_dump(mode="json"), ensure_ascii=False
        )
        output_text = " ".join(
            (
                left.editorial.caption,
                left.editorial.disclosure,
                *(
                    value
                    for card in left.editorial.cards
                    for value in (
                        card.title,
                        card.body,
                        card.alt_text,
                        *card.bullets,
                        *card.source_labels,
                    )
                ),
            )
        )
        self.assertLessEqual(len(left.editorial.caption), 2200)
        self.assertTrue(
            set(re.findall(r"\d+(?:[.,]\d+)?", output_text))
            <= set(re.findall(r"\d+(?:[.,]\d+)?", source_text)),
        )

    def test_second_section_becomes_context_card_without_rewriting(self) -> None:
        payload = _publication_payload()
        payload["editorial"]["sections"].append(
            {
                "section_id": "capex",
                "title": "산업과 CAPEX",
                "lines": ["설비투자의 지속성을 확인합니다."],
                "analyst_comment": "발주와 실적의 연결을 봅니다.",
                "data_refs": ["capex_orders"],
            }
        )
        package = build_instagram_package(PublicationPackage.model_validate(payload))

        context = package.editorial.cards[3]
        self.assertEqual(context.role, "context")
        self.assertEqual(context.title, "산업과 CAPEX")
        self.assertEqual(context.body, "설비투자의 지속성을 확인합니다.")
        self.assertIn("발주와 실적의 연결을 봅니다.", context.bullets)
        self.assertEqual(package.editorial.cards[-1].role, "checkpoints")

    def test_liquidity_section_is_selected_semantically_and_priority_context_is_preserved(
        self,
    ) -> None:
        payload = _publication_payload()
        payload["editorial"]["sections"] = [
            {
                "section_id": "capex",
                "title": "산업과 CAPEX",
                "lines": ["설비투자의 지속성을 확인합니다."],
                "analyst_comment": "발주와 실적의 연결을 봅니다.",
                "data_refs": ["capex_orders"],
            },
            {
                "section_id": "market_activity",
                "title": "시장 활동성",
                "lines": ["프로그램 수급의 연속성을 확인합니다."],
                "analyst_comment": "거래 주체의 확산 여부를 봅니다.",
                "data_refs": ["program_turnover"],
            },
        ]

        package = build_instagram_package(PublicationPackage.model_validate(payload))

        liquidity = package.editorial.cards[2]
        context = package.editorial.cards[3]
        self.assertEqual(liquidity.role, "liquidity")
        self.assertEqual(liquidity.title, "시장 활동성")
        self.assertIn("프로그램 수급의 연속성을 확인합니다.", liquidity.bullets)
        self.assertEqual(context.role, "context")
        self.assertEqual(context.title, "산업과 CAPEX")
        self.assertEqual(context.body, "설비투자의 지속성을 확인합니다.")

    def test_liquidity_matching_uses_english_token_boundaries(self) -> None:
        cases = (
            ("한국어 수급", ("market_activity",)),
            ("외국인 참여", ("foreign_flow",)),
            ("시장 참여", ("program_turnover",)),
        )
        for signal_title, data_refs in cases:
            with self.subTest(data_refs=data_refs):
                payload = _publication_payload()
                payload["editorial"]["sections"] = [
                    {
                        "section_id": "workflow",
                        "title": "운영 상태",
                        "lines": ["워크플로 상태를 점검합니다."],
                        "analyst_comment": None,
                        "data_refs": ["workflow_state"],
                    },
                    {
                        "section_id": "market_signal",
                        "title": signal_title,
                        "lines": ["실제 시장 유동성 신호를 점검합니다."],
                        "analyst_comment": None,
                        "data_refs": list(data_refs),
                    },
                ]

                package = build_instagram_package(
                    PublicationPackage.model_validate(payload)
                )

                liquidity = package.editorial.cards[2]
                self.assertEqual(liquidity.role, "liquidity")
                self.assertEqual(liquidity.title, signal_title)

    def test_context_card_prioritizes_industry_event_and_capex_sections(
        self,
    ) -> None:
        cases = (
            ("capital_plan", "설비투자와 CAPEX", ("capex_orders",)),
            ("catalyst", "정책 이벤트", ("event_calendar",)),
            ("sector_context", "산업 사이클", ("industry_cycle",)),
        )
        for section_id, expected_title, data_refs in cases:
            with self.subTest(section_id=section_id):
                payload = _publication_payload()
                payload["editorial"]["sections"] = [
                    {
                        "section_id": "liquidity",
                        "title": "외국인 수급",
                        "lines": ["외국인 수급의 지속성을 확인합니다."],
                        "analyst_comment": None,
                        "data_refs": ["foreign_flow"],
                    },
                    {
                        "section_id": "market_overview",
                        "title": "시장 요약",
                        "lines": ["시장 전반을 요약합니다."],
                        "analyst_comment": None,
                        "data_refs": ["market_state"],
                    },
                    {
                        "section_id": section_id,
                        "title": expected_title,
                        "lines": ["구조적 맥락과 후속 확인점을 설명합니다."],
                        "analyst_comment": None,
                        "data_refs": list(data_refs),
                    },
                ]

                package = build_instagram_package(
                    PublicationPackage.model_validate(payload)
                )

                context = package.editorial.cards[3]
                self.assertEqual(context.role, "context")
                self.assertEqual(context.title, expected_title)

    def test_alt_text_contains_every_visible_template_fact(self) -> None:
        package = build_instagram_package(_publication())

        for card in package.editorial.cards:
            with self.subTest(card_id=card.card_id):
                for visible_text in (
                    card.eyebrow,
                    card.title,
                    card.body,
                    *card.bullets,
                    *card.source_labels,
                    "FACTS LOCKED",
                    "투자 권유 아님",
                ):
                    self.assertIn(visible_text, card.alt_text)

    def test_monthly_uses_monthly_label_and_hash(self) -> None:
        monthly_payload = _publication_payload()
        monthly_payload["identity"]["briefing_type"] = "monthly_strategy_report"
        monthly = build_instagram_package(
            PublicationPackage.model_validate(monthly_payload)
        )
        weekly = build_instagram_package(_publication())

        self.assertEqual(monthly.editorial.cards[0].eyebrow, "MONTHLY STRATEGY")
        self.assertIn("#월간전략", monthly.editorial.hashtags)
        self.assertNotEqual(monthly.package_hash, weekly.package_hash)

    def test_renderer_version_changes_sidecar_package_hash(self) -> None:
        publication = _publication()
        first = build_instagram_package(
            publication,
            renderer_version="instagram-renderer.v1-a",
        )
        second = build_instagram_package(
            publication,
            renderer_version="instagram-renderer.v1-b",
        )

        self.assertNotEqual(first.package_hash, second.package_hash)
        self.assertEqual(first.base_identity.content_hash, second.base_identity.content_hash)

    def test_source_less_package_uses_internal_evidence_label(self) -> None:
        payload = _publication_payload()
        payload["editorial"]["sources"] = []
        package = build_instagram_package(PublicationPackage.model_validate(payload))

        self.assertIn("내부 검증 근거", package.editorial.caption)
        self.assertEqual(package.editorial.cards[0].source_labels, ())
        for card in package.editorial.cards:
            with self.subTest(card_id=card.card_id):
                self.assertIn("내부 검증 근거", card.alt_text)

    def test_out_of_bounds_content_uses_fixed_error_without_echo(self) -> None:
        payload = _publication_payload()
        secret_like = "A" * 181
        payload["editorial"]["title"] = secret_like

        with self.assertRaises(InstagramContractError) as captured:
            build_instagram_package(PublicationPackage.model_validate(payload))

        self.assertEqual(str(captured.exception), "instagram_content_out_of_bounds")
        self.assertNotIn(secret_like, str(captured.exception))

    def test_publication_safety_boundary_rejects_instruction_and_secret_variants(
        self,
    ) -> None:
        for unsafe_text in (
            "삼성전자를 매수하십시오",
            "삼성전자를 사십시오",
            "8만원 아래에서 손절하세요",
            "BUY 삼성전자",
            "BUY Samsung Electronics",
            "buy Samsung Electronics",
            "Rating: BUY Samsung Electronics",
            "We recommend investors buy Samsung Electronics",
            "Target price: 80,000 KRW",
            "Target price is 100000 KRW",
            "Stop loss at 80000 KRW",
            "Allocate 30% of the portfolio to semiconductors",
            "Samsung Electronics 30% allocation",
            "-----BEGIN PRIVATE KEY-----",
            "-----BEGIN ENCRYPTED PRIVATE KEY-----",
            "-----BEGIN PGP PRIVATE KEY BLOCK-----",
            "ASIA1234567890ABCDEF",
            "github_pat_" + "a" * 48,
            "gho_" + "a" * 36,
            "glpat-" + "a" * 20,
            "xoxb-123456789012-123456789012-" + "a" * 24,
            "xoxc-123456789012-123456789012-" + "a" * 24,
            "sk_test_" + "a" * 24,
            "123456789:AA" + "a" * 33,
            "eyJhbGciOiJIUzI1NiJ9."
            "eyJzdWIiOiIxMjM0NTY3ODkwIn0."
            "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
        ):
            payload = _publication_payload()
            payload["editorial"]["summary"] = unsafe_text
            publication = PublicationPackage.model_validate(payload)
            with self.subTest(kind=unsafe_text[:12]):
                with self.assertRaises(PublicationContractError):
                    build_instagram_package(publication)


def _publication() -> PublicationPackage:
    return PublicationPackage.model_validate(deepcopy(_publication_payload()))


if __name__ == "__main__":
    unittest.main()
