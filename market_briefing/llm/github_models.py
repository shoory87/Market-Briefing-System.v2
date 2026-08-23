from __future__ import annotations

import copy
from typing import Any

from .base import HttpPostJson, LlmClient, LlmError, LlmRequest, LlmResponse, http_post_json


GITHUB_MODELS_ENDPOINT = "https://models.github.ai/inference/chat/completions"
GITHUB_API_VERSION = "2026-03-10"


class GitHubModelsClient(LlmClient):
    provider_name = "github_models_gpt"

    def __init__(
        self,
        token: str,
        *,
        endpoint: str = GITHUB_MODELS_ENDPOINT,
        timeout_seconds: int = 60,
        post_json: HttpPostJson = http_post_json,
    ):
        if not token:
            raise LlmError("GITHUB_MODELS_TOKEN is missing")
        self.token = token
        self.endpoint = endpoint
        self.timeout_seconds = timeout_seconds
        self.post_json = post_json

    def generate(self, request: LlmRequest) -> LlmResponse:
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        payload: dict[str, Any] = {
            "model": request.model_id,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": False,
        }
        if request.response_json_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "market_briefing_response",
                    "schema": _strict_json_schema(request.response_json_schema),
                    "strict": True,
                },
            }
        raw = self.post_json(
            self.endpoint,
            {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": GITHUB_API_VERSION,
                "Content-Type": "application/json",
            },
            payload,
            self.timeout_seconds,
        )
        text = _extract_text(raw)
        return LlmResponse(
            provider=self.provider_name,
            model_id=request.model_id,
            text=text,
            raw=raw,
        )


def _extract_text(raw: dict[str, Any]) -> str:
    try:
        text = raw["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LlmError("GitHub Models response missing choices[0].message.content") from exc
    if not isinstance(text, str) or not text:
        raise LlmError("GitHub Models response text is empty")
    return text


def _strict_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    prepared = copy.deepcopy(schema)
    _add_strict_object_flags(prepared)
    return prepared


def _add_strict_object_flags(schema: Any) -> None:
    if not isinstance(schema, dict):
        return

    schema_type = schema.get("type")
    is_object = schema_type == "object" or (
        isinstance(schema_type, list) and "object" in schema_type
    )
    if is_object or "properties" in schema:
        schema.setdefault("additionalProperties", False)

    properties = schema.get("properties")
    if isinstance(properties, dict):
        schema["required"] = list(properties)
        for child in properties.values():
            _add_strict_object_flags(child)

    items = schema.get("items")
    if isinstance(items, dict):
        _add_strict_object_flags(items)

    additional = schema.get("additionalProperties")
    if isinstance(additional, dict):
        _add_strict_object_flags(additional)
