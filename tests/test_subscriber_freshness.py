from __future__ import annotations

from datetime import date
import json
import unittest

from market_briefing.subscriber_core_app import VerifiedRelease
from market_briefing.subscriber_freshness import (
    FreshnessPolicy,
    SubscriberPublicationFreshnessMonitor,
)


EVALUATED = date(2026, 8, 3)


def release(kind: str, issue_date: date, public_version_id: str) -> VerifiedRelease:
    return VerifiedRelease(
        issue_id=f"{kind}-{issue_date.isoformat()}",
        public_version_id=public_version_id,
        issue_date=issue_date,
        state="PUBLISHED",
        title="internal title",
        date_label=issue_date.isoformat(),
        summary="internal summary",
        cover="",
        disclosure="internal disclosure",
        html_checksum="a" * 64,
        pdf_checksum="b" * 64,
    )


class Reader:
    def __init__(self, releases=(), error: Exception | None = None) -> None:
        self.releases = tuple(releases)
        self.error = error
        self.calls: list[tuple[date, int]] = []

    def recent(self, now: date, limit: int):
        self.calls.append((now, limit))
        if self.error is not None:
            raise self.error
        return self.releases


class SubscriberFreshnessTests(unittest.TestCase):
    def monitor(self, reader: Reader, policy: FreshnessPolicy | None = None):
        return SubscriberPublicationFreshnessMonitor(
            reader=reader,
            clock=lambda: EVALUATED,
            policy=policy or FreshnessPolicy(),
        )

    def test_fresh_weekly_and_monthly_releases_produce_fresh_report(self):
        reader = Reader(
            (
                release("weekly", date(2026, 7, 28), "weekly-internal"),
                release("monthly", date(2026, 7, 1), "monthly-internal"),
            )
        )

        report = self.monitor(reader).evaluate()

        self.assertEqual(report.status, "fresh")
        self.assertEqual(
            [(check.briefing_type, check.status) for check in report.checks],
            [("weekly", "fresh"), ("monthly", "fresh")],
        )
        self.assertEqual(reader.calls, [(EVALUATED, 100)])

    def test_age_boundaries_are_inclusive_for_weekly_and_monthly(self):
        reader = Reader(
            (
                release("weekly", date(2026, 7, 20), "weekly-internal"),
                release("monthly", date(2026, 6, 19), "monthly-internal"),
            )
        )

        report = self.monitor(reader).evaluate()

        self.assertEqual([check.status for check in report.checks], ["fresh", "fresh"])

    def test_missing_and_future_releases_require_attention(self):
        reader = Reader((release("weekly", date(2026, 8, 4), "weekly-internal"),))

        report = self.monitor(reader).evaluate()

        self.assertEqual(report.status, "attention_required")
        self.assertEqual(
            [(check.briefing_type, check.status) for check in report.checks],
            [("weekly", "future"), ("monthly", "missing")],
        )

    def test_dependency_error_is_bounded_and_redacted(self):
        reader = Reader(error=ValueError("Authorization: Bearer secret title=private"))

        report = self.monitor(reader).evaluate()
        encoded = json.dumps(report.model_dump(mode="json"), ensure_ascii=True)

        self.assertEqual(report.status, "attention_required")
        self.assertEqual([check.status for check in report.checks], ["dependency_error", "dependency_error"])
        self.assertNotIn("secret", encoded)
        self.assertNotIn("private", encoded)
        self.assertNotIn("public_version_id", encoded)

    def test_digest_and_incident_are_deterministic_and_safe(self):
        releases = (
            release("weekly", date(2026, 7, 28), "raw-weekly-id"),
            release("monthly", date(2026, 7, 1), "raw-monthly-id"),
        )
        first = self.monitor(Reader(releases)).evaluate()
        second = self.monitor(Reader(releases)).evaluate()

        self.assertEqual(first.event_digest, second.event_digest)
        incident = first.to_incident()
        self.assertEqual(incident.event_type, "subscriber_publication_freshness")
        self.assertEqual(incident.severity, "INFO")
        self.assertEqual(incident.event_digest, first.event_digest)
        self.assertNotIn("raw-weekly-id", repr(incident))
        self.assertNotIn("internal summary", repr(incident))


if __name__ == "__main__":
    unittest.main()
