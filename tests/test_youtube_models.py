from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import unittest

from pydantic import ValidationError

from market_briefing.publication_models import PublicationPackage
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry
from market_briefing.youtube_models import (
    YouTubeContractError,
    YouTubeManifest,
    YouTubePackage,
    canonical_youtube_hash,
    validate_youtube_eligibility,
)
from tests.test_publication_models import _publication_payload


class YouTubeModelTests(unittest.TestCase):
    def test_package_is_frozen_strict_and_hash_is_deterministic(self) -> None:
        package = YouTubePackage.model_validate(_package_payload())

        self.assertEqual(package, YouTubePackage.model_validate(_package_payload()))
        self.assertEqual(canonical_youtube_hash(package), canonical_youtube_hash(package))
        with self.assertRaises(ValidationError):
            YouTubePackage.model_validate({**_package_payload(), "extra": True})
        with self.assertRaises(ValidationError):
            package.adapter_version = "changed"

    def test_candidate_duration_sequence_and_timecode_contracts(self) -> None:
        invalid_payloads = []
        two_titles = _package_payload()
        two_titles["editorial"]["title_candidates"] = ["제목 1", "제목 2"]
        invalid_payloads.append(two_titles)
        long_thumbnail = _package_payload()
        long_thumbnail["editorial"]["thumbnail_candidates"][0] = "가" * 61
        invalid_payloads.append(long_thumbnail)
        long_short = _package_payload()
        long_short["editorial"]["long_script"]["estimated_seconds"] = 299
        invalid_payloads.append(long_short)
        shorts_long = _package_payload()
        shorts_long["editorial"]["shorts_script"]["estimated_seconds"] = 61
        invalid_payloads.append(shorts_long)
        wrong_sequence = _package_payload()
        wrong_sequence["editorial"]["long_script"]["segments"][1]["sequence"] = 3
        invalid_payloads.append(wrong_sequence)
        wrong_timecode = _package_payload()
        wrong_timecode["editorial"]["chapters"][1]["timecode"] = "09:59"
        invalid_payloads.append(wrong_timecode)

        for payload in invalid_payloads:
            with self.subTest(case=len(str(payload))):
                with self.assertRaises(ValidationError):
                    YouTubePackage.model_validate(payload)

    def test_fact_chapter_and_chart_references_fail_closed(self) -> None:
        invalid_payloads = []
        unknown_fact = _package_payload()
        unknown_fact["editorial"]["long_script"]["segments"][0]["fact_ids"] = [
            "fact-999"
        ]
        invalid_payloads.append(unknown_fact)
        unknown_segment = _package_payload()
        unknown_segment["editorial"]["chapters"][0]["segment_ids"] = [
            "long-999"
        ]
        invalid_payloads.append(unknown_segment)
        unknown_chart_ref = _package_payload()
        unknown_chart_ref["editorial"]["scenes"][0]["chart_data_refs"] = [
            "invented_number"
        ]
        invalid_payloads.append(unknown_chart_ref)
        duplicate_fact = _package_payload()
        duplicate_fact["editorial"]["facts"].append(
            deepcopy(duplicate_fact["editorial"]["facts"][0])
        )
        invalid_payloads.append(duplicate_fact)

        for payload in invalid_payloads:
            with self.subTest(case=len(str(payload))):
                with self.assertRaises(ValidationError):
                    YouTubePackage.model_validate(payload)

    def test_manifest_requires_identity_prefix_unique_assets_and_pass_states(self) -> None:
        manifest = YouTubeManifest.model_validate(_manifest_payload())
        self.assertEqual(manifest.status, "QA_PASS")

        duplicate = _manifest_payload()
        duplicate["assets"].append(deepcopy(duplicate["assets"][0]))
        failed_asset = _manifest_payload()
        failed_asset["assets"][0]["qa_status"] = "FAILED"
        wrong_prefix = _manifest_payload()
        wrong_prefix["immutable_prefix"] = (
            "publications/2026-08-03/monthly_strategy_report/other/"
            + "c" * 64
            + "/youtube/adapter.v1/"
            + "d" * 64
        )
        for payload in (duplicate, failed_asset, wrong_prefix):
            with self.subTest(case=len(str(payload))):
                with self.assertRaises(ValidationError):
                    YouTubeManifest.model_validate(payload)

    def test_manifest_requires_the_exact_five_asset_contract(self) -> None:
        missing = _manifest_payload()
        missing["assets"] = missing["assets"][:1]
        unknown = _manifest_payload()
        unknown["assets"][0]["asset_id"] = "unknown-review-asset"

        for payload in (missing, unknown):
            with self.subTest(asset_count=len(payload["assets"])):
                with self.assertRaises(ValidationError):
                    YouTubeManifest.model_validate(payload)

    def test_eligibility_allows_only_rich_locked_weekly_monthly_packages(self) -> None:
        validate_youtube_eligibility(_rich_publication())
        monthly = _rich_publication_payload()
        monthly["identity"]["briefing_type"] = "monthly_strategy_report"
        validate_youtube_eligibility(PublicationPackage.model_validate(monthly))

        cases = []
        insufficient = _publication_payload()
        cases.append((insufficient, "insufficient_youtube_facts"))
        unlocked = _rich_publication_payload()
        unlocked["safety"]["facts_locked"] = False
        unlocked["safety"]["publish_eligible"] = False
        cases.append((unlocked, "facts_not_locked"))
        blocked = _rich_publication_payload()
        blocked["safety"]["unresolved_blocks"] = ["quality_block"]
        blocked["safety"]["publish_eligible"] = False
        cases.append((blocked, "unresolved_block"))
        unsupported = _rich_publication_payload()
        unsupported["identity"]["briefing_type"] = "closing_briefing"
        cases.append((unsupported, "unsupported_briefing_type"))

        for payload, code in cases:
            publication = PublicationPackage.model_validate(payload)
            with self.subTest(code=code):
                with self.assertRaises(YouTubeContractError) as captured:
                    validate_youtube_eligibility(publication)
                self.assertEqual(captured.exception.code, code)
                self.assertEqual(str(captured.exception), code)

    def test_json_schemas_match_package_and_manifest_contracts(self) -> None:
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        package_schema = registry.load("youtube-package.schema.json")
        manifest_schema = registry.load("youtube-manifest.schema.json")

        self.assertEqual(
            validator.validate_schema_file("youtube-package.schema.json"),
            [],
        )
        self.assertEqual(
            validator.validate_schema_file("youtube-manifest.schema.json"),
            [],
        )
        self.assertEqual(validator.validate(_package_payload(), package_schema), [])
        self.assertEqual(validator.validate(_manifest_payload(), manifest_schema), [])

        invalid_package = _package_payload()
        invalid_package["editorial"]["long_script"]["segments"][0]["fact_ids"] = [
            "fact-999"
        ]
        invalid_manifest = _manifest_payload()
        invalid_manifest["assets"][0]["generation_status"] = "FAILED"
        incomplete_manifest = _manifest_payload()
        incomplete_manifest["assets"] = incomplete_manifest["assets"][:1]
        self.assertNotEqual(
            validator.validate(invalid_package, package_schema),
            [],
        )
        self.assertNotEqual(
            validator.validate(invalid_manifest, manifest_schema),
            [],
        )
        self.assertNotEqual(
            validator.validate(incomplete_manifest, manifest_schema),
            [],
        )


def _package_payload() -> dict[str, object]:
    identity = deepcopy(_rich_publication_payload()["identity"])
    prefix = (
        "publications/2026-08-03/weekly_strategy_report/"
        "market-briefing-weekly-strategy-report-abc12/"
        + "c" * 64
        + "/youtube/youtube-adapter.v1/"
        + "d" * 64
    )
    del prefix
    return {
        "schema_version": "youtube_package.v1",
        "base_identity": identity,
        "adapter_version": "youtube-adapter.v1",
        "duration_profile": {
            "profile_id": "ko-spoken-chars.v1",
            "chars_per_second": 4,
        },
        "editorial": {
            "facts": [
                {
                    "fact_id": "fact-001",
                    "source_path": "editorial.summary",
                    "text": "수급과 거래대금의 지속성을 확인할 구간입니다.",
                    "source_labels": ["KRX 공식 데이터"],
                    "data_refs": ["foreign_flow"],
                },
                {
                    "fact_id": "fact-002",
                    "source_path": "editorial.core_judgment",
                    "text": "뉴스보다 외국인 수급의 지속성이 중요합니다.",
                    "source_labels": ["KRX 공식 데이터"],
                    "data_refs": ["foreign_flow"],
                },
                {
                    "fact_id": "fact-003",
                    "source_path": "editorial.liquidity_quality",
                    "text": "거래대금은 대형주에 집중됐습니다.",
                    "source_labels": ["KRX 공식 데이터"],
                    "data_refs": ["turnover"],
                },
            ],
            "title_candidates": [
                "주간 전략 리포트",
                "주간 전략 리포트 | 대형주 수급 확인 장세",
                "주간 전략 리포트 | 수급과 거래대금",
            ],
            "thumbnail_candidates": [
                "주간 전략 리포트",
                "대형주 수급 확인 장세",
            ],
            "description": "검증된 주간 전략 리포트의 사실 잠금 영상 검토 패키지입니다.",
            "long_script": {
                "estimated_seconds": 300,
                "segments": [
                    {
                        "segment_id": "long-001",
                        "sequence": 1,
                        "role": "opening",
                        "fact_ids": ["fact-001"],
                        "transition_id": "opening_context",
                        "estimated_seconds": 100,
                    },
                    {
                        "segment_id": "long-002",
                        "sequence": 2,
                        "role": "judgment",
                        "fact_ids": ["fact-002"],
                        "transition_id": "evidence_bridge",
                        "estimated_seconds": 100,
                    },
                    {
                        "segment_id": "long-003",
                        "sequence": 3,
                        "role": "liquidity",
                        "fact_ids": ["fact-003"],
                        "transition_id": "closing_check",
                        "estimated_seconds": 100,
                    },
                ],
            },
            "shorts_script": {
                "estimated_seconds": 40,
                "segments": [
                    {
                        "segment_id": "short-001",
                        "sequence": 1,
                        "role": "opening",
                        "fact_ids": ["fact-001"],
                        "transition_id": "short_hook",
                        "estimated_seconds": 20,
                    },
                    {
                        "segment_id": "short-002",
                        "sequence": 2,
                        "role": "judgment",
                        "fact_ids": ["fact-002"],
                        "transition_id": "short_close",
                        "estimated_seconds": 20,
                    },
                ],
            },
            "chapters": [
                {
                    "chapter_id": "chapter-001",
                    "sequence": 1,
                    "start_seconds": 0,
                    "timecode": "00:00",
                    "title": "시장 성격",
                    "segment_ids": ["long-001"],
                },
                {
                    "chapter_id": "chapter-002",
                    "sequence": 2,
                    "start_seconds": 100,
                    "timecode": "01:40",
                    "title": "핵심 판단",
                    "segment_ids": ["long-002"],
                },
                {
                    "chapter_id": "chapter-003",
                    "sequence": 3,
                    "start_seconds": 200,
                    "timecode": "03:20",
                    "title": "수급과 거래대금",
                    "segment_ids": ["long-003"],
                },
            ],
            "pinned_comment": "출처와 다음 확인 포인트는 설명란의 검증 근거를 확인해 주세요.",
            "scenes": [
                {
                    "scene_id": "scene-001",
                    "sequence": 1,
                    "segment_id": "long-001",
                    "broll_category": "market_board",
                    "chart_data_refs": ["foreign_flow"],
                },
                {
                    "scene_id": "scene-002",
                    "sequence": 2,
                    "segment_id": "long-003",
                    "broll_category": "data_chart",
                    "chart_data_refs": ["turnover"],
                },
            ],
            "source_labels": ["KRX 공식 데이터"],
            "disclosure": "이 자료는 투자 판단을 위한 정보이며 투자 권유가 아닙니다.",
        },
        "package_hash": "d" * 64,
    }


def _manifest_payload() -> dict[str, object]:
    package = _package_payload()
    identity = deepcopy(package["base_identity"])
    prefix = (
        "publications/2026-08-03/weekly_strategy_report/"
        "market-briefing-weekly-strategy-report-abc12/"
        + "c" * 64
        + "/youtube/youtube-adapter.v1/"
        + "d" * 64
    )
    assets = []
    for asset_id, kind, filename, mime_type in (
        ("youtube-package-json", "package_json", "youtube_package.json", "application/json"),
        ("long-script", "long_script", "long_script.md", "text/markdown; charset=utf-8"),
        ("shorts-script", "shorts_script", "shorts_script.md", "text/markdown; charset=utf-8"),
        ("video-prompt", "video_prompt", "video_prompt.md", "text/markdown; charset=utf-8"),
        ("youtube-package-zip", "package_zip", "youtube-package.zip", "application/zip"),
    ):
        assets.append(
            {
                "asset_id": asset_id,
                "kind": kind,
                "object_key": f"{prefix}/{filename}",
                "mime_type": mime_type,
                "checksum": "e" * 64,
                "generation_status": "GENERATED",
                "qa_status": "QA_PASS",
            }
        )
    return {
        "schema_version": "youtube_manifest.v1",
        "base_identity": identity,
        "status": "QA_PASS",
        "immutable_prefix": prefix,
        "package_checksum": "e" * 64,
        "assets": assets,
    }


def _rich_publication_payload() -> dict[str, object]:
    payload = deepcopy(_publication_payload())
    sections = []
    for index in range(16):
        sections.append(
            {
                "section_id": f"section_{index:02d}",
                "title": f"검증 섹션 {index + 1}",
                "lines": [
                    f"검증된 시장 사실 {index + 1}은 수급 주체의 연속성과 거래대금의 확산 여부를 함께 살피며 다음 확인 지점을 구체적으로 연결합니다."
                ],
                "analyst_comment": f"해석 근거 {index + 1}은 공식 자료의 방향과 기존 판단이 일치하는지 확인하는 데 사용합니다.",
                "data_refs": [f"verified_ref_{index:02d}"],
            }
        )
    payload["editorial"]["sections"] = sections
    return payload


def _rich_publication() -> PublicationPackage:
    return PublicationPackage.model_validate(_rich_publication_payload())


if __name__ == "__main__":
    unittest.main()
