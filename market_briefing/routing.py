from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import load_json_file


class RoutingError(MarketBriefingError):
    """Raised when model routing config is invalid."""


@dataclass(frozen=True)
class ModelRouting:
    path: Path
    data: dict[str, Any]

    @property
    def schema_version(self) -> str:
        return str(self.data.get("schema_version", ""))

    @property
    def routes(self) -> dict[str, Any]:
        routes = self.data.get("routes", {})
        if not isinstance(routes, dict):
            raise RoutingError("model routing routes must be an object")
        return routes

    @property
    def providers(self) -> dict[str, Any]:
        providers = self.data.get("providers", {})
        if not isinstance(providers, dict):
            raise RoutingError("model routing providers must be an object")
        return providers

    def route_for(self, briefing_type: str) -> dict[str, Any]:
        route = self.routes.get(briefing_type)
        if not isinstance(route, dict):
            raise RoutingError(f"No model route for briefing_type={briefing_type}")
        return route

    def resolve_route(
        self,
        briefing_type: str,
        runtime: RuntimeConfig,
    ) -> dict[str, dict[str, str]]:
        route = self.route_for(briefing_type)
        resolved: dict[str, dict[str, str]] = {}
        for step in ("primary", "fallback", "review"):
            if step not in route:
                continue
            step_config = route[step]
            if not isinstance(step_config, dict):
                raise RoutingError(f"Route step {step} must be an object")
            resolved[step] = self._resolve_step(step_config, runtime)
        return resolved

    def _resolve_step(
        self,
        step_config: dict[str, Any],
        runtime: RuntimeConfig,
    ) -> dict[str, str]:
        provider_name = str(step_config.get("provider", ""))
        model_alias = str(step_config.get("model_alias", ""))
        provider = self.providers.get(provider_name)
        if not isinstance(provider, dict):
            raise RoutingError(f"Unknown provider in model routing: {provider_name}")

        model_envs = provider.get("model_envs", {})
        if not isinstance(model_envs, dict) or model_alias not in model_envs:
            raise RoutingError(
                f"Unknown model alias for provider={provider_name}: {model_alias}"
            )

        credential_env = str(provider.get("token_env") or provider.get("api_key_env") or "")
        model_env = str(model_envs[model_alias])
        return {
            "provider": provider_name,
            "model_alias": model_alias,
            "model_env": model_env,
            "model_id": runtime.value(model_env),
            "credential_env": credential_env,
            "credential_status": "present" if runtime.value(credential_env) else "missing",
        }


def load_model_routing(path: Path) -> ModelRouting:
    data = load_json_file(path)
    if data.get("schema_version") != "model_routing.v1":
        raise RoutingError("model routing schema_version must be model_routing.v1")
    if "providers" not in data or "routes" not in data:
        raise RoutingError("model routing must include providers and routes")
    return ModelRouting(path=path, data=data)
