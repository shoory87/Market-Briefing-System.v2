from pathlib import Path
import unittest

from market_briefing.schema_validation import (
    JsonSchemaValidator,
    SchemaRegistry,
    validate_expected_samples,
)


class SchemaValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_expected_samples_validate_against_schemas(self) -> None:
        report = validate_expected_samples(self.root)
        failures = {label: issues for label, issues in report.items() if issues}

        self.assertEqual(failures, {})
        self.assertIn("configs/model_routing.example.json", report)
        self.assertIn("configs/source_registry.example.json", report)
        self.assertIn("configs/source_dataset_mapping.example.json", report)
        self.assertIn("configs/automation_schedule.example.json", report)
        self.assertIn("configs/market_calendar.example.json", report)
        self.assertIn("configs/master_context.example.json", report)
        self.assertIn("configs/incident_action_catalog.example.json", report)

    def test_validation_reports_missing_required_field_path(self) -> None:
        registry = SchemaRegistry(self.root / "schemas")
        validator = JsonSchemaValidator(registry)
        schema = registry.load("analysis-output.schema.json")

        issues = validator.validate(
            {
                "briefing_type": "morning_intraday_briefing",
                "narrative_blocks": [],
            },
            schema,
        )

        self.assertTrue(any(issue.path == "$.analyst_take" for issue in issues))

    def test_validation_resolves_local_source_ref_schema(self) -> None:
        registry = SchemaRegistry(self.root / "schemas")
        validator = JsonSchemaValidator(registry)
        schema = registry.load("structured-briefing.schema.json")

        data = {
            "briefing_type": "morning_intraday_briefing",
            "title": "t",
            "datetime_kst": "2026-06-03 10:40",
            "purpose": "p",
            "reader_question": "q",
            "one_line": "o",
            "market_character": "m",
            "delivery_policy": {
                "schedule_type": "regular",
                "delivery_required": True,
                "quality_gate_mode": "repair_then_send",
            },
            "analyst_take": {
                "market_character": "m",
                "core_judgment": "c",
            },
            "narrative_blocks": [],
            "summary_bullets": [],
            "sections": [],
            "source_refs": [
                {
                    "source": "fixture",
                    "source_tier": "unrated",
                    "verification_status": "confirmed",
                }
            ],
            "risk_notes": [],
            "quality_flags": {
                "has_html_tags": False,
                "has_buy_sell_recommendation": False,
                "has_unsupported_numbers": False,
                "has_unverified_assertion": False,
                "template_like_output": False,
                "needs_human_review": False,
            },
            "style_directives": {},
            "telegram": {"max_parts": 2, "target_parts": 1, "parts": []},
            "pdf": {"enabled": False, "sections": []},
        }

        issues = validator.validate(data, schema)

        self.assertTrue(any(issue.path == "$.source_refs[0].title" for issue in issues))

    def test_validation_enforces_one_of_exactly_one_match(self) -> None:
        registry = SchemaRegistry(self.root / "schemas")
        validator = JsonSchemaValidator(registry)
        schema = {"oneOf": [{"type": "string"}, {"type": "integer"}]}

        self.assertEqual(validator.validate("text", schema), [])
        self.assertTrue(
            any(
                issue.path == "$" and issue.message == "oneOf matched 0 schemas"
                for issue in validator.validate(True, schema)
            )
        )

        ambiguous_schema = {"oneOf": [{"type": "integer"}, {"type": "number"}]}
        self.assertTrue(
            any(
                issue.path == "$" and issue.message == "oneOf matched 2 schemas"
                for issue in validator.validate(1, ambiguous_schema)
            )
        )

    def test_validation_enforces_const_pattern_items_and_uniqueness(self) -> None:
        registry = SchemaRegistry(self.root / "schemas")
        validator = JsonSchemaValidator(registry)

        issues = validator.validate(
            {"mode": "live", "ids": ["bad", "bad", "extra"]},
            {
                "type": "object",
                "required": ["mode", "ids"],
                "properties": {
                    "mode": {"const": "dry_run"},
                    "ids": {
                        "type": "array",
                        "maxItems": 2,
                        "uniqueItems": True,
                        "items": {"type": "string", "pattern": "^id-[0-9]+$"},
                    },
                },
                "additionalProperties": False,
            },
        )

        messages = [issue.message for issue in issues]
        self.assertIn("expected const dry_run", messages)
        self.assertIn("maxItems 2", messages)
        self.assertIn("uniqueItems", messages)
        self.assertTrue(any(message.startswith("pattern ^id-") for message in messages))


if __name__ == "__main__":
    unittest.main()
