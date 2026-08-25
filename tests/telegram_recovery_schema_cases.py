from __future__ import annotations

from pathlib import Path
from typing import Final
import unittest

from pydantic import TypeAdapter

from market_briefing.json_types import JsonObject, json_object
from market_briefing.telegram_recovery_schema_validation import (
    validate_telegram_recovery_contract,
)


_JSON_OBJECT_ADAPTER: Final[TypeAdapter[JsonObject]] = TypeAdapter(JsonObject)


class TelegramRecoverySchemaTests(unittest.TestCase):
    def test_schema_and_sample_are_registered_without_issues(self) -> None:
        root = Path(__file__).resolve().parents[1]

        report = validate_telegram_recovery_contract(root)

        self.assertEqual(
            set(report),
            {
                "schemas/telegram-partial-recovery.schema.json",
                "samples/expected/telegram_partial_recovery.sample.json",
            },
        )
        self.assertEqual(
            {label: issues for label, issues in report.items() if issues}, {}
        )

    def test_schema_persists_only_event_envelope_and_immutable_part_facts(self) -> None:
        root = Path(__file__).resolve().parents[1]
        schema = _JSON_OBJECT_ADAPTER.validate_json(
            (root / "schemas" / "telegram-partial-recovery.schema.json").read_bytes()
        )

        self.assertEqual(
            set(json_object(schema["properties"])),
            {
                "schema_version",
                "case_id",
                "origin",
                "parts",
                "events",
                "logical_revision",
            },
        )
        self.assertEqual(
            set(
                json_object(
                    json_object(json_object(schema["$defs"])["RecoveryPartFact"])[
                        "properties"
                    ]
                )
            ),
            {"part_id", "part_index", "payload_digest"},
        )

    def test_schema_and_sample_exclude_raw_sensitive_field_names(self) -> None:
        root = Path(__file__).resolve().parents[1]
        artifacts = (
            root / "schemas" / "telegram-partial-recovery.schema.json",
            root / "samples" / "expected" / "telegram_partial_recovery.sample.json",
        )

        for artifact in artifacts:
            text = artifact.read_text(encoding="utf-8")
            for field in (
                '"target"',
                '"token"',
                '"payload"',
                '"response"',
                '"header"',
                '"exception"',
                '"confirmation_token"',
                '"state"',
                '"retry_gate"',
            ):
                with self.subTest(artifact=artifact.name, field=field):
                    self.assertNotIn(field, text)
