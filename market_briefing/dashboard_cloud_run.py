from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Protocol, Self

from requests import RequestException

from .dashboard_dry_run import DashboardLaunchError, DryRunPlan


_PROJECT_PATTERN = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
_REGION_PATTERN = re.compile(r"[a-z]+-[a-z]+[0-9]")
_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


class _Response(Protocol):
    status_code: int

    def json(self) -> object: ...


class _Session(Protocol):
    def post(self, url: str, *, json: object, timeout: int) -> _Response: ...


class CloudRunDryRunLauncher:
    def __init__(self, session: _Session, project_id: str, region: str) -> None:
        if _PROJECT_PATTERN.fullmatch(project_id) is None:
            raise ValueError("invalid GCP project id")
        if _REGION_PATTERN.fullmatch(region) is None:
            raise ValueError("invalid Cloud Run region")
        self._session = session
        self._project_id = project_id
        self._region = region

    @classmethod
    def from_default_credentials(cls, project_id: str, region: str) -> Self:
        from google.auth import default as default_credentials
        from google.auth.transport.requests import AuthorizedSession

        credentials, _ = default_credentials(scopes=[_CLOUD_PLATFORM_SCOPE])
        return cls(AuthorizedSession(credentials), project_id, region)

    def launch(self, plan: DryRunPlan) -> str:
        if not plan.preserve_due_only or plan.confirm_live_send:
            raise DashboardLaunchError("unsafe_dry_run_plan")
        url = (
            "https://run.googleapis.com/v2/projects/"
            f"{self._project_id}/locations/{self._region}/jobs/"
            f"{plan.cloud_run_job}:run"
        )
        try:
            response = self._session.post(
                url,
                json=_request_body(plan),
                timeout=20,
            )
        except RequestException as exc:
            raise DashboardLaunchError("cloud_run_request_failed") from exc
        if response.status_code < 200 or response.status_code >= 300:
            raise DashboardLaunchError("cloud_run_request_rejected")
        try:
            payload = response.json()
        except ValueError as exc:
            raise DashboardLaunchError("cloud_run_response_invalid") from exc
        if not isinstance(payload, Mapping) or not isinstance(payload.get("name"), str):
            raise DashboardLaunchError("cloud_run_operation_missing")
        return payload["name"]


def _request_body(plan: DryRunPlan) -> dict[str, object]:
    return {
        "overrides": {
            "containerOverrides": [
                {
                    "env": [
                        {"name": "LLM_MODE", "value": plan.llm_mode},
                        {
                            "name": "LLM_RUN_CALL_BUDGET",
                            "value": str(plan.llm_run_call_budget),
                        },
                        {"name": "TELEGRAM_MODE", "value": "dry_run"},
                    ]
                }
            ]
        }
    }
