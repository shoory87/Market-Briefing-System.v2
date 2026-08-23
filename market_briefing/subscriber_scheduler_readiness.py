from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict


_EXPECTED_PROJECT: Final = "marketsignalnote-v2"
_EXPECTED_REGION: Final = "asia-northeast3"
_EXPECTED_JOB_NAME: Final = "scheduler-subscriber-freshness"
_EXPECTED_SCHEDULE: Final = "5 8 * * 1-5"
_EXPECTED_TIME_ZONE: Final = "Asia/Seoul"
_EXPECTED_ROUTE: Final = "/core/ops/publication-freshness/scheduled"
_EXPECTED_SCHEDULE_KEY: Final = "both"
_EXPECTED_GCS_PREFIX: Final = "subscriber_freshness_idempotency"
_ALLOWED_CHANNELS: Final = frozenset({"webpage", "pdf", "telegram"})
_NEXT_APPROVAL_GATE: Final = (
    "Cloud Scheduler job creation",
    "subscriber-core roles/run.invoker binding",
    "dedicated GCS freshness prefix and IAM condition",
    "any Pub/Sub publication or outbound send",
)

ReadinessStatus = Literal["PASS", "BLOCK"]
FailureCategory = Literal[
    "project_mismatch",
    "region_mismatch",
    "job_name_invalid",
    "schedule_invalid",
    "time_zone_invalid",
    "target_route_invalid",
    "schedule_key_invalid",
    "oidc_audience_missing",
    "scheduler_identity_missing",
    "raw_identity_ref",
    "deadline_out_of_bounds",
    "retry_limit_out_of_bounds",
    "gcs_prefix_invalid",
    "admin_alert_topic_reuse",
    "pubsub_publish_enabled",
    "external_delivery_enabled",
    "api_call_enabled",
    "pilot_subject_missing",
    "pilot_owner_missing",
    "rollback_owner_missing",
    "pilot_expiry_missing",
    "pilot_expiry_timezone_missing",
    "pilot_expired",
    "allowed_channels_invalid",
]
ObservedValue = str | int | bool


class SchedulerReadinessPlan(BaseModel):
    """Production-shaped scheduler proposal with no executable side effects."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    project_id: str
    region: str
    job_name: str
    schedule: str
    time_zone: str
    deadline_seconds: int
    retry_max_attempts: int
    target_route: str
    schedule_key: str
    oidc_audience_ref: str
    scheduler_identity_ref: str
    gcs_idempotency_prefix: str
    reuse_admin_alert_topic: bool
    pubsub_publish_enabled: bool
    external_delivery: str
    api_call_performed: bool
    pilot_subject: str | None
    pilot_owner: str | None
    rollback_owner: str | None
    pilot_expires_at: datetime | None
    allowed_channels: tuple[str, ...]

    def evaluate(self, now: datetime) -> SchedulerReadinessValidation:
        """Return stable redacted categories for every unsafe boundary."""
        failures: list[FailureCategory] = []
        if self.project_id != _EXPECTED_PROJECT:
            failures.append("project_mismatch")
        if self.region != _EXPECTED_REGION:
            failures.append("region_mismatch")
        if self.job_name != _EXPECTED_JOB_NAME:
            failures.append("job_name_invalid")
        if self.schedule != _EXPECTED_SCHEDULE:
            failures.append("schedule_invalid")
        if self.time_zone != _EXPECTED_TIME_ZONE:
            failures.append("time_zone_invalid")
        if self.target_route != _EXPECTED_ROUTE:
            failures.append("target_route_invalid")
        if self.schedule_key != _EXPECTED_SCHEDULE_KEY:
            failures.append("schedule_key_invalid")
        if not self.oidc_audience_ref:
            failures.append("oidc_audience_missing")
        if not self.scheduler_identity_ref:
            failures.append("scheduler_identity_missing")
        if _looks_like_secret_or_email(self.oidc_audience_ref) or _looks_like_secret_or_email(
            self.scheduler_identity_ref
        ):
            failures.append("raw_identity_ref")
        if not 1 <= self.deadline_seconds <= 180:
            failures.append("deadline_out_of_bounds")
        if not 0 <= self.retry_max_attempts <= 5:
            failures.append("retry_limit_out_of_bounds")
        if self.gcs_idempotency_prefix != _EXPECTED_GCS_PREFIX or self.gcs_idempotency_prefix.startswith(
            "telegram_idempotency"
        ):
            failures.append("gcs_prefix_invalid")
        if self.reuse_admin_alert_topic:
            failures.append("admin_alert_topic_reuse")
        if self.pubsub_publish_enabled:
            failures.append("pubsub_publish_enabled")
        if self.external_delivery != "disabled":
            failures.append("external_delivery_enabled")
        if self.api_call_performed:
            failures.append("api_call_enabled")
        if not self.pilot_subject or not self.pilot_subject.strip():
            failures.append("pilot_subject_missing")
        if not self.pilot_owner or not self.pilot_owner.strip():
            failures.append("pilot_owner_missing")
        if not self.rollback_owner or not self.rollback_owner.strip():
            failures.append("rollback_owner_missing")
        if self.pilot_expires_at is None:
            failures.append("pilot_expiry_missing")
        elif self.pilot_expires_at.tzinfo is None or self.pilot_expires_at.utcoffset() is None:
            failures.append("pilot_expiry_timezone_missing")
        elif self.pilot_expires_at <= now:
            failures.append("pilot_expired")
        if not self.allowed_channels or not _ALLOWED_CHANNELS.issuperset(self.allowed_channels):
            failures.append("allowed_channels_invalid")
        return SchedulerReadinessValidation(
            status="PASS" if not failures else "BLOCK",
            failure_categories=tuple(failures),
        )


class SchedulerReadinessValidation(BaseModel):
    """Typed, secret-free result of readiness evaluation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: ReadinessStatus
    failure_categories: tuple[FailureCategory, ...] = ()


class SchedulerReadinessPlanSummary(BaseModel):
    """Safe proposal summary; raw invalid input is never copied here."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    project_id: Literal["marketsignalnote-v2"] = _EXPECTED_PROJECT
    region: Literal["asia-northeast3"] = _EXPECTED_REGION
    job_name: Literal["scheduler-subscriber-freshness"] = _EXPECTED_JOB_NAME
    schedule: Literal["5 8 * * 1-5"] = _EXPECTED_SCHEDULE
    time_zone: Literal["Asia/Seoul"] = _EXPECTED_TIME_ZONE
    deadline_seconds: Literal[180] = 180
    retry_max_attempts: Literal[3] = 3
    target_route: Literal["/core/ops/publication-freshness/scheduled"] = _EXPECTED_ROUTE
    schedule_key: Literal["both"] = _EXPECTED_SCHEDULE_KEY
    oidc_audience_ref_redacted: Literal[True] = True
    scheduler_identity_ref_redacted: Literal[True] = True
    gcs_prefix: Literal["subscriber_freshness_idempotency"] = _EXPECTED_GCS_PREFIX
    admin_alert_topic_reused: Literal[False] = False
    pubsub_publish_enabled: Literal[False] = False
    external_delivery: Literal["disabled"] = "disabled"
    api_call_performed: Literal[False] = False
    pilot_subject_present: bool
    pilot_owner_present: bool
    rollback_owner_present: bool
    pilot_expiry_present: bool
    allowed_channels_valid: bool


class SchedulerReadinessObserved(BaseModel):
    """Bounded read-only inventory fields carried into the evidence artifact."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    scheduler_job_count: int = 0
    enabled_scheduler_job_count: int = 0
    subscriber_core_target_count: int = 0
    pubsub_topic_count: int = 0
    pubsub_subscription_count: int = 0
    subscriber_freshness_topic_present: bool = False
    scheduler_invoker_present: bool = False
    monitoring_policy_count: int = 0
    enabled_monitoring_policy_count: int = 0
    notification_channel_listing: Literal["PASS", "validation_gap"] = "validation_gap"

    @classmethod
    def from_mapping(cls, values: Mapping[str, ObservedValue]) -> Self:
        """Select only bounded, non-sensitive observations from a probe map."""
        return cls(
            scheduler_job_count=_bounded_int(values, "scheduler_job_count"),
            enabled_scheduler_job_count=_bounded_int(values, "enabled_scheduler_job_count"),
            subscriber_core_target_count=_bounded_int(values, "subscriber_core_target_count"),
            pubsub_topic_count=_bounded_int(values, "pubsub_topic_count"),
            pubsub_subscription_count=_bounded_int(values, "pubsub_subscription_count"),
            subscriber_freshness_topic_present=_bounded_bool(
                values, "subscriber_freshness_topic_present"
            ),
            scheduler_invoker_present=_bounded_bool(values, "scheduler_invoker_present"),
            monitoring_policy_count=_bounded_int(values, "monitoring_policy_count"),
            enabled_monitoring_policy_count=_bounded_int(values, "enabled_monitoring_policy_count"),
            notification_channel_listing=_notification_channel_listing(values),
        )


class SchedulerReadinessVerification(BaseModel):
    """Fixed no-side-effect claims for a local dry-run artifact."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_stage: Literal["stage9b-readiness-20260803"] = "stage9b-readiness-20260803"
    scope: Literal["local_read_only_dry_run"] = "local_read_only_dry_run"
    mutation_performed: Literal[False] = False
    cloud_scheduler_mutation: Literal[False] = False
    iam_mutation: Literal[False] = False
    gcs_production_write: Literal[False] = False
    pubsub_publish_count: Literal[0] = 0
    telegram_api_calls: Literal[0] = 0
    email_api_calls: Literal[0] = 0
    payment_api_calls: Literal[0] = 0
    social_api_calls: Literal[0] = 0


class SchedulerReadinessArtifact(BaseModel):
    """JSON-safe redacted readiness evidence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["subscriber_scheduler_production_readiness.v1"] = (
        "subscriber_scheduler_production_readiness.v1"
    )
    stage: Literal["9D"] = "9D"
    goal_status: ReadinessStatus
    plan: SchedulerReadinessPlanSummary
    validation: SchedulerReadinessValidation
    observed: SchedulerReadinessObserved
    verification: SchedulerReadinessVerification = SchedulerReadinessVerification()
    next_approval_gate: tuple[str, ...] = _NEXT_APPROVAL_GATE


def build_readiness_artifact(
    plan: SchedulerReadinessPlan,
    validation: SchedulerReadinessValidation,
    observed_counts: Mapping[str, ObservedValue],
) -> SchedulerReadinessArtifact:
    """Build evidence while discarding unknown or sensitive probe fields."""
    return SchedulerReadinessArtifact(
        goal_status=validation.status,
        plan=SchedulerReadinessPlanSummary(
            pilot_subject_present=bool(plan.pilot_subject and plan.pilot_subject.strip()),
            pilot_owner_present=bool(plan.pilot_owner and plan.pilot_owner.strip()),
            rollback_owner_present=bool(plan.rollback_owner and plan.rollback_owner.strip()),
            pilot_expiry_present=plan.pilot_expires_at is not None,
            allowed_channels_valid=bool(
                plan.allowed_channels and _ALLOWED_CHANNELS.issuperset(plan.allowed_channels)
            ),
        ),
        validation=validation,
        observed=SchedulerReadinessObserved.from_mapping(observed_counts),
    )


def _looks_like_secret_or_email(value: str) -> bool:
    return "@" in value or value.startswith("eyJ")


def _bounded_int(values: Mapping[str, ObservedValue], key: str) -> int:
    value = values.get(key, 0)
    return max(0, value) if isinstance(value, int) and not isinstance(value, bool) else 0


def _bounded_bool(values: Mapping[str, ObservedValue], key: str) -> bool:
    value = values.get(key, False)
    return value if isinstance(value, bool) else False


def _notification_channel_listing(
    values: Mapping[str, ObservedValue],
) -> Literal["PASS", "validation_gap"]:
    value = values.get("notification_channel_listing", "validation_gap")
    return "PASS" if value == "PASS" else "validation_gap"
