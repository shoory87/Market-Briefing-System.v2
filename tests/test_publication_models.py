from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import unittest

from pydantic import ValidationError

from market_briefing.publication_models import (
    PublicationManifest,
    PublicationPackage,
    canonical_content_hash,
)
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry


class PublicationModelTests(unittest.TestCase):
    def test_content_hash_is_stable_for_mapping_order_and_derived_fields(
        self,
    ) -> None:
        left = _publication_payload(
            source_hashes={
                "final_briefing.json": "a" * 64,
                "quality_review.json": "b" * 64,
            }
        )
        right = _publication_payload(
            source_hashes={
                "quality_review.json": "b" * 64,
                "final_briefing.json": "a" * 64,
            }
        )
        right["identity"]["created_at"] = "2026-08-03T21:05:00+09:00"
        right["identity"]["content_hash"] = "d" * 64
        right["channel_assets"] = [
            {
                "channel": "pdf",
                "asset_id": "report_pdf",
                "format": "pdf",
                "object_key": "publications/report.pdf",
                "mime_type": "application/pdf",
                "checksum": "e" * 64,
                "generation_status": "GENERATED",
                "qa_status": "QA_PASS",
                "page_count": 3,
            }
        ]

        self.assertEqual(
            canonical_content_hash(left),
            canonical_content_hash(right),
        )

    def test_content_hash_changes_when_editorial_content_changes(self) -> None:
        original = _publication_payload()
        changed = deepcopy(original)
        changed["editorial"]["core_judgment"] = "다른 핵심 판단"

        self.assertNotEqual(
            canonical_content_hash(original),
            canonical_content_hash(changed),
        )

    def test_publication_package_and_nested_models_are_frozen(self) -> None:
        package = PublicationPackage.model_validate(_publication_payload())

        with self.assertRaises(ValidationError):
            package.editorial.title = "변경된 제목"

        with self.assertRaises(ValidationError):
            package.safety.publish_eligible = False

        with self.assertRaises(TypeError):
            package.identity.source_artifact_hashes[
                "final_briefing.json"
            ] = "d" * 64

    def test_publication_package_rejects_unknown_fields(self) -> None:
        payload = _publication_payload()
        payload["unexpected"] = "must not cross contract"

        with self.assertRaises(ValidationError):
            PublicationPackage.model_validate(payload)

    def test_manifest_rejects_assets_outside_immutable_prefix(self) -> None:
        payload = _manifest_payload()
        payload["assets"][0]["object_key"] = "other-prefix/report.html"

        with self.assertRaisesRegex(
            ValidationError,
            "asset_outside_immutable_prefix",
        ):
            PublicationManifest.model_validate(payload)

    def test_json_schema_accepts_serialized_package(self) -> None:
        package = PublicationPackage.model_validate(_publication_payload())
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        schema = registry.load("publication-package.schema.json")

        self.assertEqual(
            validator.validate_schema_file("publication-package.schema.json"),
            [],
        )
        self.assertEqual(
            validator.validate(package.model_dump(mode="json"), schema),
            [],
        )

    def test_json_schema_rejects_values_outside_model_contract(self) -> None:
        payload = _publication_payload()
        payload["identity"]["namespace"] = "../unsafe"
        payload["channel_assets"] = [
            {
                "channel": "telegram",
                "asset_id": "report/html",
                "format": "x" * 41,
                "object_key": "/publications/report.html",
                "mime_type": "text/html",
                "checksum": "a" * 64,
                "generation_status": "GENERATED",
                "qa_status": "QA_PASS",
                "width": 0,
                "height": 10001,
                "page_count": 0,
            }
        ]
        registry = SchemaRegistry(Path("schemas"))
        issues = JsonSchemaValidator(registry).validate(
            payload,
            registry.load("publication-package.schema.json"),
        )

        issue_paths = {issue.path for issue in issues}
        self.assertIn("$.identity.namespace", issue_paths)
        self.assertIn("$.channel_assets[0].channel", issue_paths)
        self.assertIn("$.channel_assets[0].asset_id", issue_paths)
        self.assertIn("$.channel_assets[0].format", issue_paths)
        self.assertIn("$.channel_assets[0].object_key", issue_paths)
        self.assertIn("$.channel_assets[0].width", issue_paths)
        self.assertIn("$.channel_assets[0].height", issue_paths)
        self.assertIn("$.channel_assets[0].page_count", issue_paths)


def _publication_payload(
    *,
    source_hashes: dict[str, str] | None = None,
) -> dict[str, object]:
    return {
        "identity": {
            "schema_version": "publication_package.v1",
            "date_kst": "2026-08-03",
            "briefing_type": "weekly_strategy_report",
            "namespace": "market-briefing-weekly-strategy-report-abc12",
            "package_version": "publication-renderer.v1",
            "created_at": "2026-08-03T20:05:00+09:00",
            "source_artifact_hashes": source_hashes
            or {
                "final_briefing.json": "a" * 64,
                "quality_review.json": "b" * 64,
            },
            "content_hash": "c" * 64,
        },
        "editorial": {
            "title": "주간 전략 리포트",
            "summary": "수급과 거래대금의 지속성을 확인할 구간입니다.",
            "market_character": "대형주 수급 확인 장세",
            "core_judgment": "뉴스보다 외국인 수급의 지속성이 중요합니다.",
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


def _manifest_payload() -> dict[str, object]:
    prefix = (
        "publications/2026-08-03/weekly_strategy_report/"
        "market-briefing-weekly-strategy-report-abc12/" + "c" * 64
    )
    return {
        "schema_version": "publication_manifest.v1",
        "identity": _publication_payload()["identity"],
        "status": "QA_PASS",
        "immutable_prefix": prefix,
        "package_checksum": "f" * 64,
        "assets": [
            {
                "channel": "html",
                "asset_id": "report_html",
                "format": "html",
                "object_key": f"{prefix}/report.html",
                "mime_type": "text/html; charset=utf-8",
                "checksum": "1" * 64,
                "generation_status": "GENERATED",
                "qa_status": "QA_PASS",
            }
        ],
    }


if __name__ == "__main__":
    unittest.main()
