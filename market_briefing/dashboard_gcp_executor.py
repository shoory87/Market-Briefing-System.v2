from __future__ import annotations

from typing import Self, assert_never

from .dashboard_gcp_job_patch import (
    base_job_args,
    build_job_profile_patch,
)
from .dashboard_gcp_operation_client import (
    GcpOperationClient,
    GcpOperationSession,
)
from .dashboard_operation_errors import DashboardOperationExecutionError
from .dashboard_operation_executor import DashboardOperationExecutionResult
from .dashboard_operation_models import (
    DashboardOperationKind,
    DashboardOperationPlan,
    DashboardOperationTarget,
)
from .dashboard_operations import build_operation_plan
from .dashboard_operation_models import DashboardOperationRequest
from .json_types import JsonObject


_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


class GcpDashboardOperationExecutor:
    def __init__(
        self,
        *,
        session: GcpOperationSession,
        project_id: str,
        region: str,
    ) -> None:
        self._client = GcpOperationClient(
            session=session,
            project_id=project_id,
            region=region,
        )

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

    def execute(
        self,
        plan: DashboardOperationPlan,
    ) -> DashboardOperationExecutionResult:
        match plan.kind:
            case (
                DashboardOperationKind.RUN_SAMPLE
                | DashboardOperationKind.RUN_PROVIDER
                | DashboardOperationKind.RETRY_FAILED
                | DashboardOperationKind.RUN_LIVE_DUE
            ):
                return self._run(plan.kind, plan.targets[0])
            case (
                DashboardOperationKind.PAUSE_SCHEDULER
                | DashboardOperationKind.RESUME_SCHEDULER
            ):
                return self._scheduler(plan.targets[0])
            case DashboardOperationKind.APPLY_SAFE_PROFILE:
                return self._apply_profile(plan)
            case DashboardOperationKind.APPLY_CORE3_LIVE_PROFILE:
                return self._apply_profile_with_recovery(plan)
            case unreachable:
                assert_never(unreachable)

    def _run(
        self,
        kind: DashboardOperationKind,
        target: DashboardOperationTarget,
    ) -> DashboardOperationExecutionResult:
        body = _execution_body(target)
        if (
            kind is DashboardOperationKind.RUN_SAMPLE
            or target.confirm_live_send
        ):
            job = self._read_job(target.briefing_type)
            args = [
                item
                for item in base_job_args(job)
                if item != "--confirm-live-send"
            ]
            if kind is DashboardOperationKind.RUN_SAMPLE:
                args = [item for item in args if item != "--due-only"]
            else:
                args.append("--confirm-live-send")
            body["overrides"]["containerOverrides"][0]["args"] = args
        operation_name = self._client.run_job(
            target.briefing_type,
            body,
        )
        return DashboardOperationExecutionResult(
            operation_name=operation_name
        )

    def _scheduler(
        self,
        target: DashboardOperationTarget,
    ) -> DashboardOperationExecutionResult:
        action = target.scheduler_action
        if action not in {"pause", "resume"}:
            raise DashboardOperationExecutionError(
                "scheduler_action_invalid"
            )
        operation_name = self._client.scheduler_action(
            target.briefing_type,
            action,
        )
        return DashboardOperationExecutionResult(
            operation_name=operation_name
        )

    def _apply_profile(
        self,
        plan: DashboardOperationPlan,
    ) -> DashboardOperationExecutionResult:
        for target in plan.targets:
            self._patch_target(target)
        return DashboardOperationExecutionResult(
            operation_name=f"profile/{plan.kind.value}/{len(plan.targets)}"
        )

    def _apply_profile_with_recovery(
        self,
        plan: DashboardOperationPlan,
    ) -> DashboardOperationExecutionResult:
        try:
            return self._apply_profile(plan)
        except DashboardOperationExecutionError as exc:
            safe_plan = build_operation_plan(
                DashboardOperationRequest(
                    kind=DashboardOperationKind.APPLY_SAFE_PROFILE
                )
            )
            try:
                self._apply_profile(safe_plan)
            except DashboardOperationExecutionError as recovery_exc:
                raise DashboardOperationExecutionError(
                    "profile_update_failed_recovery_failed"
                ) from recovery_exc
            raise DashboardOperationExecutionError(
                "profile_update_failed_recovered"
            ) from exc

    def _patch_target(self, target: DashboardOperationTarget) -> None:
        job = self._read_job(target.briefing_type)
        body = build_job_profile_patch(job, target)
        self._client.patch_job_profile(target.briefing_type, body)

    def _read_job(self, briefing_type: str) -> JsonObject:
        return self._client.read_job(briefing_type)


def _execution_body(target: DashboardOperationTarget) -> JsonObject:
    if (
        target.llm_mode is None
        or target.llm_run_call_budget is None
        or target.llm_max_retries is None
        or target.telegram_mode is None
    ):
        raise DashboardOperationExecutionError(
            "execution_target_incomplete"
        )
    return {
        "overrides": {
            "containerOverrides": [
                {
                    "env": [
                        {"name": "LLM_MODE", "value": target.llm_mode},
                        {
                            "name": "LLM_RUN_CALL_BUDGET",
                            "value": str(target.llm_run_call_budget),
                        },
                        {
                            "name": "LLM_MAX_RETRIES",
                            "value": str(target.llm_max_retries),
                        },
                        {
                            "name": "TELEGRAM_MODE",
                            "value": target.telegram_mode,
                        },
                    ]
                }
            ]
        }
    }
