from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError
from requests import RequestException

from .dashboard_dry_run import BRIEFING_TYPES
from .dashboard_runtime_inventory import (
    DashboardRuntimeSnapshot,
    parse_runtime_state,
)
from .errors import MarketBriefingError
from .json_types import JsonObject


_PROJECT_PATTERN = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
_REGION_PATTERN = re.compile(r"[a-z]+-[a-z]+[0-9]")
_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


class DashboardGcpInventoryError(MarketBriefingError):
    """Raised when the safe GCP runtime inventory cannot be loaded."""


class _Response(Protocol):
    status_code: int

    def json(self) -> JsonObject: ...


class _Session(Protocol):
    def get(self, url: str, *, timeout: int) -> _Response: ...


class _ResourceList(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    jobs: tuple[dict[str, JsonValue], ...] = ()
    next_page_token: str = Field(default="", alias="nextPageToken")


class GcpDashboardRuntimeInventory:
    def __init__(
        self,
        *,
        session: _Session,
        project_id: str,
        region: str,
    ) -> None:
        if _PROJECT_PATTERN.fullmatch(project_id) is None:
            raise DashboardGcpInventoryError("gcp_project_id_invalid")
        if _REGION_PATTERN.fullmatch(region) is None:
            raise DashboardGcpInventoryError("gcp_region_invalid")
        self._session = session
        self._project_id = project_id
        self._region = region

    @classmethod
    def from_default_credentials(
        cls,
        *,
        project_id: str,
        region: str,
    ) -> Self:
        from google.auth import default as default_credentials
        from google.auth.transport.requests import AuthorizedSession

        credentials, _ = default_credentials(scopes=[_CLOUD_PLATFORM_SCOPE])
        return cls(
            session=AuthorizedSession(credentials),
            project_id=project_id,
            region=region,
        )

    def load(self) -> DashboardRuntimeSnapshot:
        jobs = self._load_list(
            self._cloud_run_url(),
            error_category="cloud_run_jobs_list_rejected",
        )
        schedulers = self._load_list(
            self._scheduler_url(),
            error_category="scheduler_jobs_list_rejected",
        )
        job_map = _by_short_name(jobs)
        scheduler_map = _by_short_name(schedulers)
        states = []
        for briefing_type in BRIEFING_TYPES:
            suffix = briefing_type.replace("_", "-")
            job = job_map.get(f"market-briefing-{suffix}")
            scheduler = scheduler_map.get(
                f"scheduler-market-briefing-{suffix}"
            )
            if job is None or scheduler is None:
                raise DashboardGcpInventoryError(
                    "runtime_resource_missing"
                )
            states.append(
                parse_runtime_state(
                    briefing_type=briefing_type,
                    job_payload=job,
                    scheduler_payload=scheduler,
                )
            )
        return DashboardRuntimeSnapshot(
            states=tuple(states),
            has_safety_violation=any(
                state.safety_violation for state in states
            ),
        )

    def _load_list(
        self,
        url: str,
        *,
        error_category: str,
    ) -> tuple[dict[str, JsonValue], ...]:
        try:
            response = self._session.get(url, timeout=20)
        except RequestException as exc:
            raise DashboardGcpInventoryError(
                "runtime_inventory_network_error"
            ) from exc
        if response.status_code < 200 or response.status_code >= 300:
            raise DashboardGcpInventoryError(error_category)
        try:
            payload = _ResourceList.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise DashboardGcpInventoryError(
                "runtime_inventory_response_invalid"
            ) from exc
        if payload.next_page_token:
            raise DashboardGcpInventoryError(
                "runtime_inventory_pagination_unexpected"
            )
        return payload.jobs

    def _cloud_run_url(self) -> str:
        return (
            "https://run.googleapis.com/v2/projects/"
            f"{self._project_id}/locations/{self._region}/jobs?pageSize=100"
        )

    def _scheduler_url(self) -> str:
        return (
            "https://cloudscheduler.googleapis.com/v1/projects/"
            f"{self._project_id}/locations/{self._region}/jobs?pageSize=100"
        )


def _by_short_name(
    resources: tuple[dict[str, JsonValue], ...],
) -> dict[str, Mapping[str, JsonValue]]:
    result: dict[str, Mapping[str, JsonValue]] = {}
    for resource in resources:
        name = resource.get("name")
        if isinstance(name, str) and name:
            result[name.rsplit("/", 1)[-1]] = resource
    return result
