from __future__ import annotations

from typing import Any

from .base import HttpPostJson, LlmClient, LlmError, LlmRequest, LlmResponse, http_post_json


GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent"
)


class GeminiClient(LlmClient):
    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        *,
        endpoint_template: str = GEMINI_ENDPOINT_TEMPLATE,
        timeout_seconds: int = 60,
        post_json: HttpPostJson = http_post_json,
    ):
        if not api_key:
            raise LlmError("GEMINI_API_KEY is missing")
        self.api_key = api_key
        self.endpoint_template = endpoint_template
        self.timeout_seconds = timeout_seconds
        self.post_json = post_json

    def generate(self, request: LlmRequest) -> LlmResponse:
        prompt = request.prompt
        if request.system_prompt:
            prompt = request.system_prompt + "\n\n" + request.prompt
        payload: dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_tokens,
            },
        }
        if request.response_json_schema:
            payload["generationConfig"]["responseMimeType"] = "application/json"
            payload["generationConfig"]["responseJsonSchema"] = request.response_json_schema
            payload["generationConfig"]["thinkingConfig"] = {
                "thinkingLevel": "minimal",
            }
        url = self.endpoint_template.format(model_id=request.model_id)
        raw = self.post_json(
            url,
            {
                "x-goog-api-key": self.api_key,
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
        parts = raw["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    except (KeyError, IndexError, TypeError) as exc:
        raise LlmError("Gemini response missing candidates[0].content.parts") from exc
    if not text:
        raise LlmError("Gemini response text is empty")
    return text
