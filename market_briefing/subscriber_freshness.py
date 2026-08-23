from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
import hashlib
import json
from typing import Final, Literal, assert_never

from google.api_core.exceptions import GoogleAPICallError
from pydantic import BaseModel, ConfigDict

from .subscriber_core_app import SubscriberPublicationReader, VerifiedRelease


BriefingType = Literal["weekly", "monthly"]
FreshnessStatus = Literal[
    "fresh", "stale", "missing", "future", "dependency_error"
]
AggregateFreshnessStatus = Literal["fresh", "attention_required"]
IncidentSeverity = Literal["INFO", "WARNING"]
_MAX_RELEASE_LOOKUP: Final = 100


@dataclass(frozen=True, slots=True)
class FreshnessPolicy:
    weekly_max_age_days: int = 14
    monthly_max_age_days: int = 45

    def max_age_days(self, briefing_type: BriefingType) -> int:
        match briefing_type:
            case "weekly":
                return self.weekly_max_age_days
            case "monthly":
                return self.monthly_max_age_days
            case unreachable:
                assert_never(unreachable)


class FreshnessCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    briefing_type: BriefingType
    status: FreshnessStatus
    evaluated_date: date
    max_age_days: int
    latest_issue_date: date | None = None
    age_days: int | None = None
    release_count: int = 0


class SubscriberFreshnessIncident(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["subscriber_freshness_incident.v1"] = (
        "subscriber_freshness_incident.v1"
    )
    event_type: Literal["subscriber_publication_freshness"] = (
        "subscriber_publication_freshness"
    )
    severity: IncidentSeverity
    status: AggregateFreshnessStatus
    affected_briefing_types: tuple[BriefingType, ...]
    reason: Literal["none", "freshness_attention"]
    event_digest: str


class SubscriberFreshnessReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["subscriber_publication_freshness.v1"] = (
        "subscriber_publication_freshness.v1"
    )
    evaluated_date: date
    status: AggregateFreshnessStatus
    checks: tuple[FreshnessCheck, FreshnessCheck]
    event_digest: str

    def to_incident(self) -> SubscriberFreshnessIncident:
        affected = tuple(
            check.briefing_type
            for check in self.checks
            if check.status != "fresh"
        )
        return SubscriberFreshnessIncident(
            severity="INFO" if self.status == "fresh" else "WARNING",
            status=self.status,
            affected_briefing_types=affected,
            reason="none" if self.status == "fresh" else "freshness_attention",
            event_digest=self.event_digest,
        )


@dataclass(frozen=True, slots=True)
class SubscriberPublicationFreshnessMonitor:
    reader: SubscriberPublicationReader
    clock: Callable[[], date]
    policy: FreshnessPolicy = FreshnessPolicy()

    def evaluate(self) -> SubscriberFreshnessReport:
        evaluated_date = self.clock()
        try:
            releases = self.reader.recent(evaluated_date, _MAX_RELEASE_LOOKUP)
        except (GoogleAPICallError, OSError, RuntimeError, ValueError):
            checks = tuple(
                self._dependency_error(kind, evaluated_date)
                for kind in ("weekly", "monthly")
            )
        else:
            checks = tuple(
                self._evaluate_kind(kind, evaluated_date, releases)
                for kind in ("weekly", "monthly")
            )
        typed_checks: tuple[FreshnessCheck, FreshnessCheck] = (checks[0], checks[1])
        status: AggregateFreshnessStatus = (
            "fresh"
            if all(check.status == "fresh" for check in typed_checks)
            else "attention_required"
        )
        payload = {
            "schema_version": "subscriber_publication_freshness.v1",
            "evaluated_date": evaluated_date.isoformat(),
            "status": status,
            "checks": [check.model_dump(mode="json") for check in typed_checks],
        }
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
                "utf-8"
            )
        ).hexdigest()
        return SubscriberFreshnessReport(
            evaluated_date=evaluated_date,
            status=status,
            checks=typed_checks,
            event_digest=digest,
        )

    def _evaluate_kind(
        self,
        briefing_type: BriefingType,
        evaluated_date: date,
        releases: tuple[VerifiedRelease, ...],
    ) -> FreshnessCheck:
        candidates = tuple(
            release
            for release in releases
            if release.state == "PUBLISHED"
            and release.issue_id.startswith(f"{briefing_type}-")
        )
        max_age_days = self.policy.max_age_days(briefing_type)
        if not candidates:
            return FreshnessCheck(
                briefing_type=briefing_type,
                status="missing",
                evaluated_date=evaluated_date,
                max_age_days=max_age_days,
            )
        latest_issue_date = max(release.issue_date for release in candidates)
        age_days = (evaluated_date - latest_issue_date).days
        if age_days < 0:
            status: FreshnessStatus = "future"
        elif age_days <= max_age_days:
            status = "fresh"
        else:
            status = "stale"
        return FreshnessCheck(
            briefing_type=briefing_type,
            status=status,
            evaluated_date=evaluated_date,
            max_age_days=max_age_days,
            latest_issue_date=latest_issue_date,
            age_days=age_days,
            release_count=len(candidates),
        )

    def _dependency_error(
        self, briefing_type: BriefingType, evaluated_date: date
    ) -> FreshnessCheck:
        return FreshnessCheck(
            briefing_type=briefing_type,
            status="dependency_error",
            evaluated_date=evaluated_date,
            max_age_days=self.policy.max_age_days(briefing_type),
        )
