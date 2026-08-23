from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import load_json_file, write_json_file
from market_briefing.phase17_admin_alert_closeout import (
    generate_phase17_admin_alert_closeout,
)


class Phase17AdminAlertCloseoutTests(unittest.TestCase):
    def test_closeout_passes_complete_private_delivery_evidence(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            verification = root / "verification.json"
            smoke = root / "smoke.json"
            output_dir = root / "output"
            write_json_file(verification, _verification())
            write_json_file(smoke, _smoke())

            report = generate_phase17_admin_alert_closeout(
                verification_path=verification,
                smoke_report_path=smoke,
                date_kst="2026-07-25",
                output_dir=output_dir,
            )
            saved = load_json_file(
                output_dir
                / "2026-07-25"
                / "phase17_admin_alert_closeout_report.json"
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(saved, report)
        self.assertEqual(report["public_principal_count"], 0)
        self.assertEqual(report["alert_policy_count"], 5)
        self.assertEqual(report["enabled_alert_policy_count"], 5)
        self.assertEqual(report["notification_channel_bound_count"], 5)
        self.assertTrue(report["private_admin_alert_sent"])
        self.assertTrue(report["duplicate_alert_blocked"])
        self.assertEqual(report["telegram_api_call_count"], 1)
        self.assertEqual(report["issues"], [])
        self.assertFalse(report["gcp_mutation_performed"])
        self.assertFalse(report["telegram_api_call_performed"])

    def test_closeout_needs_review_when_duplicate_was_not_blocked(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            verification = root / "verification.json"
            smoke = root / "smoke.json"
            smoke_payload = _smoke()
            smoke_payload["duplicate_alert_blocked"] = False
            smoke_payload["duplicate_event_count"] = 0
            write_json_file(verification, _verification())
            write_json_file(smoke, smoke_payload)

            report = generate_phase17_admin_alert_closeout(
                verification_path=verification,
                smoke_report_path=smoke,
                date_kst="2026-07-25",
                output_dir=root / "output",
            )

        self.assertEqual(report["status"], "NEEDS_REVIEW")
        self.assertIn("duplicate_alert_not_blocked", report["issues"])

    def test_closeout_fails_when_relay_has_public_access(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            verification = root / "verification.json"
            smoke = root / "smoke.json"
            verification_payload = _verification()
            verification_payload["public_principal_count"] = 1
            write_json_file(verification, verification_payload)
            write_json_file(smoke, _smoke())

            report = generate_phase17_admin_alert_closeout(
                verification_path=verification,
                smoke_report_path=smoke,
                date_kst="2026-07-25",
                output_dir=root / "output",
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("public_relay_access_detected", report["issues"])

    def test_closeout_fails_when_secret_value_access_is_reported(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            verification = root / "verification.json"
            smoke = root / "smoke.json"
            smoke_payload = _smoke()
            smoke_payload["secret_value_access_performed"] = True
            write_json_file(verification, _verification())
            write_json_file(smoke, smoke_payload)

            report = generate_phase17_admin_alert_closeout(
                verification_path=verification,
                smoke_report_path=smoke,
                date_kst="2026-07-25",
                output_dir=root / "output",
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("secret_value_access_detected", report["issues"])


def _verification() -> dict[str, str | int | bool]:
    return {
        "schema_version": "phase17_admin_alert_verification.v2",
        "status": "PASS",
        "public_principal_count": 0,
        "run_invoker_exact_match": True,
        "runtime_service_account_matches": True,
        "concurrency_matches": True,
        "max_instances_matches": True,
        "secret_refs_exact_match": True,
        "push_subscription_present": True,
        "subscription_name_matches": True,
        "subscription_topic_matches": True,
        "push_endpoint_matches": True,
        "push_oidc_service_account_matches": True,
        "push_oidc_audience_matches": True,
        "subscription_never_expires": True,
        "notification_channel_count": 1,
        "channel_topic_matches": True,
        "alert_policy_count": 5,
        "enabled_alert_policy_count": 5,
        "notification_channel_bound_count": 5,
        "policy_channel_exact_match_count": 5,
        "topic_publisher_binding_matches": True,
        "push_token_creator_binding_matches": True,
        "gcs_idempotency_binding_matches": True,
        "bot_secret_accessor_binding_matches": True,
        "admin_chat_secret_accessor_binding_matches": True,
        "raw_resource_payload_persisted": False,
        "secret_value_access_performed": False,
        "telegram_api_call_performed": False,
    }


def _smoke() -> dict[str, str | int | bool]:
    return {
        "schema_version": "phase17_admin_alert_smoke_report.v1",
        "status": "PASS",
        "date_kst": "2026-07-25",
        "notification_key_digest": "a" * 64,
        "private_admin_alert_sent": True,
        "sent_event_count": 1,
        "duplicate_alert_blocked": True,
        "duplicate_event_count": 1,
        "telegram_api_call_count": 1,
        "raw_payload_persisted": False,
        "secret_value_access_performed": False,
    }


if __name__ == "__main__":
    unittest.main()
