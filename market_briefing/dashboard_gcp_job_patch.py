from __future__ import annotations

from copy import deepcopy

from .dashboard_operation_errors import DashboardOperationExecutionError
from .dashboard_operation_models import DashboardOperationTarget
from .json_types import JsonObject, JsonValue


_MANAGED_ENV_NAMES = {
    "LLM_MODE",
    "LLM_RUN_CALL_BUDGET",
    "LLM_MAX_RETRIES",
    "TELEGRAM_MODE",
}


def build_job_profile_patch(
    job_payload: JsonObject,
    target: DashboardOperationTarget,
) -> JsonObject:
    name = _string(job_payload.get("name"))
    etag = _required_etag(job_payload.get("etag"))
    container = deepcopy(_first_container(job_payload))
    preserved_env = [
        deepcopy(item)
        for item in _object_items(container.get("env"))
        if _string_or_empty(item.get("name")) not in _MANAGED_ENV_NAMES
    ]
    container["env"] = [*preserved_env, *_managed_env(target)]
    args = [
        item
        for item in _string_items(container.get("args"))
        if item != "--confirm-live-send"
    ]
    if target.telegram_mode == "live":
        args.append("--confirm-live-send")
    container["args"] = args
    return {
        "name": name,
        "etag": etag,
        "template": {
            "template": {
                "containers": [container],
            }
        },
    }


def base_job_args(job_payload: JsonObject) -> list[str]:
    return _string_items(_first_container(job_payload).get("args"))


def _managed_env(target: DashboardOperationTarget) -> list[JsonObject]:
    if (
        target.llm_mode is None
        or target.llm_run_call_budget is None
        or target.llm_max_retries is None
        or target.telegram_mode is None
    ):
        raise DashboardOperationExecutionError("profile_target_incomplete")
    return [
        {"name": "LLM_MODE", "value": target.llm_mode},
        {
            "name": "LLM_RUN_CALL_BUDGET",
            "value": str(target.llm_run_call_budget),
        },
        {"name": "LLM_MAX_RETRIES", "value": str(target.llm_max_retries)},
        {"name": "TELEGRAM_MODE", "value": target.telegram_mode},
    ]


def _first_container(job_payload: JsonObject) -> JsonObject:
    template = _object(job_payload.get("template"))
    execution = _object(template.get("template"))
    containers = _object_items(execution.get("containers"))
    if not containers:
        raise DashboardOperationExecutionError("job_container_missing")
    return containers[0]


def _object(value: JsonValue | None) -> JsonObject:
    match value:  # noqa: MATCH_OK
        case dict() as result:
            return result
        case _:
            raise DashboardOperationExecutionError("job_contract_invalid")


def _object_items(value: JsonValue | None) -> list[JsonObject]:
    match value:  # noqa: MATCH_OK
        case list() as items:
            return [item for item in items if isinstance(item, dict)]
        case None:
            return []
        case _:
            raise DashboardOperationExecutionError("job_contract_invalid")


def _string_items(value: JsonValue | None) -> list[str]:
    match value:  # noqa: MATCH_OK
        case list() as items:
            if not all(isinstance(item, str) for item in items):
                raise DashboardOperationExecutionError(
                    "job_contract_invalid"
                )
            return list(items)
        case None:
            return []
        case _:
            raise DashboardOperationExecutionError("job_contract_invalid")


def _string(value: JsonValue | None) -> str:
    match value:  # noqa: MATCH_OK
        case str() as result if result:
            return result
        case _:
            raise DashboardOperationExecutionError("job_contract_invalid")


def _string_or_empty(value: JsonValue | None) -> str:
    return value if isinstance(value, str) else ""


def _required_etag(value: JsonValue | None) -> str:
    match value:  # noqa: MATCH_OK
        case str() as result if result:
            return result
        case _:
            raise DashboardOperationExecutionError("job_etag_missing")
