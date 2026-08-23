from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import os
import logging

from google.api_core.exceptions import GoogleAPICallError
from google.auth.exceptions import GoogleAuthError
import uvicorn
from fastapi import FastAPI

from .subscriber_core_app import SubscriberCoreServices, create_subscriber_core_app
from .subscriber_core_client import SubscriberCoreHttpClient
from .durable_idempotency import GcsIdempotencyStore
from .subscriber_firestore import FirestoreSubscriberStateStore
from .subscriber_firestore_rate_limit import FirestoreSubscriberRateLimiter
from .subscriber_web_app import SubscriberWebServices, create_subscriber_web_app
from .subscriber_runtime_adapters import (
    FirestoreSubscriberPublicationStorage,
    FirestoreSubscriberReadState,
    GcsSubscriberActivityReader,
    GcsSubscriberPublicationReader,
    GoogleIdTokenProvider,
    GoogleServiceIdentityVerifier,
    RequestsCoreHttpTransport,
    SecretManagerTokenKeyRing,
)
from .subscriber_readiness import ReadinessSnapshot, healthy_readiness, not_ready_readiness
from .subscriber_freshness import SubscriberFreshnessReport, SubscriberPublicationFreshnessMonitor
from .subscriber_freshness_scheduled import SubscriberFreshnessScheduledRunner


_KST = timezone(timedelta(hours=9), "Asia/Seoul")
_LOGGER = logging.getLogger(__name__)


def _now_kst() -> datetime:
    return datetime.now(_KST)


@dataclass(frozen=True, slots=True)
class SubscriberDependencyReadiness:
    checks: tuple[tuple[str, Callable[[], object]], ...]

    def __call__(self) -> ReadinessSnapshot:
        failed: list[str] = []
        for name, check in self.checks:
            try:
                check()
            except (GoogleAPICallError, GoogleAuthError, OSError, RuntimeError, ValueError) as exc:
                failed.append(name)
                _LOGGER.warning(
                    "subscriber_dependency_readiness_failed check=%s exception=%s",
                    name,
                    type(exc).__name__,
                )
        return healthy_readiness() if not failed else not_ready_readiness(*failed)


@dataclass(frozen=True, slots=True)
class SubscriberRuntimeConfig:
    project_id: str
    region: str
    firestore_database: str
    artifact_bucket: str
    artifact_prefix: str
    audit_bucket: str
    public_host: str
    app_host: str
    core_base_url: str
    core_audience: str
    web_service_account: str
    core_service_account: str
    dashboard_service_account: str
    invite_current_secret: str
    invite_previous_secret: str
    session_current_secret: str
    session_previous_secret: str
    scheduler_service_account: str | None
    freshness_idempotency_bucket: str | None
    freshness_idempotency_prefix: str

    @classmethod
    def from_environment(cls) -> "SubscriberRuntimeConfig":
        values = {
            "project_id": _required("GCP_PROJECT_ID"),
            "region": _required("GCP_REGION", default="asia-northeast3"),
            "firestore_database": _required("FIRESTORE_DATABASE", default="(default)"),
            "artifact_bucket": _required("SUBSCRIBER_ARTIFACT_BUCKET"),
            "artifact_prefix": _required("SUBSCRIBER_ARTIFACT_PREFIX", default="publications"),
            "audit_bucket": _required("SUBSCRIBER_AUDIT_BUCKET"),
            "public_host": _required("SUBSCRIBER_PUBLIC_HOST"),
            "app_host": _required("SUBSCRIBER_APP_HOST"),
            "core_base_url": _required("SUBSCRIBER_CORE_BASE_URL"),
            "core_audience": _required("SUBSCRIBER_CORE_AUDIENCE"),
            "web_service_account": _required("SUBSCRIBER_WEB_SERVICE_ACCOUNT"),
            "core_service_account": _required("SUBSCRIBER_CORE_SERVICE_ACCOUNT"),
            "dashboard_service_account": _required("DASHBOARD_SERVICE_ACCOUNT"),
            "invite_current_secret": _required("SUBSCRIBER_INVITE_HMAC_CURRENT_SECRET"),
            "invite_previous_secret": _required("SUBSCRIBER_INVITE_HMAC_PREVIOUS_SECRET"),
            "session_current_secret": _required("SUBSCRIBER_SESSION_HMAC_CURRENT_SECRET"),
            "session_previous_secret": _required("SUBSCRIBER_SESSION_HMAC_PREVIOUS_SECRET"),
            "scheduler_service_account": _optional("SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT"),
            "freshness_idempotency_bucket": _optional("SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET"),
            "freshness_idempotency_prefix": _optional("SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX") or "subscriber_freshness_idempotency",
        }
        return cls(**values)


def _build_freshness_scheduler(
    config: SubscriberRuntimeConfig,
    monitor: Callable[[], SubscriberFreshnessReport],
) -> SubscriberFreshnessScheduledRunner | None:
    if not config.scheduler_service_account or not config.freshness_idempotency_bucket:
        return None
    return SubscriberFreshnessScheduledRunner(
        monitor=monitor,
        idempotency_store=GcsIdempotencyStore(
            bucket=config.freshness_idempotency_bucket,
            prefix=config.freshness_idempotency_prefix,
        ),
    )


def create_default_subscriber_core_app() -> FastAPI:
    config = SubscriberRuntimeConfig.from_environment()
    state = FirestoreSubscriberStateStore.from_default_credentials(
        project_id=config.project_id,
        database=config.firestore_database,
    )
    publication_storage = FirestoreSubscriberPublicationStorage.from_default_credentials(
        project_id=config.project_id,
        database=config.firestore_database,
    )
    publication = GcsSubscriberPublicationReader.from_default_credentials(
        bucket_name=config.artifact_bucket,
        project_id=config.project_id,
        root_prefix=config.artifact_prefix,
    )
    audit = _gcs_audit(config)
    activity = GcsSubscriberActivityReader.from_default_credentials(
        bucket_name=config.audit_bucket,
        project_id=config.project_id,
    )
    read_state = FirestoreSubscriberReadState.from_default_credentials(
        project_id=config.project_id,
        database=config.firestore_database,
    )
    invite_keys = SecretManagerTokenKeyRing(
        project_id=config.project_id,
        current_name=config.invite_current_secret,
        previous_name=config.invite_previous_secret,
    )
    session_keys = SecretManagerTokenKeyRing(
        project_id=config.project_id,
        current_name=config.session_current_secret,
        previous_name=config.session_previous_secret,
    )
    caller_verifier = GoogleServiceIdentityVerifier(
        audience=config.core_audience,
        dashboard_accounts=frozenset({config.dashboard_service_account}),
        web_accounts=frozenset({config.web_service_account}),
        scheduler_accounts=(
            frozenset({config.scheduler_service_account})
            if config.scheduler_service_account
            else frozenset()
        ),
    )
    limiter = FirestoreSubscriberRateLimiter.from_default_credentials(
        project_id=config.project_id,
        database=config.firestore_database,
    )
    readiness = SubscriberDependencyReadiness(
        checks=(
            ("firestore", lambda: state.get_subscriber("readiness-probe")),
            ("publication", lambda: publication.recent(_now_kst().date(), 1)),
            (
                "secret_manager",
                lambda: (invite_keys.current(), session_keys.current()),
            ),
        )
    )
    freshness_monitor = SubscriberPublicationFreshnessMonitor(
        reader=publication,
        clock=lambda: _now_kst().date(),
    )
    freshness_scheduler = _build_freshness_scheduler(config, freshness_monitor.evaluate)
    services = SubscriberCoreServices(
        state=state,
        publication=publication,
        audit=audit,
        activity=activity,
        read_state=read_state,
        token_keys=invite_keys,
        session_token_keys=session_keys,
        caller_verifier=caller_verifier,
        lifecycle_outcomes=state,
        rate_limiter=limiter,
        app_env="cloud",
        expected_audience=config.core_audience,
        dashboard_service_accounts=frozenset({config.dashboard_service_account}),
        web_service_accounts=frozenset({config.web_service_account}),
        scheduler_service_accounts=(
            frozenset({config.scheduler_service_account})
            if config.scheduler_service_account
            else frozenset()
        ),
        clock=_now_kst,
        readiness=readiness,
        freshness_monitor=freshness_monitor.evaluate,
        freshness_scheduler=freshness_scheduler.run if freshness_scheduler else None,
    )
    return create_subscriber_core_app(services)


def create_default_subscriber_web_app() -> FastAPI:
    config = SubscriberRuntimeConfig.from_environment()
    core = SubscriberCoreHttpClient(
        base_url=config.core_base_url,
        audience=config.core_audience,
        token_provider=GoogleIdTokenProvider(),
        transport=RequestsCoreHttpTransport(),
    )
    return create_subscriber_web_app(
        SubscriberWebServices(
            core=core,
            public_host=config.public_host,
            app_host=config.app_host,
            readiness=core.check_readiness,
        )
    )


@lru_cache(maxsize=1)
def _gcs_audit(config: SubscriberRuntimeConfig):
    from .subscriber_audit_storage import GcsSubscriberAuditStore

    return GcsSubscriberAuditStore.from_default_credentials(
        config.audit_bucket,
        project_id=config.project_id,
    )


def _required(name: str, *, default: str | None = None) -> str:
    value = os.environ.get(name, default or "").strip()
    if not value:
        raise RuntimeError(f"missing_subscriber_runtime_config:{name}")
    return value


def _optional(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def main() -> None:
    role = os.environ.get("SUBSCRIBER_SERVICE_ROLE", "").strip().lower()
    if role == "web":
        app = create_default_subscriber_web_app
    elif role == "core":
        app = create_default_subscriber_core_app
    elif role == "smoke-web":
        from .subscriber_web_container_smoke import APP_HOST, PUBLIC_HOST, FakeCoreClient, SmokeCounters

        counters = SmokeCounters()
        app = lambda: create_subscriber_web_app(SubscriberWebServices(core=FakeCoreClient(counters), public_host=PUBLIC_HOST, app_host=APP_HOST))
    elif role == "smoke-core":
        from .subscriber_web_container_smoke import _core_services

        app = lambda: create_subscriber_core_app(_core_services())
    else:
        raise RuntimeError("invalid_subscriber_service_role")
    uvicorn.run(app, factory=True, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")), server_header=False)


if __name__ == "__main__":
    main()
