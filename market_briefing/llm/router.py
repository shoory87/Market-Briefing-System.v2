from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from market_briefing.config import RuntimeConfig
from market_briefing.routing import ModelRouting

from .base import (
    LlmClient,
    LlmError,
    LlmRequest,
    LlmResponse,
    build_llm_network_error,
    is_llm_network_exception,
)
from .gemini import GeminiClient
from .github_models import GitHubModelsClient
from .safe_metadata import artifact_trace_fields, expiring_retry_after_seconds, int_or_none


@dataclass(frozen=True)
class LlmRouteSelection:
    step: str
    provider: str
    model_id: str
    credential_env: str
    credential_status: str

    def as_dict(self) -> dict[str, str]:
        return {
            "step": self.step,
            "provider": self.provider,
            "model_id": self.model_id,
            "credential_env": self.credential_env,
            "credential_status": self.credential_status,
        }

    @property
    def provider_cooldown_key(self) -> str:
        return f"provider:{self.provider}:{self.model_id}:{self.credential_env}"

    @property
    def step_cooldown_key(self) -> str:
        return f"step:{self.step}:{self.provider}:{self.model_id}:{self.credential_env}"


class LlmRouter:
    def __init__(
        self,
        runtime: RuntimeConfig,
        routing: ModelRouting,
        *,
        cooldowns: dict[str, dict[str, Any]] | None = None,
    ):
        self.runtime = runtime
        self.routing = routing
        self.trace: list[dict[str, object]] = []
        self.cooldowns = cooldowns if cooldowns is not None else {}

    def select(self, briefing_type: str, step: str = "primary") -> LlmRouteSelection:
        resolved = self.routing.resolve_route(briefing_type, self.runtime)
        if step not in resolved:
            raise LlmError(f"No LLM route step={step} for briefing_type={briefing_type}")
        item = resolved[step]
        return LlmRouteSelection(
            step=step,
            provider=item["provider"],
            model_id=item["model_id"],
            credential_env=item["credential_env"],
            credential_status=item["credential_status"],
        )

    def client_for(self, selection: LlmRouteSelection) -> LlmClient:
        credential = self.runtime.value(selection.credential_env)
        if selection.provider == "github_models_gpt":
            return GitHubModelsClient(
                credential,
                timeout_seconds=self.runtime.llm_timeout_seconds,
            )
        if selection.provider == "gemini":
            return GeminiClient(
                credential,
                timeout_seconds=self.runtime.llm_timeout_seconds,
            )
        raise LlmError(f"Unsupported LLM provider: {selection.provider}")

    def generate(
        self,
        briefing_type: str,
        prompt: str,
        *,
        step: str = "primary",
        artifact_stage: str = "",
        system_prompt: str = "",
        response_json_schema: dict | None = None,
        max_tokens: int = 1200,
    ) -> LlmResponse:
        selection = self.select(briefing_type, step)
        if selection.credential_status != "present":
            exc = LlmError(
                f"{selection.credential_env} is missing",
                error_category="missing_credential",
            )
            self._append_error_trace(briefing_type, selection, exc, artifact_stage)
            raise exc
        cooldown = self._active_cooldown(selection)
        if cooldown:
            exc = LlmError(
                "LLM route skipped due to provider cooldown",
                error_category="provider_cooldown",
                http_status=int_or_none(cooldown.get("http_status")),
                retry_after_seconds=int_or_none(cooldown.get("retry_after_seconds")),
                quota_metric=str(cooldown.get("quota_metric", "")),
                quota_id=str(cooldown.get("quota_id", "")),
                cooldown_key=str(cooldown.get("cooldown_key", "")),
            )
            self._append_skipped_trace(briefing_type, selection, exc, artifact_stage)
            raise exc
        budget_error = self._budget_error(selection)
        if budget_error is not None:
            self._append_skipped_trace(briefing_type, selection, budget_error, artifact_stage)
            raise budget_error
        client = self.client_for(selection)
        try:
            response = client.generate(
                LlmRequest(
                    model_id=selection.model_id,
                    prompt=prompt,
                    system_prompt=system_prompt,
                    max_tokens=max_tokens,
                    response_json_schema=response_json_schema,
                )
            )
        except LlmError as exc:
            self._apply_cooldown(selection, exc)
            self._append_error_trace(briefing_type, selection, exc, artifact_stage)
            raise
        except Exception as exc:
            if not is_llm_network_exception(exc):
                raise
            llm_exc = build_llm_network_error(exc)
            self._append_error_trace(briefing_type, selection, llm_exc, artifact_stage)
            raise llm_exc from exc
        item = {
            "briefing_type": briefing_type,
            "step": step,
            "provider": response.provider,
            "model_id": response.model_id,
            "status": "success",
        }
        item.update(artifact_trace_fields(artifact_stage))
        self.trace.append(item)
        return response

    def _budget_error(self, selection: LlmRouteSelection) -> LlmError | None:
        limit = getattr(self.runtime, "llm_run_call_budget", 0)
        if not isinstance(limit, int) or limit <= 0:
            return None
        attempted = self.actual_provider_call_count
        if attempted < limit:
            return None
        return LlmError(
            f"LLM run call budget exceeded: attempted={attempted}, limit={limit}",
            error_category="llm_budget_exceeded",
            cooldown_key=f"run_budget:{limit}",
        )

    @property
    def actual_provider_call_count(self) -> int:
        blocked_categories = {
            "missing_credential",
            "provider_cooldown",
            "llm_budget_exceeded",
        }
        return sum(
            1
            for item in self.trace
            if item.get("status") in {"success", "error"}
            and item.get("error_category") not in blocked_categories
        )

    def _active_cooldown(self, selection: LlmRouteSelection) -> dict[str, Any] | None:
        for key in (
            selection.step_cooldown_key,
            selection.provider_cooldown_key,
        ):
            cooldown = self.cooldowns.get(key)
            if cooldown is None:
                continue
            expires_at = cooldown.get("expires_at_monotonic")
            if (
                isinstance(expires_at, int | float)
                and time.monotonic() >= expires_at
            ):
                self.cooldowns.pop(key, None)
                continue
            return cooldown
        return None

    def _apply_cooldown(self, selection: LlmRouteSelection, exc: LlmError) -> None:
        if exc.error_category in {"quota_exhausted", "rate_limited"}:
            key = selection.provider_cooldown_key
        elif exc.error_category == "prompt_too_large":
            key = selection.step_cooldown_key
        else:
            return
        exc.cooldown_key = key
        cooldown: dict[str, Any] = {
            "cooldown_key": key,
            "error_category": exc.error_category,
            "http_status": exc.http_status,
            "retry_after_seconds": exc.retry_after_seconds,
            "quota_metric": exc.quota_metric,
            "quota_id": exc.quota_id,
            "provider": selection.provider,
            "model_id": selection.model_id,
            "credential_env": selection.credential_env,
            "step": selection.step,
        }
        expiry_seconds = expiring_retry_after_seconds(
            exc.error_category,
            exc.retry_after_seconds,
        )
        if expiry_seconds:
            cooldown["expires_at_monotonic"] = time.monotonic() + expiry_seconds
        self.cooldowns[key] = cooldown

    def _append_error_trace(
        self,
        briefing_type: str,
        selection: LlmRouteSelection,
        exc: LlmError,
        artifact_stage: str = "",
    ) -> None:
        item: dict[str, str | int] = {
            "briefing_type": briefing_type,
            "step": selection.step,
            "provider": selection.provider,
            "model_id": selection.model_id,
            "status": "error",
            "error_type": exc.__class__.__name__,
            "error_message": str(exc),
        }
        item.update(artifact_trace_fields(artifact_stage))
        item.update(exc.trace_fields())
        self.trace.append(item)

    def _append_skipped_trace(
        self,
        briefing_type: str,
        selection: LlmRouteSelection,
        exc: LlmError,
        artifact_stage: str = "",
    ) -> None:
        item: dict[str, str | int] = {
            "briefing_type": briefing_type,
            "step": selection.step,
            "provider": selection.provider,
            "model_id": selection.model_id,
            "status": "skipped",
            "error_type": exc.__class__.__name__,
            "error_message": str(exc),
        }
        item.update(artifact_trace_fields(artifact_stage))
        item.update(exc.trace_fields())
        self.trace.append(item)
