from __future__ import annotations

import json
import re
import http.client
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import Message
from typing import Any, Callable

from market_briefing.errors import MarketBriefingError


LIMIT_ERROR_CATEGORIES = {
    "quota_exhausted",
    "rate_limited",
    "prompt_too_large",
    "provider_cooldown",
    "llm_budget_exceeded",
}


class LlmError(MarketBriefingError):
    """Raised when an LLM call cannot be completed."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int | None = None,
        error_category: str = "provider_error",
        retry_after_seconds: int | None = None,
        quota_metric: str = "",
        quota_id: str = "",
        cooldown_key: str = "",
    ):
        super().__init__(message)
        self.http_status = http_status
        self.error_category = error_category
        self.retry_after_seconds = retry_after_seconds
        self.quota_metric = quota_metric
        self.quota_id = quota_id
        self.cooldown_key = cooldown_key

    def trace_fields(self) -> dict[str, str | int]:
        fields: dict[str, str | int] = {"error_category": self.error_category}
        if self.http_status is not None:
            fields["http_status"] = self.http_status
        if self.retry_after_seconds is not None:
            fields["retry_after_seconds"] = self.retry_after_seconds
        if self.quota_metric:
            fields["quota_metric"] = self.quota_metric
        if self.quota_id:
            fields["quota_id"] = self.quota_id
        if self.cooldown_key:
            fields["cooldown_key"] = self.cooldown_key
        return fields

    @property
    def is_limit_or_cooldown(self) -> bool:
        return self.error_category in LIMIT_ERROR_CATEGORIES


@dataclass(frozen=True)
class LlmRequest:
    model_id: str
    prompt: str
    system_prompt: str = ""
    temperature: float = 0.2
    max_tokens: int = 1200
    response_json_schema: dict[str, Any] | None = None


@dataclass(frozen=True)
class LlmResponse:
    provider: str
    model_id: str
    text: str
    raw: dict[str, Any]


HttpPostJson = Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]]


def http_post_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: int,
) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise build_llm_http_error(
            http_status=exc.code,
            detail=detail,
            headers=exc.headers,
        ) from exc
    except TimeoutError as exc:
        raise LlmError(
            f"LLM request timed out: {exc}",
            error_category="network_error",
        ) from exc
    except urllib.error.URLError as exc:
        raise LlmError(
            f"LLM request failed: {exc.reason}",
            error_category="network_error",
        ) from exc
    except http.client.HTTPException as exc:
        raise build_llm_network_error(exc) from exc
    except ConnectionError as exc:
        raise build_llm_network_error(exc) from exc
    except OSError as exc:
        message = str(exc)
        if _is_network_error_message(message):
            raise build_llm_network_error(exc) from exc
        raise

    try:
        decoded = json.loads(body)
    except json.JSONDecodeError as exc:
        raise LlmError("LLM response was not JSON") from exc
    if not isinstance(decoded, dict):
        raise LlmError("LLM response JSON must be an object")
    return decoded


class LlmClient:
    provider_name: str

    def generate(self, request: LlmRequest) -> LlmResponse:
        raise NotImplementedError


def build_llm_http_error(
    *,
    http_status: int,
    detail: str,
    headers: Message | dict[str, str] | None = None,
) -> LlmError:
    decoded = _decode_error_detail(detail)
    error_obj = decoded.get("error", {}) if isinstance(decoded, dict) else {}
    if not isinstance(error_obj, dict):
        error_obj = {}
    message = str(error_obj.get("message") or detail)
    status = str(error_obj.get("status") or "")
    quota_metric, quota_id, retry_info_delay = _quota_details(error_obj)
    retry_after = _retry_after_seconds(headers) or retry_info_delay or _retry_delay_from_text(message)
    category = _classify_http_error(
        http_status=http_status,
        detail=detail,
        message=message,
        status=status,
        quota_metric=quota_metric,
        quota_id=quota_id,
    )
    return LlmError(
        f"LLM HTTP {http_status}: {detail}",
        http_status=http_status,
        error_category=category,
        retry_after_seconds=retry_after,
        quota_metric=quota_metric,
        quota_id=quota_id,
    )


def is_non_retryable_llm_error(exc: BaseException) -> bool:
    return isinstance(exc, LlmError) and exc.is_limit_or_cooldown


def is_llm_network_exception(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, urllib.error.URLError, http.client.HTTPException, ConnectionError)):
        return True
    if isinstance(exc, OSError):
        return _is_network_error_message(str(exc))
    return False


def build_llm_network_error(exc: BaseException) -> LlmError:
    message = str(exc) or exc.__class__.__name__
    return LlmError(
        f"LLM request failed with network_error ({exc.__class__.__name__}): {message}",
        error_category="network_error",
    )


def _classify_http_error(
    *,
    http_status: int,
    detail: str,
    message: str,
    status: str,
    quota_metric: str,
    quota_id: str,
) -> str:
    lowered = f"{detail}\n{message}\n{status}".lower()
    if http_status == 413 or "tokens_limit_reached" in lowered or "request body too large" in lowered:
        return "prompt_too_large"
    if http_status == 429:
        if status == "RESOURCE_EXHAUSTED" and (quota_metric or quota_id):
            return "quota_exhausted"
        if "quota exceeded for metric" in lowered or "exceeded your current quota" in lowered:
            return "quota_exhausted"
        return "rate_limited"
    if http_status >= 500:
        return "provider_error"
    return "provider_error"


def _decode_error_detail(detail: str) -> dict[str, Any]:
    try:
        decoded = json.loads(detail)
    except json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def _quota_details(error_obj: dict[str, Any]) -> tuple[str, str, int | None]:
    quota_metric = ""
    quota_id = ""
    retry_delay = None
    details = error_obj.get("details", [])
    if not isinstance(details, list):
        return quota_metric, quota_id, retry_delay

    for item in details:
        if not isinstance(item, dict):
            continue
        item_type = str(item.get("@type", ""))
        if item_type.endswith("QuotaFailure"):
            violations = item.get("violations", [])
            if isinstance(violations, list) and violations:
                first = violations[0]
                if isinstance(first, dict):
                    quota_metric = str(first.get("quotaMetric", ""))
                    quota_id = str(first.get("quotaId", ""))
        if item_type.endswith("RetryInfo"):
            retry_delay = _seconds_from_retry_delay(str(item.get("retryDelay", "")))
    return quota_metric, quota_id, retry_delay


def _retry_after_seconds(headers: Message | dict[str, str] | None) -> int | None:
    if headers is None:
        return None
    value = None
    if isinstance(headers, Message):
        value = headers.get("Retry-After")
    else:
        value = headers.get("Retry-After") or headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0, int(float(str(value).strip())))
    except ValueError:
        return None


def _retry_delay_from_text(message: str) -> int | None:
    match = re.search(r"retry\s+in\s+([0-9]+(?:\.[0-9]+)?)s", message, flags=re.IGNORECASE)
    if not match:
        return None
    try:
        return max(0, int(float(match.group(1))))
    except ValueError:
        return None


def _is_network_error_message(message: str) -> bool:
    lowered = message.lower()
    return any(
        marker in lowered
        for marker in (
            "timed out",
            "timeout",
            "incompleteread",
            "incomplete read",
            "connection reset",
            "connection aborted",
            "connection refused",
            "remote end closed connection",
            "temporarily unavailable",
        )
    )


def _seconds_from_retry_delay(value: str) -> int | None:
    if not value.endswith("s"):
        return None
    try:
        return max(0, int(float(value[:-1])))
    except ValueError:
        return None
