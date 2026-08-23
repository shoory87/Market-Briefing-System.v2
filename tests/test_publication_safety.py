from __future__ import annotations

import unittest

from market_briefing.publication_safety import (
    PublicationContractError,
    safe_source_ref,
    validate_publication_text,
)


class PublicationSafetyTests(unittest.TestCase):
    def test_rejects_direct_investment_instruction_without_echoing_input(
        self,
    ) -> None:
        rejected = "매수" + " 추천과 목표가 10000원"

        with self.assertRaises(PublicationContractError) as captured:
            validate_publication_text(rejected)

        self.assertEqual(captured.exception.code, "prohibited_language")
        self.assertEqual(str(captured.exception), "prohibited_language")
        self.assertNotIn(rejected, str(captured.exception))

    def test_allows_market_flow_language_that_is_not_an_instruction(self) -> None:
        for text in (
            "외국인 매수세의 지속성과 프로그램 매매 방향을 확인합니다.",
            "외국인 순매수 비중은 20%로 확대됐습니다.",
            "프로그램 매도 비중 축소가 장 후반 수급을 지지했습니다.",
        ):
            with self.subTest(text=text):
                validate_publication_text(text)

    def test_rejects_fixed_investment_instructions_without_echoing_input(
        self,
    ) -> None:
        for text in (
            "삼성전자를 지금 사세요",
            "삼성전자를 매수하십시오",
            "삼성전자를 매도하십시오",
            "삼성전자를 사십시오",
            "삼성전자를 파십시오",
            "삼성전자 매수 바랍니다",
            "8만원 아래에서 손절하세요",
            "8만원 아래에서 손절 바랍니다",
            "BUY 삼성전자",
            "BUY Samsung Electronics",
            "buy Samsung Electronics",
            "Buy Samsung Electronics",
            "BUY: Samsung Electronics",
            "Rating: BUY Samsung Electronics",
            "We recommend investors buy Samsung Electronics",
            "SELL 삼성전자",
            "Target price: 80,000 KRW",
            "Target price is 100000 KRW",
            "Set a stop-loss at 70,000 KRW",
            "Stop loss at 80000 KRW",
            "Allocate 30% of the portfolio to semiconductors",
            "Samsung Electronics 30% allocation",
            "목표 가격은 10만원",
            "손절 기준은 8만원",
            "포트폴리오에서 삼성전자를 30% 담으세요",
        ):
            with self.subTest(text=text):
                with self.assertRaises(PublicationContractError) as captured:
                    validate_publication_text(text)

                self.assertEqual(captured.exception.code, "prohibited_language")
                self.assertEqual(str(captured.exception), "prohibited_language")
                self.assertNotIn(text, str(captured.exception))

    def test_rejects_imperative_portfolio_weight_instructions(self) -> None:
        for text in (
            "포트폴리오 비중을 20%로 확대하세요.",
            "주식 비중을 40%까지 축소하십시오.",
            "현금 비중을 30%로 늘리세요.",
            "반도체 비중을 낮추시기 바랍니다.",
        ):
            with self.subTest(text=text):
                with self.assertRaisesRegex(
                    PublicationContractError,
                    "prohibited_language",
                ):
                    validate_publication_text(text)

    def test_rejects_stop_loss_line_variants(self) -> None:
        for text in ("손절 라인", "손절라인", "손절선"):
            with self.subTest(text=text):
                with self.assertRaisesRegex(
                    PublicationContractError,
                    "prohibited_language",
                ):
                    validate_publication_text(text)

    def test_rejects_raw_gap_labels(self) -> None:
        for text in (
            "확인 필요",
            "데이터 없음",
            "NEEDS_CONFIRMATION",
            "status: source_gap.",
        ):
            with self.subTest(text=text):
                with self.assertRaisesRegex(
                    PublicationContractError,
                    "raw_gap_label",
                ):
                    validate_publication_text(text)

    def test_raw_english_gap_labels_require_complete_tokens(self) -> None:
        for text in (
            "needs_confirmation_note는 내부 분류명이 아닙니다.",
            "source_gapless 분석은 일반 문장입니다.",
        ):
            with self.subTest(text=text):
                validate_publication_text(text)

    def test_rejects_secret_like_text_and_credential_filename(self) -> None:
        for text in (
            "Authorization: Bearer example",
            "TELEGRAM_BOT_TOKEN=example",
            "market-briefing-dashboard_oauth_credentials.json",
        ):
            with self.subTest(text=text):
                with self.assertRaisesRegex(
                    PublicationContractError,
                    "secret_like_text",
                ):
                    validate_publication_text(text)

    def test_rejects_bare_high_confidence_secret_shapes(self) -> None:
        for text in (
            "AKIA" + "1234567890" + "ABCDEF",
            "AIza" + "a" * 35,
            "ghp_" + "a" * 36,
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
            with self.subTest(prefix=text[:4]):
                with self.assertRaises(PublicationContractError) as captured:
                    validate_publication_text(text)

                self.assertEqual(captured.exception.code, "secret_like_text")
                self.assertEqual(str(captured.exception), "secret_like_text")
                self.assertNotIn(text, str(captured.exception))

    def test_rejects_local_absolute_paths(self) -> None:
        for text in (
            "C:/Users/person/project/private/input.json",
            "/home/person/project/private/input.json",
        ):
            with self.subTest(text=text):
                with self.assertRaisesRegex(
                    PublicationContractError,
                    "internal_path",
                ):
                    validate_publication_text(text)

    def test_local_source_path_is_replaced_by_safe_internal_label(self) -> None:
        source = safe_source_ref(
            "C:/Users/person/project/private/input.json",
            "주간 전략 입력 근거",
        )

        self.assertIsNone(source.url)
        self.assertEqual(source.label, "내부 검증 근거")
        self.assertEqual(source.title, "주간 전략 입력 근거")

    def test_https_source_is_preserved(self) -> None:
        source = safe_source_ref(
            "https://data.krx.co.kr/contents/example",
            "KRX 투자자별 매매동향",
        )

        self.assertEqual(source.url, "https://data.krx.co.kr/contents/example")
        self.assertEqual(source.label, "KRX 투자자별 매매동향")
        self.assertEqual(source.verification_status, "confirmed")

    def test_http_source_is_not_published(self) -> None:
        source = safe_source_ref(
            "http://data.krx.co.kr/contents/example",
            "KRX 투자자별 매매동향",
        )

        self.assertIsNone(source.url)
        self.assertEqual(source.label, "내부 검증 근거")

    def test_source_url_with_userinfo_is_not_published_or_echoed(self) -> None:
        raw_url = (
            "https://private-user-marker:private-password-marker@"
            "example.com/report"
        )

        source = safe_source_ref(raw_url, "외부 근거")

        self.assertIsNone(source.url)
        self.assertEqual(source.label, "내부 검증 근거")
        for rendered in (str(source), source.model_dump_json()):
            self.assertNotIn(raw_url, rendered)
            self.assertNotIn("private-user-marker", rendered)
            self.assertNotIn("private-password-marker", rendered)

    def test_sensitive_query_keys_are_not_published_after_decoding(self) -> None:
        sensitive_keys = (
            "api_key",
            "apikey",
            "token",
            "access_token",
            "secret",
            "password",
            "credential",
            "signature",
            "key",
            "API%5FKEY",
        )
        for index, key in enumerate(sensitive_keys):
            raw_url = (
                f"https://example.com/report?{key}=private-value-marker-{index}"
            )
            with self.subTest(key=key):
                source = safe_source_ref(raw_url, "외부 근거")

                self.assertIsNone(source.url)
                self.assertEqual(source.label, "내부 검증 근거")
                for rendered in (str(source), source.model_dump_json()):
                    self.assertNotIn(raw_url, rendered)
                    self.assertNotIn("private-value-marker", rendered)

    def test_source_url_fragment_is_stripped(self) -> None:
        source = safe_source_ref(
            "https://example.com/report?section=market#private-fragment-marker",
            "외부 근거",
        )

        self.assertEqual(
            source.url,
            "https://example.com/report?section=market",
        )
        self.assertNotIn("private-fragment-marker", str(source))

    def test_source_title_is_validated_without_echoing_sensitive_url(self) -> None:
        raw_url = "https://example.com/report?token=private-value-marker"

        with self.assertRaises(PublicationContractError) as captured:
            safe_source_ref(raw_url, "Authorization: Bearer private-title-marker")

        self.assertEqual(captured.exception.code, "secret_like_text")
        self.assertEqual(str(captured.exception), "secret_like_text")
        self.assertNotIn(raw_url, str(captured.exception))
        self.assertNotIn("private-title-marker", str(captured.exception))

    def test_unsafe_url_scheme_is_not_published(self) -> None:
        source = safe_source_ref(
            "javascript:alert(1)",
            "외부 근거",
        )

        self.assertIsNone(source.url)
        self.assertEqual(source.label, "내부 검증 근거")


if __name__ == "__main__":
    unittest.main()
