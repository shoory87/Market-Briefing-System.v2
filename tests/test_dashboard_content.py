from __future__ import annotations

from datetime import date
import json
import unittest

from market_briefing.dashboard_content import DashboardContentRepository
from market_briefing.json_types import JsonValue
from market_briefing.dashboard_models import DashboardRun, DashboardStatus


class FakeStore:
    def __init__(self, artifacts: dict[str, JsonValue]) -> None:
        self.artifacts = artifacts

    def list_keys(self, prefix: str) -> tuple[str, ...]:
        return tuple(prefix + name for name in self.artifacts)

    def read_text(self, key: str) -> str:
        return json.dumps(self.artifacts[key.rsplit("/", 1)[-1]])


def _run() -> DashboardRun:
    return DashboardRun(
        namespace="safe-run",
        briefing_type="closing_briefing",
        date_kst=date(2026, 7, 21),
        as_of_kst="2026-07-21 16:10",
        status=DashboardStatus.NORMAL,
        pipeline_status="completed",
        quality_score=98,
        professional_score=98,
        analyst_score=98,
        delivery_decision="send",
        telegram_dispatch_status="ready",
        telegram_api_call_performed=False,
        live_send_confirmed=False,
        durable_status="completed",
        issue_codes=(),
        updated_at=None,
    )


class DashboardContentTests(unittest.TestCase):
    def test_load_extracts_only_safe_structured_and_final_text(self) -> None:
        store = FakeStore(
            {
                "structured_briefing.json": {
                    "one_line": "보정된 수급 판단입니다.",
                    "analyst_take": {"core_judgment": "보정된 핵심 판단입니다."},
                    "api_key": "must-not-cross-boundary",
                },
                "structured_briefing.initial.json": {
                    "one_line": "최초 생성된 수급 판단입니다.",
                    "analyst_take": {"core_judgment": "최초 생성된 핵심 판단입니다."},
                },
                "regular_repair_manifest.json": {
                    "status": "completed",
                    "attempt_count": 1,
                },
                "final_briefing.json": {
                    "title": "장마감 브리핑",
                    "parts": ["최종 발송 후보 1", "최종 발송 후보 2"],
                    "facts_locked": True,
                    "request_payload": "must-not-cross-boundary",
                },
            }
        )

        content = DashboardContentRepository(store, "scheduled_outputs").load(_run())

        self.assertEqual(content.generated_one_line, "최초 생성된 수급 판단입니다.")
        self.assertEqual(content.generated_core_judgment, "최초 생성된 핵심 판단입니다.")
        self.assertEqual(content.repaired_one_line, "보정된 수급 판단입니다.")
        self.assertEqual(content.repaired_core_judgment, "보정된 핵심 판단입니다.")
        self.assertEqual(content.repair_state.value, "applied")
        self.assertEqual(content.final_parts, ("최종 발송 후보 1", "최종 발송 후보 2"))
        self.assertTrue(content.facts_locked)
        self.assertNotIn("must-not-cross-boundary", content.model_dump_json())

    def test_load_does_not_fabricate_a_repair_stage_when_no_repair_occurred(self) -> None:
        store = FakeStore(
            {
                "structured_briefing.json": {
                    "one_line": "최초 생성된 수급 판단입니다.",
                    "analyst_take": {"core_judgment": "최초 생성된 핵심 판단입니다."},
                },
                "final_briefing.json": {
                    "title": "장마감 브리핑",
                    "parts": ["최종 발송 후보"],
                    "facts_locked": True,
                },
            }
        )

        content = DashboardContentRepository(store, "scheduled_outputs").load(_run())

        self.assertEqual(content.generated_one_line, "최초 생성된 수급 판단입니다.")
        self.assertIsNone(content.repaired_one_line)
        self.assertEqual(content.repair_state.value, "not_applied")

    def test_load_removes_repeated_one_line_prefix_from_core_display(self) -> None:
        store = FakeStore(
            {
                "structured_briefing.json": {
                    "one_line": "수급은 방어적입니다.",
                    "analyst_take": {
                        "core_judgment": (
                            "수급은 방어적입니다. 종가까지 프로그램 흐름을 "
                            "확인해야 합니다."
                        )
                    },
                },
                "final_briefing.json": {
                    "title": "장마감 브리핑",
                    "parts": ["최종 발송 후보"],
                    "facts_locked": True,
                },
            }
        )

        content = DashboardContentRepository(store, "scheduled_outputs").load(_run())

        self.assertEqual(
            content.generated_core_judgment,
            "종가까지 프로그램 흐름을 확인해야 합니다.",
        )

    def test_load_marks_legacy_repair_original_as_unavailable(self) -> None:
        store = FakeStore(
            {
                "structured_briefing.json": {
                    "one_line": "보정된 수급 판단입니다.",
                    "analyst_take": {"core_judgment": "보정된 핵심 판단입니다."},
                },
                "regular_repair_manifest.json": {
                    "status": "not_ready",
                    "attempt_count": 1,
                },
                "final_briefing.json": {
                    "title": "장마감 브리핑",
                    "parts": ["최종 발송 후보"],
                    "facts_locked": True,
                },
            }
        )

        content = DashboardContentRepository(store, "scheduled_outputs").load(_run())

        self.assertIsNone(content.generated_one_line)
        self.assertEqual(content.repaired_one_line, "보정된 수급 판단입니다.")
        self.assertEqual(content.repair_state.value, "original_unavailable")

    def test_load_marks_content_unavailable_when_required_artifact_is_missing(self) -> None:
        repository = DashboardContentRepository(FakeStore({}), "scheduled_outputs")

        with self.assertRaisesRegex(ValueError, "briefing_content_unavailable"):
            repository.load(_run())

    def test_load_rejects_final_part_that_exceeds_telegram_limit(self) -> None:
        store = FakeStore(
            {
                "structured_briefing.json": {
                    "one_line": "수급의 질이 지수보다 강했습니다.",
                    "analyst_take": {"core_judgment": "프로그램 매수 지속성이 핵심입니다."},
                },
                "final_briefing.json": {
                    "title": "장마감 브리핑",
                    "parts": ["가" * 4097],
                    "facts_locked": True,
                },
            }
        )

        with self.assertRaisesRegex(ValueError, "briefing_content_invalid"):
            DashboardContentRepository(store, "scheduled_outputs").load(_run())

    def test_load_rejects_unsafe_artifact_path_segment(self) -> None:
        unsafe_run = _run().model_copy(update={"namespace": "../outside"})
        repository = DashboardContentRepository(FakeStore({}), "scheduled_outputs")

        with self.assertRaisesRegex(ValueError, "invalid_dashboard_artifact_segment"):
            repository.load(unsafe_run)


if __name__ == "__main__":
    unittest.main()
