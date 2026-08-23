from __future__ import annotations

from market_briefing.json_types import JsonObject


def job_payload(briefing_type: str) -> JsonObject:
    return {
        "name": (
            "projects/marketsignalnote-v2/locations/asia-northeast3/jobs/"
            f"market-briefing-{briefing_type.replace('_', '-')}"
        ),
        "etag": "etag-1",
        "template": {
            "template": {
                "containers": [
                    {
                        "image": "example/image:immutable",
                        "args": [
                            "-m",
                            "market_briefing",
                            "run-scheduled",
                            "--briefing-type",
                            briefing_type,
                        ],
                        "env": [
                            {"name": "LLM_MODE", "value": "sample"},
                            {"name": "LLM_RUN_CALL_BUDGET", "value": "2"},
                            {"name": "LLM_MAX_RETRIES", "value": "0"},
                            {"name": "TELEGRAM_MODE", "value": "dry_run"},
                            {
                                "name": "TELEGRAM_BOT_TOKEN",
                                "valueSource": {
                                    "secretKeyRef": {
                                        "secret": "TELEGRAM_BOT_TOKEN"
                                    }
                                },
                            },
                        ],
                    }
                ]
            }
        },
    }


class FakeResponse:
    def __init__(self, status_code: int, payload: JsonObject) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> JsonObject:
        return self._payload


class FakeGcpSession:
    """Mutable test transport that records in-memory GCP request shapes."""

    def __init__(self) -> None:
        self.get_responses: list[FakeResponse] = []
        self.post_responses: list[FakeResponse] = []
        self.patch_responses: list[FakeResponse] = []
        self.get_calls: list[str] = []
        self.post_calls: list[tuple[str, JsonObject]] = []
        self.patch_calls: list[tuple[str, JsonObject]] = []

    def get(self, url: str, *, timeout: int) -> FakeResponse:
        del timeout
        self.get_calls.append(url)
        return self.get_responses.pop(0)

    def post(
        self,
        url: str,
        *,
        json: JsonObject,
        timeout: int,
    ) -> FakeResponse:
        del timeout
        self.post_calls.append((url, json))
        return self.post_responses.pop(0)

    def patch(
        self,
        url: str,
        *,
        json: JsonObject,
        timeout: int,
    ) -> FakeResponse:
        del timeout
        self.patch_calls.append((url, json))
        return self.patch_responses.pop(0)
