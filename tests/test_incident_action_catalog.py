from __future__ import annotations

import unittest
from pathlib import Path
from typing import Final

from pydantic import JsonValue, TypeAdapter

from market_briefing.dashboard_action_catalog import IncidentActionCatalog
from market_briefing.json_types import (
    JsonObject,
    json_list,
    json_object,
    json_string,
)

_JSON_OBJECT: Final = TypeAdapter(JsonObject)


class IncidentActionCatalogTests(unittest.TestCase):
    def test_catalog_covers_required_operational_incidents(self) -> None:
        root = Path(__file__).resolve().parents[1]
        catalog = _JSON_OBJECT.validate_json(
            (root / "configs" / "incident_action_catalog.example.json").read_bytes()
        )
        actions = _action_map(catalog)

        self.assertEqual(
            set(actions),
            {
                "scheduled_job_failed",
                "source_required_gap",
                "provider_limit",
                "prompt_too_large",
                "llm_budget_exceeded",
                "quality_below_threshold",
                "telegram_api_error",
                "duplicate_send_blocked",
                "durable_output_failed",
                "manifest_mismatch",
                "unexpected_not_due",
                "temporary_iam_cleanup_pending",
            },
        )
        telegram = actions["telegram_api_error"]
        self.assertIs(telegram.get("user_approval_required"), True)
        self.assertEqual(
            json_string(telegram.get("automation_policy")),
            "operator_approval",
        )
        self.assertEqual(
            set(_string_items(telegram.get("trigger_codes"))),
            {"telegram_api_error", "telegram_rate_limited"},
        )
        for action in actions.values():
            if json_string(action.get("automation_policy")) == "operator_approval":
                self.assertIs(action.get("user_approval_required"), True)

    def test_runtime_consumer_matches_only_shipped_sender_categories(self) -> None:
        root = Path(__file__).resolve().parents[1]
        catalog = IncidentActionCatalog.from_file(
            root / "configs" / "incident_action_catalog.example.json"
        )

        matched = catalog.for_issue_codes(
            ("telegram_api_error", "telegram_rate_limited")
        )
        unsupported = catalog.for_issue_codes(
            ("partial_sent", "telegram_partial_sent", "telegram_dispatch_failed")
        )

        self.assertEqual(
            tuple(action.action_id for action in matched),
            ("telegram_api_error",),
        )
        self.assertEqual(unsupported, ())


def _action_map(catalog: JsonObject) -> dict[str, JsonObject]:
    actions: dict[str, JsonObject] = {}
    for value in json_list(catalog.get("actions")):
        action = json_object(value)
        action_id = json_string(action.get("action_id"))
        if action_id is None:
            raise AssertionError
        actions[action_id] = action
    return actions


def _string_items(value: JsonValue) -> tuple[str, ...]:
    items = json_list(value)
    strings = tuple(item for item in items if isinstance(item, str))
    if len(strings) != len(items):
        raise AssertionError
    return strings


if __name__ == "__main__":
    _ = unittest.main()
