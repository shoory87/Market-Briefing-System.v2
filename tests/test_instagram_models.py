from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import unittest

from pydantic import ValidationError

from market_briefing.instagram_models import (
    InstagramContractError,
    InstagramManifest,
    InstagramPackage,
    layout_dimensions,
    validate_instagram_eligibility,
)
from market_briefing.publication_models import PublicationPackage
from market_briefing.schema_validation import JsonSchemaValidator, SchemaRegistry
from tests.test_publication_models import _publication_payload


class InstagramModelTests(unittest.TestCase):
    def test_package_is_frozen_and_requires_ordered_unique_cards(self) -> None:
        package = InstagramPackage.model_validate(_instagram_payload())

        with self.assertRaises(ValidationError):
            package.editorial.caption = "changed"

        duplicate = _instagram_payload()
        duplicate["editorial"]["cards"][1]["sequence"] = 1
        with self.assertRaisesRegex(ValidationError, "duplicate_card_sequence"):
            InstagramPackage.model_validate(duplicate)

    def test_layout_dimensions_are_fixed(self) -> None:
        self.assertEqual(layout_dimensions("4x5"), (1080, 1350))
        self.assertEqual(layout_dimensions("1x1"), (1080, 1080))
        self.assertEqual(layout_dimensions("9x16"), (1080, 1920))
        with self.assertRaisesRegex(ValueError, "invalid_instagram_layout"):
            layout_dimensions("story")

    def test_manifest_rejects_duplicate_assets_and_wrong_dimensions(self) -> None:
        duplicate = _manifest_payload()
        duplicate["assets"].append(deepcopy(duplicate["assets"][0]))
        with self.assertRaisesRegex(ValidationError, "duplicate_asset_id"):
            InstagramManifest.model_validate(duplicate)

        wrong = _manifest_payload()
        wrong["assets"][0]["width"] = 1000
        with self.assertRaisesRegex(ValidationError, "invalid_layout_dimensions"):
            InstagramManifest.model_validate(wrong)

    def test_models_reject_unsafe_ids_and_paths(self) -> None:
        payload = _instagram_payload()
        payload["editorial"]["cards"][0]["card_id"] = "../cover"
        with self.assertRaises(ValidationError):
            InstagramPackage.model_validate(payload)

        manifest = _manifest_payload()
        manifest["assets"][0]["object_key"] = "/secret/card.png"
        with self.assertRaises(ValidationError):
            InstagramManifest.model_validate(manifest)

    def test_eligibility_is_weekly_monthly_and_facts_locked_only(self) -> None:
        validate_instagram_eligibility(
            PublicationPackage.model_validate(_publication_payload())
        )
        monthly = _publication_payload()
        monthly["identity"]["briefing_type"] = "monthly_strategy_report"
        validate_instagram_eligibility(PublicationPackage.model_validate(monthly))

        for mutations, code in (
            (
                (("identity", "briefing_type", "closing_briefing"),),
                "unsupported_briefing_type",
            ),
            (
                (
                    ("safety", "facts_locked", False),
                    ("safety", "publish_eligible", False),
                ),
                "facts_not_locked",
            ),
            (
                (("safety", "publish_eligible", False),),
                "publication_not_eligible",
            ),
            (
                (
                    ("safety", "unresolved_blocks", ["blocked"]),
                    ("safety", "publish_eligible", False),
                ),
                "unresolved_block",
            ),
        ):
            payload = _publication_payload()
            for section, key, value in mutations:
                payload[section][key] = value
            with self.subTest(code=code):
                with self.assertRaisesRegex(InstagramContractError, code):
                    validate_instagram_eligibility(
                        PublicationPackage.model_validate(payload)
                    )

    def test_json_schema_matches_model_contract(self) -> None:
        package = InstagramPackage.model_validate(_instagram_payload())
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        schema = registry.load("instagram-package.schema.json")

        self.assertEqual(
            validator.validate_schema_file("instagram-package.schema.json"),
            [],
        )
        self.assertEqual(
            validator.validate(package.model_dump(mode="json"), schema),
            [],
        )

    def test_json_schema_requires_exact_layout_order(self) -> None:
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        schema = registry.load("instagram-package.schema.json")

        for layouts in (
            ["1x1", "4x5", "9x16"],
            ["4x5", "4x5", "9x16"],
        ):
            payload = _instagram_payload()
            payload["layouts"] = layouts
            with self.subTest(layouts=layouts):
                self.assertNotEqual(validator.validate(payload, schema), [])

    def test_json_schema_rejects_duplicate_card_fields(self) -> None:
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        schema = registry.load("instagram-package.schema.json")

        for field in ("card_id", "sequence"):
            payload = _instagram_payload()
            payload["editorial"]["cards"][1][field] = payload["editorial"][
                "cards"
            ][0][field]
            with self.subTest(field=field):
                issues = validator.validate(payload, schema)
                self.assertTrue(
                    any(field in issue.message for issue in issues),
                    issues,
                )

        out_of_order = _instagram_payload()
        out_of_order["editorial"]["cards"][1]["sequence"] = 3
        out_of_order["editorial"]["cards"][2]["sequence"] = 2
        self.assertNotEqual(validator.validate(out_of_order, schema), [])

    def test_manifest_json_schema_matches_model_contract(self) -> None:
        manifest = InstagramManifest.model_validate(_manifest_payload())
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        schema = registry.load("instagram-manifest.schema.json")

        self.assertEqual(
            validator.validate_schema_file("instagram-manifest.schema.json"),
            [],
        )
        self.assertEqual(
            validator.validate(manifest.model_dump(mode="json"), schema),
            [],
        )

        duplicate = manifest.model_dump(mode="json")
        duplicate["assets"].append(deepcopy(duplicate["assets"][0]))
        issues = validator.validate(duplicate, schema)
        self.assertTrue(
            any("asset_id" in issue.message for issue in issues),
            issues,
        )

    def test_manifest_schema_rejects_unapproved_assets_when_status_passes(self) -> None:
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        schema = registry.load("instagram-manifest.schema.json")

        for field, value in (
            ("qa_status", "NEEDS_REVIEW"),
            ("generation_status", "FAILED"),
        ):
            payload = _manifest_payload()
            payload["assets"][0][field] = value
            with self.subTest(field=field):
                with self.assertRaisesRegex(
                    ValidationError,
                    "invalid_manifest_status",
                ):
                    InstagramManifest.model_validate(payload)
                self.assertNotEqual(validator.validate(payload, schema), [])

    def test_manifest_schema_rejects_prefix_unrelated_to_base_identity(self) -> None:
        payload = _manifest_payload()
        unrelated_prefix = (
            "safe/unrelated/instagram/instagram-renderer.v1-test/" + "a" * 64
        )
        payload["immutable_prefix"] = unrelated_prefix
        payload["assets"][0]["object_key"] = (
            unrelated_prefix + "/4x5/carousel-01.png"
        )
        registry = SchemaRegistry(Path("schemas"))
        validator = JsonSchemaValidator(registry)
        schema = registry.load("instagram-manifest.schema.json")

        with self.assertRaisesRegex(ValidationError, "invalid_immutable_prefix"):
            InstagramManifest.model_validate(payload)
        self.assertNotEqual(validator.validate(payload, schema), [])


def _instagram_payload() -> dict[str, object]:
    identity = deepcopy(_publication_payload()["identity"])
    return {
        "schema_version": "instagram_package.v1",
        "base_identity": identity,
        "renderer_version": "instagram-renderer.v1",
        "layouts": ["4x5", "1x1", "9x16"],
        "editorial": {
            "cards": [
                {
                    "card_id": "cover",
                    "sequence": 1,
                    "role": "cover",
                    "eyebrow": "WEEKLY STRATEGY",
                    "title": "주간 전략 리포트",
                    "body": "대형주 수급 확인 장세",
                    "bullets": [],
                    "source_labels": ["KRX 공식 데이터"],
                    "alt_text": "주간 전략 리포트 표지. 대형주 수급 확인 장세.",
                },
                {
                    "card_id": "judgment",
                    "sequence": 2,
                    "role": "judgment",
                    "eyebrow": "CORE JUDGMENT",
                    "title": "핵심 판단",
                    "body": "뉴스보다 외국인 수급의 지속성이 중요합니다.",
                    "bullets": [],
                    "source_labels": ["KRX 공식 데이터"],
                    "alt_text": "핵심 판단. 뉴스보다 외국인 수급의 지속성이 중요합니다.",
                },
                {
                    "card_id": "checkpoints",
                    "sequence": 3,
                    "role": "checkpoints",
                    "eyebrow": "NEXT CHECKPOINTS",
                    "title": "다음 체크포인트",
                    "body": "다음 흐름에서 확인할 항목입니다.",
                    "bullets": ["외국인 현물 순매수", "프로그램 매매 방향"],
                    "source_labels": [],
                    "alt_text": "다음 체크포인트. 외국인 현물 순매수, 프로그램 매매 방향.",
                },
            ],
            "caption": "주간 전략 리포트\n투자 권유가 아닙니다.",
            "hashtags": ["#MarketSignalNote", "#주간전략"],
            "disclosure": "이 자료는 투자 판단을 위한 정보이며 투자 권유가 아닙니다.",
        },
        "package_hash": "d" * 64,
    }


def _manifest_payload() -> dict[str, object]:
    package = _instagram_payload()
    prefix = (
        "publications/2026-08-03/weekly_strategy_report/"
        "market-briefing-weekly-strategy-report-abc12/"
        + "c" * 64
        + "/instagram/instagram-renderer.v1-test/"
        + "d" * 64
    )
    return {
        "schema_version": "instagram_manifest.v1",
        "base_identity": package["base_identity"],
        "status": "QA_PASS",
        "immutable_prefix": prefix,
        "package_checksum": "e" * 64,
        "assets": [
            {
                "asset_id": "4x5-card-01",
                "kind": "card_png",
                "object_key": f"{prefix}/4x5/carousel-01.png",
                "mime_type": "image/png",
                "checksum": "f" * 64,
                "generation_status": "GENERATED",
                "qa_status": "QA_PASS",
                "layout": "4x5",
                "sequence": 1,
                "width": 1080,
                "height": 1350,
            }
        ],
    }


if __name__ == "__main__":
    unittest.main()
