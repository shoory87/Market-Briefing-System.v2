from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from market_briefing.jsonio import write_json_file
from market_briefing.publication_builder import (
    PublicationBuildError,
    PublicationSourceBundle,
    build_publication_package,
)
from market_briefing.publication_safety import PublicationContractError


NAMESPACE = "market-briefing-weekly-strategy-report-abc12"
DATE_KST = "2026-08-03"
BRIEFING_TYPE = "weekly_strategy_report"
DURABLE_NAMESPACE = f"{DATE_KST}/{BRIEFING_TYPE}/{NAMESPACE}"
NOW = datetime.fromisoformat("2026-08-03T20:05:00+09:00")


class PublicationBuilderTests(unittest.TestCase):
    def test_builder_normalizes_approved_weekly_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            _write_approved_run(run_dir)

            bundle = PublicationSourceBundle.from_directory(
                run_dir,
                namespace=NAMESPACE,
            )
            package = build_publication_package(bundle, created_at=NOW)

        self.assertEqual(
            package.identity.briefing_type,
            "weekly_strategy_report",
        )
        self.assertEqual(package.identity.date_kst.isoformat(), "2026-08-03")
        self.assertEqual(package.identity.namespace, NAMESPACE)
        self.assertEqual(package.editorial.title, "주간 전략 리포트")
        self.assertEqual(
            package.editorial.core_judgment,
            "외국인 현물 수급의 지속성이 핵심입니다.",
        )
        self.assertEqual(
            [section.section_id for section in package.editorial.sections],
            ["market_structure", "liquidity"],
        )
        self.assertEqual(
            package.editorial.checkpoints,
            ("외국인 현물 순매수", "프로그램 매매 방향"),
        )
        self.assertTrue(package.safety.publish_eligible)
        self.assertEqual(package.safety.unresolved_blocks, ())
        self.assertEqual(package.channel_assets, ())

    def test_builder_extracts_execution_namespace_from_production_path(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            payloads = _approved_payloads()
            payloads["scheduled_job_run_manifest.json"][
                "durable_output_namespace"
            ] = DURABLE_NAMESPACE
            payloads["durable_output_manifest.json"][
                "namespace"
            ] = DURABLE_NAMESPACE
            _write_payloads(run_dir, payloads)

            package = build_publication_package(
                PublicationSourceBundle.from_directory(
                    run_dir,
                    namespace=NAMESPACE,
                ),
                created_at=NOW,
            )

        self.assertEqual(package.identity.namespace, NAMESPACE)

    def test_builder_rejects_invalid_production_namespace_with_fixed_code(
        self,
    ) -> None:
        invalid_namespaces = (
            f"{DATE_KST}/{BRIEFING_TYPE}",
            f"2026-08-04/{BRIEFING_TYPE}/{NAMESPACE}",
            f"{DATE_KST}/closing_briefing/{NAMESPACE}",
            f"{DATE_KST}/{BRIEFING_TYPE}/unsafe namespace",
        )
        for durable_namespace in invalid_namespaces:
            with self.subTest(durable_namespace=durable_namespace):
                with tempfile.TemporaryDirectory() as tmp:
                    run_dir = Path(tmp)
                    payloads = _approved_payloads()
                    payloads["scheduled_job_run_manifest.json"][
                        "durable_output_namespace"
                    ] = durable_namespace
                    payloads["durable_output_manifest.json"][
                        "namespace"
                    ] = durable_namespace
                    _write_payloads(run_dir, payloads)
                    bundle = PublicationSourceBundle.from_directory(
                        run_dir,
                        namespace=NAMESPACE,
                    )

                    with self.assertRaises(PublicationBuildError) as captured:
                        build_publication_package(bundle, created_at=NOW)

                self.assertEqual(captured.exception.code, "identity_mismatch")
                self.assertEqual(str(captured.exception), "identity_mismatch")
                self.assertNotIn(durable_namespace, str(captured.exception))

    def test_builder_hashes_all_six_source_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            _write_approved_run(run_dir)

            bundle = PublicationSourceBundle.from_directory(
                run_dir,
                namespace=NAMESPACE,
            )
            package = build_publication_package(bundle, created_at=NOW)

        self.assertEqual(
            set(package.identity.source_artifact_hashes),
            {
                "scheduled_job_run_manifest.json",
                "durable_output_manifest.json",
                "structured_briefing.json",
                "final_briefing.json",
                "quality_review.json",
                "analyst_review.json",
            },
        )
        self.assertTrue(
            all(
                len(digest) == 64
                for digest in package.identity.source_artifact_hashes.values()
            )
        )
        self.assertEqual(len(package.identity.content_hash), 64)

    def test_content_hash_does_not_change_with_generation_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            _write_approved_run(run_dir)
            bundle = PublicationSourceBundle.from_directory(
                run_dir,
                namespace=NAMESPACE,
            )

            first = build_publication_package(bundle, created_at=NOW)
            second = build_publication_package(
                bundle,
                created_at=datetime.fromisoformat(
                    "2026-08-03T21:05:00+09:00"
                ),
            )

        self.assertEqual(
            first.identity.content_hash,
            second.identity.content_hash,
        )

    def test_builder_sanitizes_local_source_and_preserves_https_source(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            payloads = _approved_payloads()
            payloads["structured_briefing.json"]["source_refs"] = [
                {
                    "source": "C:/Users/person/private/input.json",
                    "title": "내부 주간 입력",
                    "source_tier": "S",
                    "verification_status": "confirmed",
                },
                {
                    "source": "https://data.krx.co.kr/example",
                    "title": "KRX 공식 데이터",
                    "source_tier": "S",
                    "verification_status": "confirmed",
                },
            ]
            _write_payloads(run_dir, payloads)

            package = build_publication_package(
                PublicationSourceBundle.from_directory(
                    run_dir,
                    namespace=NAMESPACE,
                ),
                created_at=NOW,
            )

        self.assertEqual(package.editorial.sources[0].label, "내부 검증 근거")
        self.assertIsNone(package.editorial.sources[0].url)
        self.assertEqual(
            package.editorial.sources[1].url,
            "https://data.krx.co.kr/example",
        )

    def test_builder_uses_structured_long_form_not_telegram_parts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            payloads = _approved_payloads()
            payloads["final_briefing.json"]["parts"] = [
                "Telegram 전용 압축 문장"
            ]
            _write_payloads(run_dir, payloads)

            package = build_publication_package(
                PublicationSourceBundle.from_directory(
                    run_dir,
                    namespace=NAMESPACE,
                ),
                created_at=NOW,
            )

        self.assertNotIn(
            "Telegram 전용 압축 문장",
            package.editorial.core_judgment,
        )
        self.assertEqual(
            package.editorial.core_judgment,
            "외국인 현물 수급의 지속성이 핵심입니다.",
        )

    def test_builder_rejects_each_approval_boundary_with_fixed_code(self) -> None:
        cases = (
            (
                "identity_mismatch",
                lambda p: p["durable_output_manifest.json"].update(
                    {"date_kst": "2026-08-04"}
                ),
            ),
            (
                "identity_mismatch",
                lambda p: p["durable_output_manifest.json"].update(
                    {"namespace": "different-run"}
                ),
            ),
            (
                "facts_not_locked",
                lambda p: p["final_briefing.json"].update(
                    {"facts_locked": False}
                ),
            ),
            (
                "unresolved_block",
                lambda p: p["quality_review.json"].update(
                    {"block_issues": [{"code": "blocked"}]}
                ),
            ),
            (
                "review_not_passed",
                lambda p: p["quality_review.json"][
                    "professional_quality"
                ].update({"passed": False}),
            ),
            (
                "review_not_passed",
                lambda p: p["analyst_review.json"].update({"passed": False}),
            ),
            (
                "durable_not_completed",
                lambda p: p["durable_output_manifest.json"].update(
                    {"status": "failed"}
                ),
            ),
        )
        for expected_code, mutate in cases:
            with self.subTest(expected_code=expected_code, mutate=mutate):
                with tempfile.TemporaryDirectory() as tmp:
                    run_dir = Path(tmp)
                    payloads = _approved_payloads()
                    mutate(payloads)
                    _write_payloads(run_dir, payloads)
                    bundle = PublicationSourceBundle.from_directory(
                        run_dir,
                        namespace=NAMESPACE,
                    )

                    with self.assertRaises(PublicationBuildError) as captured:
                        build_publication_package(bundle, created_at=NOW)

                self.assertEqual(captured.exception.code, expected_code)
                self.assertEqual(str(captured.exception), expected_code)

    def test_source_bundle_rejects_missing_artifact_without_raw_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            payloads = _approved_payloads()
            del payloads["final_briefing.json"]
            _write_payloads(run_dir, payloads)

            with self.assertRaises(PublicationBuildError) as captured:
                PublicationSourceBundle.from_directory(
                    run_dir,
                    namespace=NAMESPACE,
                )

        self.assertEqual(captured.exception.code, "missing_publication_artifact")
        self.assertEqual(str(captured.exception), "missing_publication_artifact")
        self.assertNotIn(str(run_dir), str(captured.exception))

    def test_builder_rejects_prohibited_language_from_structured_content(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            payloads = _approved_payloads()
            payloads["structured_briefing.json"]["analyst_take"][
                "core_judgment"
            ] = "매수" + " 추천"
            _write_payloads(run_dir, payloads)
            bundle = PublicationSourceBundle.from_directory(
                run_dir,
                namespace=NAMESPACE,
            )

            with self.assertRaises(PublicationContractError) as captured:
                build_publication_package(bundle, created_at=NOW)

        self.assertEqual(captured.exception.code, "prohibited_language")


def _write_approved_run(root: Path) -> None:
    _write_payloads(root, _approved_payloads())


def _write_payloads(root: Path, payloads: dict[str, dict[str, object]]) -> None:
    for filename, payload in payloads.items():
        write_json_file(root / filename, payload)


def _approved_payloads() -> dict[str, dict[str, object]]:
    return deepcopy(
        {
            "scheduled_job_run_manifest.json": {
                "schema_version": "scheduled_briefing_job_run.v1",
                "briefing_type": "weekly_strategy_report",
                "date_kst": "2026-08-03",
                "status": "completed",
                "durable_output_namespace": NAMESPACE,
            },
            "durable_output_manifest.json": {
                "schema_version": "durable_output_manifest.v1",
                "briefing_type": "weekly_strategy_report",
                "date_kst": "2026-08-03",
                "namespace": NAMESPACE,
                "status": "completed",
            },
            "structured_briefing.json": {
                "schema_version": "structured_briefing.v1",
                "briefing_type": "weekly_strategy_report",
                "title": "구조화된 주간 리포트",
                "one_line": "수급과 거래대금의 지속성을 확인할 구간입니다.",
                "analyst_take": {
                    "market_character": "대형주 수급 확인 장세",
                    "core_judgment": "외국인 현물 수급의 지속성이 핵심입니다.",
                    "liquidity_quality": "거래대금은 대형주에 집중됐습니다.",
                    "base_case": "수급이 유지되면 선별 흐름이 이어질 수 있습니다.",
                    "risk_case": "프로그램 매도가 확대되면 흐름이 약해질 수 있습니다.",
                    "next_week_checkpoints": [
                        "외국인 현물 순매수",
                        "프로그램 매매 방향",
                    ],
                },
                "sections": [
                    {
                        "section_id": "liquidity",
                        "title": "수급과 거래대금",
                        "importance": 80,
                        "lines": ["외국인 수급의 지속성을 확인합니다."],
                        "analyst_comment": "수급의 폭을 함께 봅니다.",
                        "data_refs": ["foreign_flow"],
                    },
                    {
                        "section_id": "market_structure",
                        "title": "시장 구조",
                        "importance": 95,
                        "lines": ["대형주 중심의 선별 장세입니다."],
                        "analyst_comment": "뉴스보다 수급을 우선합니다.",
                        "data_refs": ["market_snapshot"],
                    },
                ],
                "source_refs": [
                    {
                        "source": "https://data.krx.co.kr/example",
                        "title": "KRX 공식 데이터",
                        "source_tier": "S",
                        "verification_status": "confirmed",
                    }
                ],
            },
            "final_briefing.json": {
                "schema_version": "final_briefing.v1",
                "briefing_type": "weekly_strategy_report",
                "title": "주간 전략 리포트",
                "facts_locked": True,
                "parts": ["Telegram용 최종 요약"],
            },
            "quality_review.json": {
                "schema_version": "quality_review.v1",
                "quality_score": 97,
                "delivery_decision": "send",
                "block_issues": [],
                "professional_quality": {
                    "score": 97,
                    "passed": True,
                },
            },
            "analyst_review.json": {
                "schema_version": "analyst_review.v1",
                "passed": True,
                "professional_quality_score": 92,
                "issue_codes": [],
                "facts_locked": True,
            },
        }
    )


if __name__ == "__main__":
    unittest.main()
