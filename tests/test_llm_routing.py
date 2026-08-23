from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from types import SimpleNamespace
import http.client
import json
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.analysis import (
    AnalysisGenerationError,
    _analysis_prompt,
    _assert_after_hours_evidence_grounding,
    _assert_briefing_analysis_contract,
    _briefing_analysis_contract,
    _ground_after_hours_analysis,
    _normalize_live_analysis,
    _parse_json_response,
    generate_analysis_output,
)
from market_briefing.config import RuntimeConfig
from market_briefing.evidence_pack import generate_evidence_pack
from market_briefing.fixture import FixtureInput, load_fixture
from market_briefing.final_writer import _final_writing_contract
from market_briefing.jsonio import load_json_file
from market_briefing.llm.base import (
    LlmError,
    LlmRequest,
    LlmResponse,
    build_llm_http_error,
    http_post_json,
)
from market_briefing.llm.gemini import GeminiClient
from market_briefing.llm.github_models import GitHubModelsClient
from market_briefing.llm.router import LlmRouter
from market_briefing.professional_quality import evaluate_professional_quality
from market_briefing.routing import load_model_routing


class LlmRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_selects_primary_morning_intraday_route(self) -> None:
        runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        selection = LlmRouter(runtime, routing).select("morning_intraday_briefing")

        self.assertEqual(selection.provider, "gemini")
        self.assertEqual(selection.model_id, "gemini-3.5-flash")
        self.assertEqual(selection.credential_status, "missing")

    def test_all_briefing_routes_use_gemini_only_active_steps(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.missing")
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        router = LlmRouter(runtime, routing)

        expected_briefing_types = {
            "morning_briefing",
            "morning_intraday_briefing",
            "afternoon_briefing",
            "afternoon_intraday_briefing",
            "closing_briefing",
            "after_hours_briefing",
            "urgent_news_briefing",
            "weekend_news_briefing",
            "weekly_strategy_report",
            "monthly_strategy_report",
        }

        self.assertEqual(set(routing.routes), expected_briefing_types)
        self.assertEqual(runtime.value("MODEL_GEMINI_FLASH"), "gemini-3.5-flash")
        self.assertEqual(runtime.value("MODEL_GEMINI_LITE"), "gemini-3.1-flash-lite")
        for briefing_type in expected_briefing_types:
            for step, expected_model_id in (
                ("primary", "gemini-3.5-flash"),
                ("fallback", "gemini-3.1-flash-lite"),
                ("review", "gemini-3.1-flash-lite"),
            ):
                with self.subTest(briefing_type=briefing_type, step=step):
                    selection = router.select(briefing_type, step)

                    self.assertEqual(selection.provider, "gemini")
                    self.assertEqual(selection.model_id, expected_model_id)

    def test_github_models_client_parses_response(self) -> None:
        seen = {}

        def fake_post(url, headers, payload, timeout_seconds):
            seen["url"] = url
            seen["headers"] = headers
            seen["payload"] = payload
            return {"choices": [{"message": {"role": "assistant", "content": "{\"ok\": true}"}}]}

        client = GitHubModelsClient("token", post_json=fake_post)
        response = client.generate(LlmRequest(model_id="openai/gpt-4.1-mini", prompt="hi"))

        self.assertIn("/inference/chat/completions", seen["url"])
        self.assertEqual(seen["payload"]["model"], "openai/gpt-4.1-mini")
        self.assertEqual(response.text, "{\"ok\": true}")
        self.assertNotIn("token", str(response.raw))

    def test_github_models_client_requests_json_schema_response(self) -> None:
        seen = {}

        def fake_post(url, headers, payload, timeout_seconds):
            seen["payload"] = payload
            return {"choices": [{"message": {"role": "assistant", "content": "{\"ok\": true}"}}]}

        client = GitHubModelsClient("token", post_json=fake_post)
        client.generate(
            LlmRequest(
                model_id="openai/gpt-4.1",
                prompt="hi",
                response_json_schema={"type": "object"},
            )
        )

        self.assertEqual(
            seen["payload"]["response_format"],
            {
                "type": "json_schema",
                "json_schema": {
                    "name": "market_briefing_response",
                    "schema": {"type": "object", "additionalProperties": False},
                    "strict": True,
                },
            },
        )

    def test_gemini_client_parses_response(self) -> None:
        seen = {}

        def fake_post(url, headers, payload, timeout_seconds):
            seen["url"] = url
            seen["headers"] = headers
            seen["payload"] = payload
            return {
                "candidates": [
                    {"content": {"parts": [{"text": "{\"ok\": true}"}]}}
                ]
            }

        client = GeminiClient("key", post_json=fake_post)
        response = client.generate(
            LlmRequest(
                model_id="gemini-3.5-flash",
                prompt="hi",
                response_json_schema={"type": "object"},
            )
        )

        self.assertIn("gemini-3.5-flash:generateContent", seen["url"])
        self.assertEqual(seen["headers"]["x-goog-api-key"], "key")
        self.assertEqual(
            seen["payload"]["generationConfig"]["responseMimeType"],
            "application/json",
        )
        self.assertEqual(
            seen["payload"]["generationConfig"]["responseJsonSchema"],
            {"type": "object"},
        )
        self.assertEqual(
            seen["payload"]["generationConfig"]["thinkingConfig"],
            {"thinkingLevel": "minimal"},
        )
        self.assertEqual(response.text, "{\"ok\": true}")

    def test_gemini_client_requests_structured_output_for_stable_aliases(self) -> None:
        response_schema = {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}},
        }

        for model_id in ("gemini-3.5-flash", "gemini-3.1-flash-lite"):
            with self.subTest(model_id=model_id):
                seen = {}

                def fake_post(url, headers, payload, timeout_seconds):
                    seen["url"] = url
                    seen["payload"] = payload
                    return {
                        "candidates": [
                            {"content": {"parts": [{"text": "{\"ok\": true}"}]}}
                        ]
                    }

                client = GeminiClient("test-key", post_json=fake_post)
                client.generate(
                    LlmRequest(
                        model_id=model_id,
                        prompt="hi",
                        response_json_schema=response_schema,
                    )
                )

                self.assertEqual(
                    seen["url"],
                    "https://generativelanguage.googleapis.com/"
                    f"v1beta/models/{model_id}:generateContent",
                )
                self.assertEqual(
                    seen["payload"]["generationConfig"]["responseMimeType"],
                    "application/json",
                )
                self.assertEqual(
                    seen["payload"]["generationConfig"]["responseJsonSchema"],
                    response_schema,
                )

    def test_llm_error_classifies_gemini_quota_exhausted(self) -> None:
        detail = json.dumps(
            {
                "error": {
                    "code": 429,
                    "message": "You exceeded your current quota. Please retry in 27.3s.",
                    "status": "RESOURCE_EXHAUSTED",
                    "details": [
                        {
                            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                            "violations": [
                                {
                                    "quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
                                    "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                                }
                            ],
                        },
                        {
                            "@type": "type.googleapis.com/google.rpc.RetryInfo",
                            "retryDelay": "27s",
                        },
                    ],
                }
            }
        )

        err = build_llm_http_error(http_status=429, detail=detail)

        self.assertEqual(err.error_category, "quota_exhausted")
        self.assertEqual(err.http_status, 429)
        self.assertEqual(err.retry_after_seconds, 27)
        self.assertEqual(
            err.quota_metric,
            "generativelanguage.googleapis.com/generate_content_free_tier_requests",
        )
        self.assertEqual(err.quota_id, "GenerateRequestsPerDayPerProjectPerModel-FreeTier")

    def test_llm_error_classifies_github_rate_limit(self) -> None:
        err = build_llm_http_error(
            http_status=429,
            detail="Too many requests. For more on scraping GitHub, review the Terms of Service.",
        )

        self.assertEqual(err.error_category, "rate_limited")
        self.assertEqual(err.http_status, 429)

    def test_llm_error_classifies_github_token_limit(self) -> None:
        detail = json.dumps(
            {
                "error": {
                    "code": "tokens_limit_reached",
                    "message": "Request body too large for gpt-4.1 model. Max size: 8000 tokens.",
                }
            }
        )

        err = build_llm_http_error(http_status=413, detail=detail)

        self.assertEqual(err.error_category, "prompt_too_large")
        self.assertEqual(err.http_status, 413)

    def test_http_post_json_classifies_timeout_as_network_error(self) -> None:
        with patch(
            "urllib.request.urlopen",
            side_effect=TimeoutError("The read operation timed out"),
        ):
            with self.assertRaises(LlmError) as raised:
                http_post_json("https://example.invalid", {}, {"prompt": "x"}, 1)

        self.assertEqual(raised.exception.error_category, "network_error")
        self.assertIn("timed out", str(raised.exception))

    def test_http_post_json_classifies_incomplete_read_as_network_error(self) -> None:
        with patch(
            "urllib.request.urlopen",
            side_effect=http.client.IncompleteRead(b"", 126),
        ):
            with self.assertRaises(LlmError) as raised:
                http_post_json("https://example.invalid", {}, {"prompt": "x"}, 1)

        self.assertEqual(raised.exception.error_category, "network_error")
        self.assertIn("IncompleteRead", str(raised.exception))

    def test_router_cooldown_skips_repeated_quota_route(self) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = _runtime_with_live_keys(self.root, llm_max_retries=1)
        router = _ClientRouter(
            runtime,
            routing,
            {
                ("gemini", "gemini-3.5-flash"): _FailingClient(
                    "gemini",
                    "quota_exhausted",
                    429,
                )
            },
        )

        with self.assertRaises(LlmError):
            router.generate("afternoon_briefing", "prompt", step="primary")
        with self.assertRaises(LlmError):
            router.generate("afternoon_briefing", "prompt", step="primary")

        self.assertEqual(router.client_calls[("gemini", "gemini-3.5-flash")], 1)
        self.assertEqual([item["status"] for item in router.trace], ["error", "skipped"])
        self.assertEqual(router.trace[0]["error_category"], "quota_exhausted")
        self.assertEqual(router.trace[1]["error_category"], "provider_cooldown")

    def test_router_releases_retry_after_cooldown_when_wait_period_elapsed(
        self,
    ) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = _runtime_with_live_keys(self.root, llm_max_retries=0)
        route_key = ("gemini", "gemini-3.5-flash")
        router = _ClientRouter(
            runtime,
            routing,
            {
                route_key: _FailingClient(
                    "gemini",
                    "rate_limited",
                    429,
                    retry_after_seconds=50,
                )
            },
        )

        with patch(
            "market_briefing.llm.router.time.monotonic",
            side_effect=(100.0, 120.0, 151.0),
        ):
            with self.assertRaises(LlmError):
                router.generate("afternoon_briefing", "prompt", step="primary")
            router.clients[route_key] = _SuccessClient("gemini")
            with self.assertRaises(LlmError) as blocked:
                router.generate("afternoon_briefing", "prompt", step="primary")
            response = router.generate(
                "afternoon_briefing",
                "prompt",
                step="primary",
            )

        self.assertEqual(blocked.exception.error_category, "provider_cooldown")
        self.assertEqual(response.provider, "gemini")
        self.assertEqual(router.client_calls[route_key], 2)
        self.assertEqual(
            [item["status"] for item in router.trace],
            ["error", "skipped", "success"],
        )
        self.assertEqual(router.cooldowns, {})

    def test_router_keeps_daily_quota_cooldown_for_entire_run(self) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = _runtime_with_live_keys(self.root, llm_max_retries=0)
        route_key = ("gemini", "gemini-3.5-flash")
        router = _ClientRouter(
            runtime,
            routing,
            {
                route_key: _FailingClient(
                    "gemini",
                    "quota_exhausted",
                    429,
                    retry_after_seconds=50,
                )
            },
        )

        with patch(
            "market_briefing.llm.router.time.monotonic",
            side_effect=(100.0, 151.0),
        ):
            with self.assertRaises(LlmError):
                router.generate("afternoon_briefing", "prompt", step="primary")
            router.clients[route_key] = _SuccessClient("gemini")
            with self.assertRaises(LlmError) as blocked:
                router.generate("afternoon_briefing", "prompt", step="primary")

        self.assertEqual(blocked.exception.error_category, "provider_cooldown")
        self.assertEqual(router.client_calls[route_key], 1)
        self.assertNotIn(
            "expires_at_monotonic",
            router.cooldowns[
                "provider:gemini:gemini-3.5-flash:GEMINI_API_KEY"
            ],
        )

    def test_router_run_call_budget_skips_before_client_call(self) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = _runtime_with_live_keys(
            self.root,
            llm_max_retries=0,
            llm_run_call_budget=2,
        )
        router = _ClientRouter(
            runtime,
            routing,
            {
                ("gemini", "gemini-3.5-flash"): _SuccessClient("gemini"),
                ("github_models_gpt", "openai/gpt-4.1-mini"): _SuccessClient("github_models_gpt"),
            },
        )

        router.generate("afternoon_briefing", "prompt", step="primary")
        router.generate("afternoon_briefing", "prompt", step="primary")
        with self.assertRaises(LlmError) as raised:
            router.generate("afternoon_briefing", "prompt", step="fallback")

        self.assertEqual(raised.exception.error_category, "llm_budget_exceeded")
        self.assertEqual(router.actual_provider_call_count, 2)
        self.assertEqual(router.client_calls[("gemini", "gemini-3.5-flash")], 2)
        self.assertNotIn(("github_models_gpt", "openai/gpt-4.1-mini"), router.client_calls)
        self.assertEqual([item["status"] for item in router.trace], ["success", "success", "skipped"])
        self.assertEqual(router.trace[-1]["error_category"], "llm_budget_exceeded")

    def test_router_run_call_budget_does_not_mask_missing_credential(self) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = RuntimeConfig(
            app_env="test",
            timezone="Asia/Seoul",
            output_dir=self.root / "outputs",
            log_level="INFO",
            llm_max_retries=0,
            llm_timeout_seconds=60,
            llm_daily_budget_limit=0,
            llm_run_call_budget=1,
            env={
                "MODEL_GPT_STRATEGIST": "openai/gpt-4.1",
                "MODEL_GPT_MINI": "openai/gpt-4.1-mini",
                "MODEL_GEMINI_FLASH": "gemini-3.5-flash",
                "MODEL_GEMINI_LITE": "gemini-2.5-flash-lite",
            },
        )
        router = LlmRouter(runtime, routing)
        router.trace.append(
            {
                "briefing_type": "afternoon_briefing",
                "step": "primary",
                "provider": "gemini",
                "model_id": "gemini-3.5-flash",
                "status": "success",
            }
        )

        with self.assertRaises(LlmError) as raised:
            router.generate("afternoon_briefing", "prompt", step="primary")

        self.assertEqual(raised.exception.error_category, "missing_credential")
        self.assertEqual(router.trace[-1]["error_category"], "missing_credential")

    def test_router_run_call_budget_does_not_mask_provider_cooldown(self) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = _runtime_with_live_keys(
            self.root,
            llm_max_retries=0,
            llm_run_call_budget=1,
        )
        cooldown_key = "provider:gemini:gemini-3.5-flash:GEMINI_API_KEY"
        router = LlmRouter(
            runtime,
            routing,
            cooldowns={
                cooldown_key: {
                    "cooldown_key": cooldown_key,
                    "error_category": "quota_exhausted",
                    "http_status": 429,
                    "provider": "gemini",
                    "model_id": "gemini-3.5-flash",
                    "credential_env": "GEMINI_API_KEY",
                    "step": "primary",
                }
            },
        )
        router.trace.append(
            {
                "briefing_type": "afternoon_briefing",
                "step": "primary",
                "provider": "gemini",
                "model_id": "gemini-3.5-flash",
                "status": "success",
            }
        )

        with self.assertRaises(LlmError) as raised:
            router.generate("afternoon_briefing", "prompt", step="primary")

        self.assertEqual(raised.exception.error_category, "provider_cooldown")
        self.assertEqual(router.trace[-1]["error_category"], "provider_cooldown")

    def test_router_records_raw_network_exception_as_llm_trace(self) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = _runtime_with_live_keys(self.root, llm_max_retries=0)
        router = _ClientRouter(
            runtime,
            routing,
            {
                ("gemini", "gemini-3.5-flash"): _RawNetworkClient(),
            },
        )

        with self.assertRaises(LlmError) as raised:
            router.generate(
                "afternoon_briefing",
                "prompt",
                step="primary",
                artifact_stage="analysis_output",
            )

        self.assertEqual(raised.exception.error_category, "network_error")
        self.assertEqual(router.trace[-1]["status"], "error")
        self.assertEqual(router.trace[-1]["error_category"], "network_error")
        self.assertEqual(router.trace[-1]["artifact_stage"], "analysis_output")
        self.assertIn("IncompleteRead", router.trace[-1]["error_message"])

    def test_prompt_too_large_cooldown_is_step_scoped(self) -> None:
        routing = load_model_routing(
            self.root / "configs" / "model_routing.example.json"
        )
        runtime = _runtime_with_live_keys(self.root, llm_max_retries=1)
        router = _ClientRouter(
            runtime,
            routing,
            {
                ("gemini", "gemini-3.5-flash"): _FailingClient(
                    "gemini",
                    "prompt_too_large",
                    413,
                ),
                ("gemini", "gemini-2.5-flash-lite"): _SuccessClient("gemini"),
            },
        )

        with self.assertRaises(LlmError):
            router.generate(
                "closing_briefing",
                "large prompt",
                step="primary",
                artifact_stage="analysis_output",
            )
        with self.assertRaises(LlmError):
            router.generate(
                "closing_briefing",
                "large prompt",
                step="primary",
                artifact_stage="analysis_output",
            )
        response = router.generate(
            "closing_briefing",
            "compact prompt",
            step="fallback",
            artifact_stage="analysis_output",
        )

        self.assertEqual(response.provider, "gemini")
        self.assertEqual(router.client_calls[("gemini", "gemini-3.5-flash")], 1)
        self.assertEqual(router.client_calls[("gemini", "gemini-2.5-flash-lite")], 1)
        self.assertEqual([item["status"] for item in router.trace], ["error", "skipped", "success"])
        self.assertEqual(
            [item["artifact_stage"] for item in router.trace],
            ["analysis_output", "analysis_output", "analysis_output"],
        )
        self.assertEqual(
            [item["component"] for item in router.trace],
            ["analysis_output", "analysis_output", "analysis_output"],
        )

    def test_live_analysis_does_not_retry_limit_error_same_step(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        evidence = generate_evidence_pack(fixture)
        expected = load_json_file(self.root / "samples" / "expected" / "analysis_output.sample.json")

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=1)

            def __init__(self):
                self.calls: list[str] = []

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="fake",
                    model_id=f"model-{step}",
                    credential_env=f"{step.upper()}_KEY",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                step = kwargs["step"]
                self.calls.append(step)
                if step == "primary":
                    raise LlmError(
                        "LLM HTTP 429: quota exceeded",
                        http_status=429,
                        error_category="quota_exhausted",
                    )
                return LlmResponse(
                    provider="fake",
                    model_id="model-fallback",
                    text=json.dumps(expected, ensure_ascii=False),
                    raw={},
                )

        router = FakeRouter()
        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(router.calls, ["primary", "fallback"])
        self.assertEqual(output["analysis_flags"]["llm_route_step"], "fallback")

    def test_sample_analysis_uses_briefing_type_fixture_when_input_has_no_expected_output(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_intraday_sample_input.json")
        promoted_data = dict(fixture.data)
        promoted_data.pop("expected_analysis_output", None)
        promoted = FixtureInput(
            path=self.root / "outputs" / "generated" / "briefing_input.json",
            data=promoted_data,
        )

        output = generate_analysis_output(
            project_root=self.root,
            fixture=promoted,
            evidence_pack={},
            llm_mode="sample",
        )

        self.assertEqual(output["briefing_type"], "afternoon_intraday_briefing")
        analyst_take = output["analyst_take"]
        for field in _briefing_analysis_contract("afternoon_intraday_briefing")[
            "required_analyst_take_fields"
        ]:
            self.assertIn(field, analyst_take)

    def test_llm_check_dry_run_does_not_require_secret(self) -> None:
        with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
            code = main(["llm-check", "--briefing-type", "morning_intraday_briefing"])

        self.assertEqual(code, 0)
        self.assertIn("execution: skipped", stdout.getvalue())

    def test_parse_json_response_repairs_wrapped_json(self) -> None:
        parsed = _parse_json_response(
            "Here is the JSON:\n"
            "{\"briefing_type\":\"x\",\"analyst_take\":{\"market_character\":\"a\","
            "\"core_judgment\":\"b\"},\"narrative_blocks\":[]}\nDone"
        )

        self.assertEqual(parsed["briefing_type"], "x")

    def test_live_analysis_falls_back_after_primary_failure(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="fake",
                    model_id=f"model-{step}",
                    credential_env=f"{step.upper()}_KEY",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                if kwargs["step"] == "primary":
                    raise LlmError("primary failed")
                return LlmResponse(
                    provider="fake",
                    model_id="model-fallback",
                    text=(
                        "{\"briefing_type\":\"morning_intraday_briefing\","
                        "\"analyst_take\":{\"market_character\":\"수급 확인 장세\","
                        "\"core_judgment\":\"핵심은 백업 모델이 장중 수급과 거래대금 중심의 유효한 분석을 반환했다는 점이다.\","
                        "\"liquidity_quality\":\"외국인과 기관 수급이 동행하고 거래대금이 붙는 위치를 확인한다.\","
                        "\"sector_rotation_view\":\"반도체와 AI/HBM, 전력 인프라, CAPEX 축을 수급 검증 기준으로 둔다.\","
                        "\"program_trade_view\":\"프로그램 매매는 지수 하단을 확인하는 변수다.\","
                        "\"next_1h_checkpoints\":[\"외국인과 기관 수급 지속 여부\", \"거래대금 확산 여부\"],"
                        "\"risk_case\":\"거래대금이 둔화하고 프로그램 매매가 약해지면 장중 탄력은 약해진다.\","
                        "\"confidence\":\"medium\"},"
                        "\"narrative_blocks\":[{\"block_id\":\"opening_view\",\"role\":\"opening\","
                        "\"title\":\"장중 판단\",\"text\":\"백업 모델은 수급과 거래대금 중심으로 장중 흐름을 판단했다.\"},"
                        "{\"block_id\":\"liquidity_quality\",\"role\":\"analysis\","
                        "\"title\":\"수급의 질\",\"text\":\"외국인과 기관 수급이 동행하는지와 거래대금 확산 여부가 핵심이다.\"}]}"
                    ),
                    raw={},
                )

        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=FakeRouter(),
        )

        self.assertEqual(output["analysis_flags"]["llm_route_step"], "fallback")
        self.assertTrue(output["analysis_flags"]["fallback_used"])

    def test_afternoon_live_prompt_requires_scenario_validation(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(fixture, evidence)

        self.assertIn("morning_flow_persistence", prompt)
        self.assertIn("turnover_expansion_view", prompt)
        self.assertIn("industry_cycle_view", prompt)
        self.assertIn("CAPEX", prompt)
        self.assertIn("morning scenario remains valid", prompt)
        self.assertIn("first sentence", prompt)
        self.assertIn("morning scenario verdict", prompt)
        self.assertIn("driver", prompt)
        self.assertIn("close implication", prompt)
        self.assertIn("Leave unrelated briefing-type analyst_take fields empty", prompt)
        self.assertIn("template_like_output would be true", prompt)

    def test_afternoon_gpt_fallback_uses_compact_analysis_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        primary_prompt = _analysis_prompt(fixture, evidence)
        fallback_prompt = _analysis_prompt(
            fixture,
            evidence,
            step="fallback",
            provider="github_models_gpt",
        )

        self.assertIn("briefing_contract", primary_prompt)
        self.assertIn("analysis.afternoon.gpt_fallback.compact.v1", fallback_prompt)
        self.assertIn("decision_order", fallback_prompt)
        self.assertIn("field_quality_targets", fallback_prompt)
        self.assertIn("narrative_blocks_exact_ids", fallback_prompt)
        self.assertIn("case-specific cause and consequence", fallback_prompt)
        self.assertIn("Include the words 핵심, 수급, and 거래대금", fallback_prompt)
        self.assertIn("약해지면", fallback_prompt)
        self.assertIn("위험이 존재한다", fallback_prompt)
        self.assertNotIn("briefing_contract", fallback_prompt)

    def test_afternoon_non_gpt_fallback_keeps_standard_analysis_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(
            fixture,
            evidence,
            step="fallback",
            provider="gemini",
        )

        self.assertIn("briefing_contract", prompt)
        self.assertNotIn("analysis.afternoon.gpt_fallback.compact.v1", prompt)

    def test_afternoon_intraday_uses_compact_analysis_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_intraday_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(
            fixture,
            evidence,
            step="fallback",
            provider="github_models_gpt",
        )

        self.assertIn("analysis.afternoon_intraday.compact.v1", prompt)
        self.assertIn("afternoon_flow_persistence", prompt)
        self.assertIn("program_trade_shift", prompt)
        self.assertIn("closing_watchpoints", prompt)
        self.assertIn("CAPEX", prompt)
        self.assertIn("sector_leadership_status", prompt)
        self.assertIn("Do not return analysis_flags.template_like_output=true", prompt)
        self.assertNotIn("briefing_contract", prompt)

    def test_morning_intraday_uses_compact_analysis_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(
            fixture,
            evidence,
            step="fallback",
            provider="github_models_gpt",
        )

        self.assertIn("analysis.morning_intraday.compact.v1", prompt)
        self.assertIn("next_1h_checkpoints", prompt)
        self.assertIn("liquidity_quality", prompt)
        self.assertIn("program_trade_view", prompt)
        self.assertIn("sector_rotation_view", prompt)
        self.assertIn("CAPEX", prompt)
        self.assertIn("Do not return analysis_flags.template_like_output=true", prompt)
        self.assertNotIn("briefing_contract", prompt)

    def test_after_hours_uses_compact_analysis_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(
            fixture,
            evidence,
            step="primary",
            provider="github_models_gpt",
        )

        self.assertIn("analysis.after_hours.compact.v1", prompt)
        self.assertIn("after_hours_trigger", prompt)
        self.assertIn("next_day_strategy_change", prompt)
        self.assertIn("nxt_after_market_view", prompt)
        self.assertNotIn("briefing_contract", prompt)

    def test_after_hours_analysis_prompt_locks_trigger_scope_and_flow_claims(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = json.loads(
            _analysis_prompt(
                fixture,
                evidence,
                step="primary",
                provider="github_models_gpt",
            )
        )

        self.assertEqual(
            prompt["trigger_policy"],
            {
                "require_source_backed": True,
                "minimum_scope": "market_or_sector_material",
                "company_specific_default": "no_trigger_unless_systemic_linkage",
            },
        )
        self.assertEqual(
            prompt["fact_lock"],
            {
                "forbid_unsupported_liquidity_direction": True,
                "forbid_unsupported_program_trade_direction": True,
                "forbid_unreferenced_industry_linkage": True,
            },
        )

    def test_after_hours_analysis_prompt_prioritizes_market_material_events(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "after_hours_sample_input.json")
        evidence = {
            "as_of_kst": fixture.as_of_kst,
            "briefing_type": fixture.briefing_type,
            "verified_facts": [],
            "confirmed_events": [
                {
                    "event_id": "company-only",
                    "headline": "주권매매거래정지기간변경",
                    "source_tier": "S",
                    "verification_status": "confirmed",
                },
                {
                    "event_id": "market-policy",
                    "headline": "관계기관 합동 단일종목 레버리지 ETF 보완방안",
                    "source_tier": "S",
                    "verification_status": "confirmed",
                },
            ],
            "needs_confirmation": [],
            "unsupported_items": [],
            "source_health": {},
        }

        prompt = json.loads(
            _analysis_prompt(
                fixture,
                evidence,
                step="primary",
                provider="github_models_gpt",
            )
        )

        self.assertEqual(
            prompt["evidence_pack"]["confirmed_events"][0]["event_id"],
            "market-policy",
        )

    def test_after_hours_drops_optional_flow_fields_without_verified_fact(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 이벤트 점검 장세",
                "core_judgment": "개별 공시는 시장 전체 전략을 바꾸지 않는다.",
                "liquidity_quality": "외국인과 기관 수급은 양호한 상태를 유지한다.",
                "program_trade_view": "프로그램 매매는 정상 범위다.",
                "sector_rotation_view": "광범위한 섹터 로테이션은 관찰되지 않았다.",
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertNotIn("liquidity_quality", normalized["analyst_take"])
        self.assertNotIn("program_trade_view", normalized["analyst_take"])
        self.assertNotIn("sector_rotation_view", normalized["analyst_take"])
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_unsupported_flow_fields_dropped"]
        )
        _assert_after_hours_evidence_grounding(normalized, evidence)

    def test_after_hours_redacts_only_unsupported_flow_sentence(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 시간외 구간이다.",
                "core_judgment": (
                    "공식 정책 발표는 내일 확인 순서를 바꾸지 않는다. "
                    "수급과 매크로 변수도 안정적이어서 전략 변경은 불필요하다."
                ),
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "next_day_strategy",
                    "role": "strategy_guidance",
                    "title": "내일 점검",
                    "text": (
                        "공식 정책 발표의 실제 시장 반응을 먼저 본다. "
                        "수급은 안정적이어서 추가 대응은 필요하지 않다."
                    ),
                }
            ],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertEqual(
            normalized["analyst_take"]["core_judgment"],
            "공식 정책 발표는 내일 확인 순서를 바꾸지 않는다.",
        )
        self.assertEqual(
            normalized["narrative_blocks"][0]["text"],
            "공식 정책 발표의 실제 시장 반응을 먼저 본다.",
        )
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_unsupported_flow_text_redacted"]
        )
        _assert_after_hours_evidence_grounding(normalized, evidence)

    def test_after_hours_redacts_unsupported_flow_clause_in_single_sentence(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 시간외 구간이다.",
                "core_judgment": "공식 정책 발표의 내일 시장 전이 여부를 우선 점검한다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "analyst",
                    "title": "정책 영향",
                    "text": (
                        "공식 정책 발표의 시장 전이 여부를 우선 점검하며, "
                        "외국인과 기관 수급은 안정적이고 변동성 확대 가능성은 제한적이다."
                    ),
                }
            ],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertEqual(
            normalized["narrative_blocks"][0]["text"],
            "공식 정책 발표의 시장 전이 여부를 우선 점검하며",
        )
        _assert_after_hours_evidence_grounding(normalized, evidence)

    def test_after_hours_replaces_fully_redacted_block_with_safe_checkpoint(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 시간외 구간이다.",
                "core_judgment": "공식 정책 발표의 내일 시장 전이 여부를 우선 점검한다.",
                "next_day_checkpoints": [
                    "정책 민감 상품의 실제 시장 반응을 장전까지 확인한다.",
                    "후속 공시가 사건 범위를 넓히는지 점검한다.",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "analyst",
                    "title": "정책 영향",
                    "text": "공식 정책 발표의 내일 시장 전이 여부를 우선 점검한다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "strategy_guidance",
                    "title": "내일 점검",
                    "text": "외국인과 기관 수급은 안정적이고 변동성 확대 가능성은 제한적이다.",
                },
            ],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertEqual(
            normalized["narrative_blocks"][1]["text"],
            "정책 민감 상품의 실제 시장 반응을 장전까지 확인한다.",
        )
        _assert_after_hours_evidence_grounding(normalized, evidence)

    def test_after_hours_allows_observation_only_flow_checkpoint(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 시간외 구간이다.",
                "core_judgment": "공식 정책 발표의 내일 시장 전이 여부를 우선 점검한다.",
                "next_day_strategy_change": (
                    "내일은 관련 상품의 수급 변화와 변동성 확대 여부를 중점 점검한다."
                ),
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "analyst",
                    "title": "정책 영향",
                    "text": "공식 정책 발표의 내일 시장 전이 여부를 우선 점검한다.",
                }
            ],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertEqual(
            normalized["analyst_take"]["next_day_strategy_change"],
            "내일은 관련 상품의 수급 변화와 변동성 확대 여부를 중점 점검한다.",
        )
        _assert_after_hours_evidence_grounding(normalized, evidence)

    def test_after_hours_does_not_treat_relation_agency_as_institutional_flow(
        self,
    ) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 시간외 구간이다.",
                "core_judgment": "관계기관 합동 보완방안의 시장 전이 여부를 판단한다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "analyst",
                    "title": "정책 영향",
                    "text": (
                        "관계기관 합동 보완방안은 정책 영향 범위를 확대할 수 있다."
                    ),
                }
            ],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertEqual(
            normalized["narrative_blocks"][0]["text"],
            "관계기관 합동 보완방안은 정책 영향 범위를 확대할 수 있다.",
        )
        _assert_after_hours_evidence_grounding(normalized, evidence)

    def test_after_hours_replaces_unsupported_core_with_safe_narrative_sentence(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 시간외 구간이다.",
                "core_judgment": "수급은 안정적이어서 내일 전략 변경은 불필요하다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "analyst",
                    "title": "정책 영향",
                    "text": (
                        "공식 정책 발표는 시장 전체 전략을 바꿀 범위로 확대되지 않았다. "
                        "내일은 정책 민감 상품의 실제 반응을 관찰한다."
                    ),
                }
            ],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertEqual(
            normalized["analyst_take"]["core_judgment"],
            "공식 정책 발표는 시장 전체 전략을 바꿀 범위로 확대되지 않았다.",
        )
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_unsupported_core_replaced"]
        )
        _assert_after_hours_evidence_grounding(normalized, evidence)

    def test_after_hours_rewrites_unsupported_nxt_and_macro_views_as_observation(
        self,
    ) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "공식 정책 이벤트를 점검하는 시간외 구간이다.",
                "core_judgment": "공식 정책 변화는 내일 확인 우선순위를 바꾸는 트리거다.",
                "after_hours_trigger": "단일종목 레버리지 ETF 정책 변화",
                "nxt_after_market_view": "NXT 반응은 제한적이며 변동성 확대 신호는 미미하다.",
                "overnight_risk_view": (
                    "미국 금리와 달러 환율 변동성은 존재하지만 "
                    "한국 증시 영향은 제한적이다."
                ),
                "what_to_watch": ["NXT 지수 및 선물 흐름 확인"],
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        normalized = _ground_after_hours_analysis(parsed, evidence)

        self.assertEqual(
            normalized["analyst_take"]["nxt_after_market_view"],
            "NXT 반응은 실제 체결과 거래대금 변화로 검증한다.",
        )
        self.assertEqual(
            normalized["analyst_take"]["overnight_risk_view"],
            "미국 선물·환율·금리 변화가 시간외 트리거와 충돌하는지는 장전까지 관찰한다.",
        )
        self.assertEqual(
            normalized["analyst_take"]["what_to_watch"],
            ["NXT 시장 및 선물 흐름 확인"],
        )
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_unverified_market_views_reframed"]
        )

    def test_after_hours_rejects_flow_direction_in_core_without_verified_fact(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 이벤트 점검 장세",
                "core_judgment": "외국인과 기관 수급은 안정적이어서 시장 충격이 제한된다.",
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        with self.assertRaises(AnalysisGenerationError) as context:
            _assert_after_hours_evidence_grounding(parsed, evidence)
        self.assertIn(
            "analyst_take.core_judgment",
            str(context.exception),
        )
        self.assertIn("수급/안정", str(context.exception))

    def test_after_hours_rejects_generic_flow_direction_without_verified_fact(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 이벤트 점검 장세",
                "core_judgment": "수급과 매크로 변수가 안정적이어서 전략 변경은 불필요하다.",
                "confidence": "medium",
            },
            "narrative_blocks": [],
        }
        evidence = {
            "verified_facts": [],
            "confirmed_events": [],
            "needs_confirmation": [],
        }

        with self.assertRaisesRegex(
            AnalysisGenerationError,
            "unsupported after-hours flow direction",
        ):
            _assert_after_hours_evidence_grounding(parsed, evidence)

    def test_morning_live_prompt_requires_opening_direction_and_checkpoints(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(fixture, evidence)

        self.assertIn("opening_direction", prompt)
        self.assertIn("overnight_to_korea_link", prompt)
        self.assertIn("opening_30min_check", prompt)
        self.assertIn("first-30-minute", prompt)
        self.assertIn("공식 데이터 부족", prompt)
        self.assertIn("판단 유보", prompt)

    def test_morning_gpt_primary_uses_compact_analysis_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(
            fixture,
            evidence,
            step="primary",
            provider="github_models_gpt",
        )

        self.assertIn("analysis.morning.gpt_primary.compact.v1", prompt)
        self.assertIn("Korea-open", prompt)
        self.assertIn("opening_30min_check", prompt)
        self.assertIn("source_gap_translation", prompt)
        self.assertIn("첫 30분 수급으로 검증할 변수", prompt)
        self.assertNotIn("briefing_contract", prompt)

    def test_morning_gemini_fallback_uses_compact_analysis_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        prompt = _analysis_prompt(
            fixture,
            evidence,
            step="fallback",
            provider="gemini",
        )

        self.assertIn("analysis.morning.gpt_primary.compact.v1", prompt)
        self.assertIn("opening_30min_check", prompt)
        self.assertIn("source_gap_translation", prompt)
        self.assertNotIn("briefing_contract", prompt)

    def test_morning_live_analysis_strips_unrelated_briefing_fields(self) -> None:
        parsed = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "장전 수급 검증 장세",
                "core_judgment": "장전 핵심은 해외 변수를 한국장 첫 30분 수급과 거래대금으로 검증하는 것이다.",
                "overnight_to_korea_link": "해외 변수는 한국장 위험선호를 약하게 만들 수 있다.",
                "what_changed_since_close": "전일 마감 이후 매크로 부담이 커졌다.",
                "liquidity_quality": "외국인과 기관의 초반 동행 여부가 중요하다.",
                "sector_rotation_view": "섹터 반응은 반도체와 방어주 사이에서 갈릴 수 있다.",
                "program_trade_view": "프로그램 매매 방향은 지수 하단 확인 변수다.",
                "opening_30min_check": ["외국인 선물 방향", "거래대금 확산 여부"],
                "risk_case": "초반 거래대금이 약해지면 출발 판단은 방어적으로 전환된다.",
                "weekly_market_structure": "주간 필드는 제거돼야 한다.",
                "after_hours_trigger": "시간외 필드는 제거돼야 한다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "opening_direction",
                    "role": "opening",
                    "title": "출발 방향",
                    "text": "한국장은 첫 30분 수급으로 방향을 확인한다.",
                },
                {
                    "block_id": "overnight_to_korea_link",
                    "role": "analysis",
                    "title": "해외 변수",
                    "text": "해외 변수는 한국장 초반 위험선호에 연결된다.",
                },
                {
                    "block_id": "opening_30min_check",
                    "role": "checkpoints",
                    "title": "첫 30분",
                    "text": "외국인 선물과 거래대금 확산을 본다.",
                },
            ],
        }

        normalized = _normalize_live_analysis(parsed, "morning_briefing")

        analyst_take = normalized["analyst_take"]
        self.assertIn("opening_30min_check", analyst_take)
        self.assertIn("overnight_to_korea_link", analyst_take)
        self.assertNotIn("weekly_market_structure", analyst_take)
        self.assertNotIn("after_hours_trigger", analyst_take)

    def test_morning_live_analysis_repairs_missing_flow_fields_when_context_is_specific(self) -> None:
        parsed = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "장전 수급 검증 장세",
                "core_judgment": (
                    "오늘 출발 방향은 해외 변수보다 첫 30분 수급과 거래대금이 "
                    "위험선호를 확인하는 선택적 검증 장세다."
                ),
                "overnight_to_korea_link": "해외 변수는 한국장 초반 외국인 선물 흐름에 연결된다.",
                "what_changed_since_close": "전일 마감 이후 매크로와 지정학 변수가 출발 부담으로 남았다.",
                "what_to_watch": ["외국인 선물 방향", "거래대금 확산 여부"],
                "risk_case": "초반 프로그램 매매가 약해지면 출발 판단은 방어적으로 전환된다.",
                "confidence": "medium",
            },
            "analysis_flags": {"template_like_output": False},
            "narrative_blocks": [
                {
                    "block_id": "opening_direction",
                    "role": "opening",
                    "title": "출발 방향",
                    "text": "한국장은 첫 30분 수급과 거래대금으로 출발 방향을 확인한다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "morning_briefing")
        analyst_take = normalized["analyst_take"]

        self.assertIn("수급", analyst_take["liquidity_quality"])
        self.assertIn("반도체", analyst_take["sector_rotation_view"])
        self.assertIn("프로그램", analyst_take["program_trade_view"])
        self.assertEqual(
            analyst_take["opening_30min_check"],
            ["외국인 선물 방향", "거래대금 확산 여부"],
        )
        self.assertTrue(normalized["analysis_flags"]["morning_quality_signal_normalized"])
        self.assertTrue(normalized["analysis_flags"]["has_liquidity_quality_view"])
        self.assertTrue(normalized["analysis_flags"]["has_program_trade_view"])
        _assert_briefing_analysis_contract(normalized, "morning_briefing")

    def test_morning_template_false_positive_stays_rejected_when_generic(self) -> None:
        parsed = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "장전 점검 장세",
                "core_judgment": "오늘은 여러 변수를 차례대로 점검하는 흐름이다.",
                "overnight_to_korea_link": "해외 변수는 장 초반 분위기에 영향을 줄 수 있다.",
                "what_changed_since_close": "전일 마감 이후 일부 변수가 추가됐다.",
                "liquidity_quality": "초반 흐름을 본다.",
                "sector_rotation_view": "섹터 반응을 본다.",
                "program_trade_view": "프로그램 매매를 본다.",
                "opening_30min_check": ["초반 방향", "시장 반응"],
                "risk_case": "분위기가 약해지면 조정될 수 있다.",
                "confidence": "medium",
            },
            "analysis_flags": {"template_like_output": True},
            "narrative_blocks": [
                {
                    "block_id": "opening_direction",
                    "role": "opening",
                    "title": "출발 방향",
                    "text": "여러 변수를 종합해 출발 방향을 본다.",
                },
                {
                    "block_id": "overnight_to_korea_link",
                    "role": "analysis",
                    "title": "해외 변수",
                    "text": "해외 변수는 장 초반 분위기에 영향을 줄 수 있다.",
                },
                {
                    "block_id": "opening_30min_check",
                    "role": "checkpoints",
                    "title": "첫 30분",
                    "text": "초반 시장 반응을 본다.",
                },
            ],
        }

        normalized = _normalize_live_analysis(parsed, "morning_briefing")

        self.assertTrue(normalized["analysis_flags"]["template_like_output"])
        with self.assertRaisesRegex(AnalysisGenerationError, "template_like_output=true"):
            _assert_briefing_analysis_contract(normalized, "morning_briefing")

    def test_morning_clears_template_flag_when_opening_checks_are_case_specific(self) -> None:
        payload = {
            "briefing_type": "morning_briefing",
            "analyst_take": {
                "market_character": "공시 이벤트를 개장 수급으로 검증하는 선택적 흐름 장세",
                "core_judgment": (
                    "개별 공시 영향은 개장 수급과 거래대금 확산 여부가 방향을 가른다."
                ),
                "overnight_to_korea_link": "해외 변수는 개장 반응으로 연결해 판단한다.",
                "what_changed_since_close": "장마감 이후 공식 공시가 추가됐다.",
                "liquidity_quality": "외국인과 기관의 초반 동행 여부를 본다.",
                "sector_rotation_view": "ETF 동반 여부로 섹터 전이를 검증한다.",
                "program_trade_view": "프로그램 매매 방향은 개장 이후 확인한다.",
                "opening_30min_check": [
                    "외국인과 기관 수급 동행 여부",
                    "개장 거래대금의 ETF 확산 여부",
                ],
                "risk_case": "수급이 약해지면 선택적 흐름 판단도 약화된다.",
                "confidence": "medium",
            },
            "analysis_flags": {"template_like_output": True},
            "narrative_blocks": [
                {
                    "block_id": "opening_direction",
                    "role": "opening",
                    "title": "출발 방향",
                    "text": "개별 공시 반응을 개장 수급으로 검증한다.",
                },
                {
                    "block_id": "overnight_to_korea_link",
                    "role": "analysis",
                    "title": "해외 변수",
                    "text": "해외 변수는 개장 거래대금과 함께 판단한다.",
                },
                {
                    "block_id": "opening_30min_check",
                    "role": "checkpoints",
                    "title": "개장 점검",
                    "text": "외국인·기관 동행과 ETF 확산 여부를 확인한다.",
                },
            ],
        }

        normalized = _normalize_live_analysis(payload, "morning_briefing")

        self.assertFalse(normalized["analysis_flags"]["template_like_output"])
        self.assertTrue(
            normalized["analysis_flags"]["template_like_output_auto_corrected"]
        )

    def test_after_hours_backfills_missing_market_character_without_new_fact(self) -> None:
        payload = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "core_judgment": "공식 정책 이벤트의 시장 전이 여부를 내일 확인한다.",
                "after_hours_trigger": "공식 정책 이벤트",
                "next_day_strategy_change": "정책 민감 상품의 실제 반응을 우선 본다.",
                "nxt_after_market_view": "NXT 반응은 실제 체결로 검증한다.",
                "overnight_risk_view": "장전 해외 변수의 충돌 여부를 관찰한다.",
                "next_day_checkpoints": [
                    "정책 민감 상품의 실제 반응",
                    "후속 공시의 사건 범위",
                ],
                "risk_case": "시장 반응이 약해지면 트리거 판단도 약화된다.",
                "confidence": "medium",
            },
            "analysis_flags": {"template_like_output": False},
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "trigger",
                    "title": "시간외 판단",
                    "text": "공식 정책 이벤트의 시장 전이 여부를 판단한다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "strategy",
                    "title": "내일 점검",
                    "text": "정책 민감 상품의 실제 반응을 우선 본다.",
                },
            ],
        }

        normalized = _normalize_live_analysis(payload, "after_hours_briefing")

        self.assertEqual(
            normalized["analyst_take"]["market_character"],
            "공식 시간외 이벤트의 시장·섹터 전이를 점검하는 장후 구간",
        )
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_market_character_backfilled"]
        )

    def test_morning_intraday_live_analysis_normalizes_industry_linkage(self) -> None:
        payload = {
            "briefing_type": "morning_intraday_briefing",
            "analyst_take": {
                "market_character": "장중 수급 중심 확인 장세",
                "core_judgment": "장 초반 특정 테마 중심으로 움직임이 제한적이다.",
                "liquidity_quality": "외국인과 기관 수급은 동행하지만 거래대금 확산은 아직 선별적이다.",
                "sector_rotation_view": "섹터 흐름은 일부 테마에 머물러 지속성 검증이 필요하다.",
                "program_trade_view": "프로그램 매매는 지수 하단을 지지하는 변수다.",
                "what_to_watch": [
                    "외국인과 기관 동반 순매수 지속 여부",
                    "거래대금이 대형주 밖으로 확산되는지",
                    "반도체 및 AI 관련 밸류체인과 이차전지 등 주요 업종 내에서 뚜렷한 주도권이 확립되지 않은 채 실적 모멘텀과 정책 수혜 기대감이 유효한 업종 위주로 빠른 순환매가 전개되는지",
                ],
                "risk_case": "프로그램 매도세가 커질 경우 장중 탄력은 낮아질 수 있다.",
                "weekly_market_structure": "주간 필드는 제거돼야 한다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "opening_view",
                    "role": "opening",
                    "title": "장중 판단",
                    "text": "장중 판단은 뉴스보다 실제 수급과 거래대금이 붙는 위치로 본다.",
                },
                {
                    "block_id": "liquidity_quality",
                    "role": "analysis",
                    "title": "수급의 질",
                    "text": "외국인과 기관 수급이 동행하지만 거래대금 확산은 선별적이다.",
                },
            ],
            "analysis_flags": {"template_like_output": False},
        }

        normalized = _normalize_live_analysis(payload, "morning_intraday_briefing")
        analyst_take = normalized["analyst_take"]

        self.assertIn("반도체", analyst_take["sector_rotation_view"])
        self.assertIn("AI/HBM", analyst_take["sector_rotation_view"])
        self.assertIn("CAPEX", analyst_take["sector_rotation_view"])
        self.assertIn("검증 기준", analyst_take["sector_rotation_view"])
        self.assertIn("핵심은 장중 수급과 거래대금", analyst_take["core_judgment"])
        self.assertIn("약해지면", analyst_take["risk_case"])
        self.assertIn("전환", analyst_take["risk_case"])
        self.assertTrue(
            normalized["analysis_flags"]["morning_intraday_quality_signal_normalized"]
        )
        self.assertEqual(
            analyst_take["next_1h_checkpoints"][:2],
            ["외국인과 기관 동반 순매수 지속 여부", "거래대금이 대형주 밖으로 확산되는지"],
        )
        self.assertTrue(all(len(item) <= 80 for item in analyst_take["next_1h_checkpoints"]))
        self.assertNotIn("weekly_market_structure", analyst_take)
        _assert_briefing_analysis_contract(normalized, "morning_intraday_briefing")

        structured = {
            "briefing_type": "morning_intraday_briefing",
            "purpose": "오전 장중 실제 수급과 거래대금, ETF, 프로그램 매매로 현재 시장을 판단한다.",
            "reader_question": "오전장에서는 실제 돈이 어디로 들어가고 있나?",
            "one_line": analyst_take["core_judgment"],
            "market_character": analyst_take["market_character"],
            "analyst_take": analyst_take,
            "narrative_blocks": normalized["narrative_blocks"],
            "risk_notes": [analyst_take["risk_case"]],
            "source_refs": [{"source": "fixture"}],
            "judgment_refs": [{"judgment_id": "sector_rotation_view"}],
            "telegram": {
                "max_parts": 2,
                "parts": [
                    "장중 판단은 수급과 거래대금, ETF, 프로그램 매매가 만든 구조로 본다.\n\n"
                    + analyst_take["sector_rotation_view"]
                    + "\n\n외국인과 기관 수급이 약해지면 장중 탄력은 약해진다."
                ],
            },
            "quality_flags": {"template_like_output": False},
        }
        professional = evaluate_professional_quality(structured, {})

        self.assertGreaterEqual(professional["score"], 88)
        self.assertNotIn("weak_industry_linkage", professional["issue_codes"])

    def test_morning_intraday_final_contract_requires_industry_verification_lens(self) -> None:
        contract = _final_writing_contract("morning_intraday_briefing")

        contract_text = json.dumps(contract, ensure_ascii=False)
        self.assertIn("real money", contract["opening"])
        self.assertIn("CAPEX", contract_text)
        self.assertIn("next verification axis", contract_text)

    def test_afternoon_intraday_final_contract_requires_industry_lens(self) -> None:
        contract = _final_writing_contract("afternoon_intraday_briefing")

        contract_text = json.dumps(contract, ensure_ascii=False)
        self.assertIn("late-session", contract["opening"])
        self.assertIn("CAPEX", contract_text)
        self.assertIn("supply chain", contract_text)
        self.assertIn("verification axis", contract_text)

    def test_morning_live_analysis_missing_opening_check_uses_fallback(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="fake",
                    model_id=f"model-{step}",
                    credential_env=f"{step.upper()}_KEY",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                if kwargs["step"] == "primary":
                    text = (
                        "{\"briefing_type\":\"morning_briefing\","
                        "\"analyst_take\":{\"market_character\":\"장전 수급 검증 장세\","
                        "\"core_judgment\":\"첫 30분 체크포인트가 빠진 응답이다.\"},"
                        "\"narrative_blocks\":[{\"block_id\":\"opening_direction\",\"role\":\"opening\","
                        "\"title\":\"출발\",\"text\":\"체크포인트가 빠졌다.\"}]}"
                    )
                else:
                    text = _valid_morning_analysis_json()
                return LlmResponse(provider="fake", model_id="model", text=text, raw={})

        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=FakeRouter(),
        )

        self.assertEqual(output["analysis_flags"]["llm_route_step"], "fallback")
        self.assertEqual(len(output["analyst_take"]["opening_30min_check"]), 2)

    def test_morning_live_analysis_uses_gpt_primary_compact_prompt(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def __init__(self):
                self.prompt = ""

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="github_models_gpt",
                    model_id="openai/gpt-4.1",
                    credential_env="GITHUB_MODELS_TOKEN",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                self.prompt = prompt
                return LlmResponse(
                    provider="github_models_gpt",
                    model_id="openai/gpt-4.1",
                    text=_valid_morning_analysis_json(),
                    raw={},
                )

        router = FakeRouter()
        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(output["analysis_flags"]["llm_route_step"], "primary")
        self.assertIn("analysis.morning.gpt_primary.compact.v1", router.prompt)

    def test_morning_template_flag_false_positive_is_corrected(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="github_models_gpt",
                    model_id="openai/gpt-4.1",
                    credential_env="GITHUB_MODELS_TOKEN",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                return LlmResponse(
                    provider="github_models_gpt",
                    model_id="openai/gpt-4.1",
                    text=_valid_morning_analysis_json(template_like=True),
                    raw={},
                )

        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=FakeRouter(),
        )

        self.assertFalse(output["analysis_flags"]["template_like_output"])
        self.assertTrue(output["analysis_flags"]["template_like_output_auto_corrected"])

    def test_morning_intraday_template_flag_false_positive_is_corrected(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "intraday_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="github_models_gpt",
                    model_id="openai/gpt-4.1-mini",
                    credential_env="GITHUB_MODELS_TOKEN",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                return LlmResponse(
                    provider="github_models_gpt",
                    model_id="openai/gpt-4.1-mini",
                    text=_valid_morning_intraday_analysis_json(template_like=True),
                    raw={},
                )

        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=FakeRouter(),
        )

        self.assertFalse(output["analysis_flags"]["template_like_output"])
        self.assertTrue(output["analysis_flags"]["template_like_output_auto_corrected"])

    def test_morning_live_analysis_raw_label_uses_fallback(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "morning_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def __init__(self):
                self.calls = 0

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="fake",
                    model_id=f"model-{step}",
                    credential_env=f"{step.upper()}_KEY",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                self.calls += 1
                if kwargs["step"] == "primary":
                    text = _valid_morning_analysis_json(
                        risk_case="공식 데이터 부족으로 추가 확인 필요."
                    )
                else:
                    text = _valid_morning_analysis_json()
                return LlmResponse(provider="fake", model_id="model", text=text, raw={})

        router = FakeRouter()
        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(router.calls, 2)
        self.assertEqual(output["analysis_flags"]["llm_route_step"], "fallback")
        self.assertNotIn("추가 확인 필요", str(output))

    def test_afternoon_live_analysis_strips_unrelated_briefing_fields(self) -> None:
        parsed = {
            "briefing_type": "afternoon_briefing",
            "analyst_take": {
                "market_character": "오전 시나리오 검증 장세",
                "core_judgment": "오전 시나리오는 부분 유효하지만 거래대금 확산은 제한적이다.",
                "morning_flow_persistence": "오전 반도체 중심 흐름은 유지된다.",
                "turnover_expansion_view": "거래대금은 주도 섹터에 편중됐다.",
                "industry_cycle_view": "반도체 수급은 CAPEX와 공급망 민감도를 통해 오후장 판단에 연결된다.",
                "program_trade_view": "프로그램 매매는 지수 하단을 받친다.",
                "weekly_market_structure": "주간 필드는 오후 브리핑에서 제거돼야 한다.",
                "monthly_market_structure": "월간 필드는 오후 브리핑에서 제거돼야 한다.",
                "after_hours_trigger": "시간외 필드는 오후 브리핑에서 제거돼야 한다.",
            },
            "narrative_blocks": [
                {
                    "block_id": "morning_scenario_validation",
                    "role": "opening",
                    "title": "오전 시나리오 검증",
                    "text": "오전 시나리오는 수급 지속성으로 부분 유효하다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_briefing")

        analyst_take = normalized["analyst_take"]
        self.assertIn("morning_flow_persistence", analyst_take)
        self.assertIn("turnover_expansion_view", analyst_take)
        self.assertIn("industry_cycle_view", analyst_take)
        self.assertNotIn("weekly_market_structure", analyst_take)
        self.assertNotIn("monthly_market_structure", analyst_take)
        self.assertNotIn("after_hours_trigger", analyst_take)

    def test_afternoon_live_analysis_backfills_required_quality_fields(self) -> None:
        parsed = {
            "briefing_type": "afternoon_briefing",
            "analyst_take": {
                "market_character": "오전 시나리오 검증 장세",
                "core_judgment": "오후 판단은 수급과 거래대금 지속성으로 오전 시나리오를 다시 검증하는 구간이다.",
            },
            "narrative_blocks": [
                {
                    "block_id": "morning_scenario_validation",
                    "role": "opening",
                    "title": "오전 시나리오 검증",
                    "text": "오후장은 오전 시나리오의 지속성을 수급으로 확인하는 구간이다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_briefing")
        _assert_briefing_analysis_contract(normalized, "afternoon_briefing")

        analyst_take = normalized["analyst_take"]
        for field in (
            "morning_flow_persistence",
            "liquidity_quality",
            "turnover_expansion_view",
            "sector_rotation_view",
            "program_trade_view",
            "industry_cycle_view",
            "afternoon_strategy_points",
            "closing_watchpoints",
            "risk_case",
            "confidence",
        ):
            self.assertIn(field, analyst_take)
        self.assertTrue(normalized["analysis_flags"]["afternoon_quality_signal_normalized"])

    def test_afternoon_intraday_contract_and_backfill_required_quality_fields(self) -> None:
        parsed = {
            "briefing_type": "afternoon_intraday_briefing",
            "analyst_take": {
                "market_character": "마감 전 수급 확인 장세",
                "core_judgment": "장마감 전 판단은 오후 수급과 거래대금이 유지되는지에 달려 있다.",
            },
            "narrative_blocks": [
                {
                    "block_id": "closing_flow_check",
                    "role": "opening",
                    "title": "마감 전 수급",
                    "text": "마감 전 수급 지속성을 확인한다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_intraday_briefing")
        _assert_briefing_analysis_contract(normalized, "afternoon_intraday_briefing")

        analyst_take = normalized["analyst_take"]
        for field in (
            "liquidity_quality",
            "sector_rotation_view",
            "program_trade_view",
            "afternoon_flow_persistence",
            "program_trade_shift",
            "sector_leadership_status",
            "closing_watchpoints",
            "risk_case",
            "confidence",
        ):
            self.assertIn(field, analyst_take)
        self.assertGreaterEqual(len(analyst_take["closing_watchpoints"]), 2)
        self.assertIn("CAPEX", analyst_take["sector_rotation_view"])
        self.assertIn("공급망", analyst_take["sector_leadership_status"])
        self.assertTrue(
            normalized["analysis_flags"]["afternoon_intraday_quality_signal_normalized"]
        )

    def test_afternoon_intraday_normalizes_weak_industry_linkage(self) -> None:
        parsed = {
            "briefing_type": "afternoon_intraday_briefing",
            "analyst_take": {
                "market_character": "장마감 전 수급 지속성 확인 장세",
                "core_judgment": "오후장중 판단은 외국인과 기관 수급, 거래대금, 프로그램 매매가 마감 전까지 유지되는지에 달려 있다.",
                "liquidity_quality": "외국인과 기관의 동행 여부가 수급의 질을 결정한다.",
                "sector_rotation_view": "주도 섹터는 아직 선별적이다.",
                "program_trade_view": "프로그램 매매는 지수 하단을 방어하는지 확인해야 한다.",
                "afternoon_flow_persistence": "오후 수급은 거래대금이 유지될 때만 이어진다.",
                "program_trade_shift": "프로그램 매매 전환이 마감 전 방향을 바꿀 수 있다.",
                "sector_leadership_status": "주도 섹터의 지속성은 아직 검증 대상이다.",
                "closing_watchpoints": [
                    "마감 전 프로그램 매매 방향",
                    "주도 섹터 거래대금 유지",
                ],
                "risk_case": "프로그램 매매가 약해지고 거래대금이 둔화하면 마감 전 판단은 약해진다.",
                "confidence": "medium",
            },
            "analysis_flags": {
                "template_like_output": False,
                "has_liquidity_quality_view": True,
                "has_program_trade_view": True,
            },
            "narrative_blocks": [
                {
                    "block_id": "closing_flow_check",
                    "role": "opening",
                    "title": "마감 전 수급",
                    "text": "마감 전 수급과 거래대금 지속성을 확인한다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_intraday_briefing")

        analyst_take = normalized["analyst_take"]
        self.assertIn("CAPEX", analyst_take["sector_rotation_view"])
        self.assertIn("공급망", analyst_take["sector_leadership_status"])

    def test_afternoon_intraday_clears_case_specific_template_false_positive(self) -> None:
        parsed = {
            "briefing_type": "afternoon_intraday_briefing",
            "analyst_take": {
                "market_character": "마감 전 수급 지속성 점검 구간",
                "core_judgment": (
                    "마감 판단은 뉴스보다 수급, 거래대금, 프로그램 매매가 동시에 유지되는지에 달려 있으며 "
                    "KOSPI 주도 섹터의 거래대금 확산이 이어지면 종가 방어력이 남아 있다."
                ),
                "liquidity_quality": "외국인과 기관 수급이 특정 섹터 거래대금과 같이 움직이는지가 핵심이다.",
                "sector_rotation_view": "ETF와 AI/HBM, CAPEX 관련 섹터의 거래대금 지속성을 본다.",
                "program_trade_view": "프로그램 매매가 매수 우위에서 매도 전환으로 바뀌는지가 마감 리스크다.",
                "afternoon_flow_persistence": "오후 수급은 거래대금이 줄지 않을 때만 마감까지 신뢰할 수 있다.",
                "program_trade_shift": "프로그램 매매 전환은 마감 방향을 바꾸는 1차 신호다.",
                "sector_leadership_status": "주도 섹터가 좁아지면 상승의 질은 약해진다.",
                "closing_watchpoints": [
                    "마감 전 프로그램 매매가 매도 전환되는지 확인",
                    "주도 섹터 거래대금이 KOSDAQ까지 확산되는지 확인",
                ],
                "risk_case": "거래대금이 둔화되고 프로그램 매매가 매도 전환되면 마감 판단은 약해진다.",
                "confidence": "medium",
            },
            "analysis_flags": {
                "template_like_output": True,
                "has_liquidity_quality_view": True,
                "has_program_trade_view": True,
            },
            "narrative_blocks": [
                {
                    "block_id": "closing_flow_check",
                    "role": "opening",
                    "title": "마감 수급 점검",
                    "text": "마감 전에는 수급과 거래대금이 함께 유지되는지가 방향을 결정한다.",
                },
                {
                    "block_id": "liquidity_quality",
                    "role": "analysis",
                    "title": "수급의 질",
                    "text": "외국인과 기관 수급이 ETF와 주도 섹터 거래대금으로 연결되는지 확인한다.",
                },
                {
                    "block_id": "close_checkpoints",
                    "role": "checkpoints",
                    "title": "마감 체크포인트",
                    "text": "프로그램 매매 전환과 KOSPI/KOSDAQ 거래대금 확산 여부를 본다.",
                },
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_intraday_briefing")
        _assert_briefing_analysis_contract(normalized, "afternoon_intraday_briefing")

        self.assertFalse(normalized["analysis_flags"]["template_like_output"])
        self.assertTrue(
            normalized["analysis_flags"]["template_like_output_auto_corrected"]
        )

    def test_afternoon_intraday_template_false_positive_still_rejected_when_generic(self) -> None:
        parsed = {
            "briefing_type": "afternoon_intraday_briefing",
            "analyst_take": {
                "market_character": "마감 점검",
                "core_judgment": "시장을 보고 판단한다.",
                "risk_case": "상황이 바뀌면 조심한다.",
                "confidence": "medium",
            },
            "analysis_flags": {
                "template_like_output": True,
                "has_liquidity_quality_view": True,
                "has_program_trade_view": True,
            },
            "narrative_blocks": [
                {
                    "block_id": "closing_flow_check",
                    "role": "opening",
                    "title": "마감",
                    "text": "마감 상황을 본다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_intraday_briefing")

        self.assertTrue(normalized["analysis_flags"]["template_like_output"])
        with self.assertRaises(Exception):
            _assert_briefing_analysis_contract(normalized, "afternoon_intraday_briefing")

    def test_after_hours_normalization_does_not_create_missing_trigger(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 조건부 트리거 점검",
                "core_judgment": "시간외 변화가 내일 장전 검증 순서를 바꿀 수 있는지 판단한다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "title": "시간외",
                    "text": "시간외 트리거 여부를 내부적으로 점검한다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "title": "내일 전략",
                    "text": "내일 전략 변화가 확인될 때만 별도 브리핑 후보로 둔다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")
        _assert_briefing_analysis_contract(normalized, "after_hours_briefing")

        analyst_take = normalized["analyst_take"]
        self.assertNotIn("after_hours_trigger", analyst_take)
        self.assertNotIn("next_day_strategy_change", analyst_take)
        self.assertNotIn("next_day_checkpoints", analyst_take)

    def test_after_hours_normalization_promotes_existing_watch_items_only_when_trigger_exists(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 조건부 트리거 점검",
                "core_judgment": "시간외 거래대금 변화가 내일 장전 검증 순서를 바꿀 수 있다.",
                "after_hours_trigger": "공시와 시간외 거래대금이 같은 업종에 집중됐다.",
                "what_to_watch": [
                    "장전 호가가 시간외 반응을 이어받는지",
                    "첫 30분 거래대금이 같은 업종에 붙는지",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "title": "시간외",
                    "text": "시간외 트리거를 내일 장전 수급으로 확인한다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "title": "내일 전략",
                    "text": "장전 호가와 첫 30분 거래대금으로 트리거 지속성을 검증한다.",
                },
            ],
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")
        _assert_briefing_analysis_contract(normalized, "after_hours_briefing")

        analyst_take = normalized["analyst_take"]
        self.assertEqual(
            analyst_take["next_day_checkpoints"],
            [
                "장전 호가가 시간외 반응을 이어받는지",
                "첫 30분 거래대금이 같은 업종에 붙는지",
            ],
        )
        self.assertTrue(normalized["analysis_flags"]["after_hours_quality_signal_normalized"])

    def test_after_hours_template_false_positive_cleared_for_case_specific_trigger(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 조건부 트리거 점검",
                "core_judgment": (
                    "시간외 트리거는 NXT 거래대금과 장전 우선순위 검증으로 이어질 수 있는 "
                    "조건부 변수이며, 수급과 거래대금 확인 없이는 방향을 단정하지 않는다."
                ),
                "after_hours_trigger": "NXT 시간외 거래대금이 특정 업종에 집중된 조건부 변화",
                "next_day_strategy_change": (
                    "내일 장전에는 가격 등락보다 첫 30분 거래대금과 외국인 수급 지속성을 먼저 확인한다."
                ),
                "nxt_after_market_view": "NXT 반응은 거래대금 동반 여부로 신호의 질을 판단한다.",
                "overnight_risk_view": "미국 선물과 환율이 같은 방향으로 흔들리는지 장전까지 확인한다.",
                "next_day_checkpoints": [
                    "장전 호가와 첫 30분 거래대금이 같은 업종에 붙는지",
                    "외국인 수급과 프로그램 매매가 시간외 반응을 이어받는지",
                ],
                "risk_case": (
                    "다만 NXT 거래대금이 약해지거나 환율이 위험 선호를 훼손하면 "
                    "시간외 트리거의 우선순위는 낮아진다."
                ),
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "title": "시간외 트리거",
                    "text": "NXT 시간외 거래대금 집중은 장전 우선순위를 바꿀 수 있는 조건부 트리거다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "title": "내일 전략 변화",
                    "text": "내일은 첫 30분 거래대금, 외국인 수급, 프로그램 매매 순서로 신호를 검증한다.",
                },
            ],
            "analysis_flags": {"template_like_output": True},
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")
        _assert_briefing_analysis_contract(normalized, "after_hours_briefing")

        self.assertFalse(normalized["analysis_flags"]["template_like_output"])
        self.assertTrue(
            normalized["analysis_flags"]["template_like_output_auto_corrected"]
        )
        self.assertEqual(
            normalized["analyst_take"]["after_hours_trigger"],
            "NXT 시간외 거래대금이 특정 업종에 집중된 조건부 변화",
        )

    def test_after_hours_template_like_output_still_rejected_when_generic(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 점검",
                "core_judgment": "시간외 상황을 점검한다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "title": "시간외",
                    "text": "시간외를 점검한다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "title": "내일",
                    "text": "내일 확인한다.",
                },
            ],
            "analysis_flags": {"template_like_output": True},
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")

        self.assertTrue(normalized["analysis_flags"]["template_like_output"])
        with self.assertRaises(Exception):
            _assert_briefing_analysis_contract(normalized, "after_hours_briefing")

    def test_after_hours_no_trigger_drops_trigger_only_fields(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 트리거 부재",
                "core_judgment": (
                    "시간외 트리거는 NXT 거래대금과 장전 우선순위 측면에서 뚜렷하지 않다."
                ),
                "next_day_strategy_change": "내일 전략 변화는 없다.",
                "nxt_after_market_view": "NXT 시간외 반응은 제한적이다.",
                "overnight_risk_view": "해외 변수 영향은 장전까지 본다.",
                "next_day_checkpoints": ["장전 호가", "첫 30분 거래대금"],
                "risk_case": "다만 환율이 흔들리면 재검증한다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "title": "시간외 트리거",
                    "text": "시간외 트리거는 장전 우선순위를 바꿀 정도로 확대되지 않았다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "title": "내일 전략 변화",
                    "text": "내일은 기존 장전 점검 순서를 유지하고 수급과 거래대금을 확인한다.",
                },
            ],
            "analysis_flags": {"template_like_output": False},
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")
        _assert_briefing_analysis_contract(normalized, "after_hours_briefing")

        analyst_take = normalized["analyst_take"]
        self.assertNotIn("next_day_strategy_change", analyst_take)
        self.assertNotIn("nxt_after_market_view", analyst_take)
        self.assertNotIn("overnight_risk_view", analyst_take)
        self.assertNotIn("next_day_checkpoints", analyst_take)
        self.assertNotIn("risk_case", analyst_take)
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_no_trigger_fields_dropped"]
        )

    def test_after_hours_no_change_verdict_clears_trigger_fields(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 정책 이벤트 점검 장세",
                "core_judgment": (
                    "정책 발표의 시장 전반 파급은 제한적이어서 내일 전략 변경은 불필요하다."
                ),
                "after_hours_trigger": "단일종목 레버리지 ETF 정책 발표",
                "next_day_strategy_change": "기존 장전 점검 전략을 유지한다.",
                "nxt_after_market_view": "NXT 반응을 장전까지 본다.",
                "overnight_risk_view": "해외 변수는 장전까지 본다.",
                "next_day_checkpoints": ["ETF 반응", "시장 전체 거래대금"],
                "risk_case": "정책 파급이 확대되면 다시 판단한다.",
                "what_to_watch": [
                    "정책 발표가 ETF 시장 전반으로 확산되는지",
                    "장전 거래대금이 정책 민감 상품에 집중되는지",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "title": "시간외 판단",
                    "text": "정책 발표는 내일 전략을 바꿀 시장성 트리거로 확대되지 않았다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "title": "내일 전략",
                    "text": "기존 장전 점검 순서를 유지한다.",
                },
            ],
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")

        self.assertNotIn("after_hours_trigger", normalized["analyst_take"])
        self.assertNotIn("next_day_strategy_change", normalized["analyst_take"])
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_no_trigger_fields_dropped"]
        )

    def test_after_hours_no_change_aligns_trigger_like_narrative_with_no_send_verdict(
        self,
    ) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "정책 변화가 단기 변동성 요인인 장후 구간",
                "core_judgment": (
                    "단일종목 레버리지 ETF 보완방안이 공식 발표돼 중요한 이벤트다."
                ),
                "after_hours_trigger": "단일종목 레버리지 ETF 정책 발표",
                "next_day_strategy_change": "기존 장전 점검 전략을 유지한다.",
                "next_day_checkpoints": [
                    "정책 재료가 ETF 시장 전반으로 확산되는지",
                    "장전 거래대금이 정책 민감 상품에 집중되는지",
                ],
                "confidence": "high",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "trigger_explanation",
                    "title": "정책 발표",
                    "text": "정책 변화가 단기 변동성을 키울 중요한 이벤트다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "strategy_guidance",
                    "title": "내일 전략",
                    "text": "정책 영향 확인에 집중하며 모니터링을 강화한다.",
                },
            ],
            "analysis_flags": {"template_like_output": False},
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")

        analyst_take = normalized["analyst_take"]
        self.assertNotIn("after_hours_trigger", analyst_take)
        self.assertIn("트리거 부재", analyst_take["market_character"])
        self.assertIn("전략을 바꿀 범위", analyst_take["core_judgment"])
        self.assertIn("장전 점검 순서", analyst_take["core_judgment"])
        block_texts = {
            block["block_id"]: block["text"]
            for block in normalized["narrative_blocks"]
        }
        self.assertIn("전략을 바꿀", block_texts["after_hours_trigger"])
        self.assertIn("장전 점검 순서", block_texts["next_day_strategy"])
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_no_trigger_narrative_aligned"]
        )

    def test_after_hours_no_change_preserves_checkpoints_as_watchlist(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "장후 정책 이벤트 점검 장세",
                "core_judgment": "정책 영향은 제한적이어서 기존 전략 기조를 그대로 유지한다.",
                "after_hours_trigger": "단일종목 레버리지 ETF 정책 발표",
                "next_day_strategy_change": "기존 정규장 점검 순서를 유지한다.",
                "next_day_checkpoints": [
                    "정책 재료가 ETF 시장 전반으로 확산되는지",
                    "장전 거래대금이 정책 민감 상품에 집중되는지",
                ],
                "confidence": "medium",
            },
            "narrative_blocks": [],
            "analysis_flags": {"template_like_output": False},
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")

        self.assertNotIn("after_hours_trigger", normalized["analyst_take"])
        self.assertNotIn("next_day_checkpoints", normalized["analyst_take"])
        self.assertEqual(
            normalized["analyst_take"]["what_to_watch"],
            [
                "정책 재료가 ETF 시장 전반으로 확산되는지",
                "장전 거래대금이 정책 민감 상품에 집중되는지",
            ],
        )

    def test_after_hours_trigger_rewrites_non_risk_case_as_conditional_risk(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "장후 정책 변화가 내일 전략에 영향을 주는 구간",
                "core_judgment": "공식 정책 변화는 내일 확인 우선순위를 바꾸는 트리거다.",
                "after_hours_trigger": "단일종목 레버리지 ETF 정책 변화",
                "next_day_strategy_change": "정책 민감 상품의 반응을 먼저 확인한다.",
                "next_day_checkpoints": [
                    "정책 민감 ETF 거래대금이 확산되는지",
                    "관련 기초자산 반응이 동행하는지",
                ],
                "risk_case": (
                    "만약 정책 변화가 시장에 부정적 영향을 미치지 않는다면 "
                    "변동성 우려는 완화될 것이다."
                ),
                "confidence": "medium",
            },
            "narrative_blocks": [],
            "analysis_flags": {"template_like_output": False},
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")

        risk_case = normalized["analyst_take"]["risk_case"]
        self.assertIn("다만", risk_case)
        self.assertIn("실제 시장 반응이 약해지면", risk_case)
        self.assertIn("전략 변경 신호도 약화된다", risk_case)

    def test_after_hours_template_false_positive_cleared_for_case_specific_no_trigger(self) -> None:
        parsed = {
            "briefing_type": "after_hours_briefing",
            "analyst_take": {
                "market_character": "시간외 트리거 부재",
                "core_judgment": (
                    "시간외 트리거는 NXT 거래대금, 장전 우선순위, 수급과 거래대금 측면에서 "
                    "내일 전략을 바꿀 정도로 확대되지 않았다."
                ),
                "next_day_strategy_change": "내일 전략 변화는 없다.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "after_hours_trigger",
                    "role": "opening",
                    "title": "시간외 트리거",
                    "text": "NXT와 시간외 흐름은 장전 우선순위를 바꿀 뚜렷한 트리거가 없다.",
                },
                {
                    "block_id": "next_day_strategy",
                    "role": "analysis",
                    "title": "내일 전략 변화",
                    "text": "내일은 기존 장전 점검 순서를 유지하고 수급과 거래대금을 확인한다.",
                },
            ],
            "analysis_flags": {"template_like_output": True},
        }

        normalized = _normalize_live_analysis(parsed, "after_hours_briefing")
        _assert_briefing_analysis_contract(normalized, "after_hours_briefing")

        self.assertFalse(normalized["analysis_flags"]["template_like_output"])
        self.assertTrue(
            normalized["analysis_flags"]["template_like_output_auto_corrected"]
        )
        self.assertTrue(
            normalized["analysis_flags"]["after_hours_no_trigger_fields_dropped"]
        )
        self.assertNotIn("next_day_strategy_change", normalized["analyst_take"])

    def test_professional_quality_accepts_standard_korean_risk_condition(self) -> None:
        risk_case = (
            "다만 거래대금이 둔화하고 프로그램 매매가 매도 우위로 전환되면 "
            "오후 시나리오의 지속성은 약해진다."
        )
        structured = {
            "briefing_type": "afternoon_briefing",
            "purpose": "오전 시나리오를 실제 수급과 거래대금으로 검증한다.",
            "reader_question": "오후까지 이어질 수급의 질은 무엇인가?",
            "one_line": "수급과 거래대금은 유지되지만 프로그램 매매 확인이 필요하다.",
            "market_character": "수급 검증 장세",
            "analyst_take": {
                "market_character": "수급 검증 장세",
                "core_judgment": "수급, 거래대금, 프로그램 매매가 오후 판단의 핵심이다.",
                "morning_flow_persistence": "오전 주도 흐름은 일부 유지된다.",
                "liquidity_quality": "거래대금은 주도 섹터 중심으로 유지된다.",
                "turnover_expansion_view": "거래대금 확산은 제한적이다.",
                "sector_rotation_view": "섹터 로테이션은 반도체와 전력 인프라 축으로 검증한다.",
                "program_trade_view": "프로그램 매매 방향이 마감 수급을 좌우한다.",
                "risk_case": risk_case,
            },
            "narrative_blocks": [
                {
                    "block_id": "morning_scenario_validation",
                    "role": "opening",
                    "title": "오전 시나리오 검증",
                    "text": "오전 시나리오는 수급과 거래대금이 유지되는지로 검증한다.",
                },
                {
                    "block_id": "liquidity_quality",
                    "role": "analysis",
                    "title": "수급의 질",
                    "text": "수급의 질은 거래대금 확산과 프로그램 매매 지속성에 달려 있다.",
                },
                {
                    "block_id": "close_checkpoints",
                    "role": "checkpoints",
                    "title": "마감 체크",
                    "text": risk_case,
                },
            ],
            "risk_notes": [risk_case],
            "source_refs": [{"source": "fixture"}],
            "judgment_refs": [{"judgment_id": "risk_case"}],
            "telegram": {
                "max_parts": 3,
                "parts": [
                    "수급과 거래대금이 오후 판단의 핵심이다. "
                    "다만 거래대금이 둔화하면 판단 강도는 낮아진다."
                ],
            },
            "quality_flags": {"template_like_output": False},
        }

        professional = evaluate_professional_quality(structured, {})

        self.assertNotIn("generic_risk_comment", professional["issue_codes"])

    def test_afternoon_normalization_front_loads_core_and_conditional_risk(self) -> None:
        parsed = {
            "briefing_type": "afternoon_briefing",
            "analyst_take": {
                "market_character": "오후 확인 장세",
                "core_judgment": "오전 시나리오는 일부 유효하지만 마감 확인이 필요합니다.",
                "morning_flow_persistence": "오전 주도 흐름은 유지되지만 확산 폭은 제한적입니다.",
                "liquidity_quality": "외국인과 기관 수급은 대형주 중심으로 동행합니다.",
                "turnover_expansion_view": "거래대금은 주도 섹터에 집중되어 있습니다.",
                "sector_rotation_view": "섹터 흐름은 반도체와 전력 인프라 중심입니다.",
                "program_trade_view": "프로그램 매매 방향이 마감 지지 여부를 좌우합니다.",
                "risk_case": "변동성에 유의해야 합니다.",
                "afternoon_strategy_points": ["외국인 수급 유지", "프로그램 매매 방향"],
                "closing_watchpoints": ["거래대금 확산", "프로그램 매매 전환"],
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "morning_scenario_validation",
                    "role": "opening",
                    "title": "오전 검증",
                    "text": "오전 시나리오는 일부 유효합니다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_briefing")
        analyst_take = normalized["analyst_take"]

        self.assertIn("핵심", analyst_take["core_judgment"])
        self.assertIn("수급", analyst_take["core_judgment"])
        self.assertIn("거래대금", analyst_take["core_judgment"])
        self.assertIn("프로그램", analyst_take["core_judgment"])
        self.assertIn("약해지면", analyst_take["risk_case"])
        self.assertIn("방어적 확인 구간", analyst_take["risk_case"])

    def test_afternoon_normalization_rewrites_risk_without_conditional_pivot(self) -> None:
        original_risk = (
            "오후 장 후반 프로그램 매도세가 추가로 출회되며 지수 지지선이 무너지고 "
            "낙폭이 확대될 위험이 존재합니다."
        )
        parsed = {
            "briefing_type": "afternoon_briefing",
            "analyst_take": {
                "market_character": "오전 시나리오 재검증 장세",
                "core_judgment": (
                    "오전 시나리오는 부분 유효한 상태이며 수급, 거래대금, 프로그램 매매가 "
                    "장마감 판단의 핵심이다."
                ),
                "morning_flow_persistence": "오전 주도 흐름은 일부 유지되지만 확산 폭은 제한적이다.",
                "liquidity_quality": "외국인과 기관 수급은 대형주 중심으로 동행한다.",
                "turnover_expansion_view": "거래대금은 주도 섹터 안에 좁게 집중된다.",
                "sector_rotation_view": "섹터 흐름은 반도체와 전력 인프라 중심이다.",
                "program_trade_view": "프로그램 매매 방향이 마감 지수 하단을 좌우한다.",
                "risk_case": original_risk,
                "afternoon_strategy_points": ["외국인 수급 유지", "프로그램 매매 방향"],
                "closing_watchpoints": ["거래대금 확산", "프로그램 매매 전환"],
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "morning_scenario_validation",
                    "role": "opening",
                    "title": "오전 검증",
                    "text": "오전 시나리오의 지속성을 수급과 거래대금으로 재검증한다.",
                }
            ],
        }

        normalized = _normalize_live_analysis(parsed, "afternoon_briefing")
        risk_case = normalized["analyst_take"]["risk_case"]

        self.assertIn("약해지면", risk_case)
        self.assertIn("방어적 확인 구간", risk_case)
        self.assertIn(original_risk, risk_case)

    def test_afternoon_live_analysis_missing_required_fields_uses_fallback(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def __init__(self):
                self.prompts = {}

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="fake",
                    model_id=f"model-{step}",
                    credential_env=f"{step.upper()}_KEY",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                self.prompts[kwargs["step"]] = prompt
                if kwargs["step"] == "primary":
                    text = (
                        "{\"briefing_type\":\"afternoon_briefing\","
                        "\"analyst_take\":{\"market_character\":\"오후 검증 장세\","
                        "\"core_judgment\":\"필수 필드가 빠진 응답이다.\"},"
                        "\"narrative_blocks\":[{\"block_id\":\"b1\",\"role\":\"analysis\","
                        "\"title\":\"판단\",\"text\":\"필수 블록도 빠졌다.\"}]}"
                    )
                else:
                    text = (
                        "{\"briefing_type\":\"afternoon_briefing\","
                        "\"analyst_take\":{"
                        "\"market_character\":\"오전 시나리오 검증 장세\","
                        "\"core_judgment\":\"오전 시나리오는 부분 유효하지만 거래대금 확산은 제한적이다.\","
                        "\"morning_flow_persistence\":\"오전 주도 흐름은 유지된다.\","
                        "\"liquidity_quality\":\"외국인과 기관 수급은 주도 업종에 집중됐다.\","
                        "\"turnover_expansion_view\":\"거래대금은 넓게 확산되기보다 주도 섹터에 편중됐다.\","
                        "\"industry_cycle_view\":\"주도 섹터 흐름은 CAPEX와 공급망 민감도를 통해 오후장 판단에 연결된다.\","
                        "\"sector_rotation_view\":\"섹터 확산은 제한적이다.\","
                        "\"program_trade_view\":\"프로그램 매매는 지수 하단을 받친다.\","
                        "\"afternoon_strategy_points\":[\"주도 섹터 거래대금 유지\", \"프로그램 매매 둔화 여부\"],"
                        "\"closing_watchpoints\":[\"마감 전 거래대금 확산\", \"프로그램 매매 방향\"],"
                        "\"risk_case\":\"거래대금이 한 업종에 더 좁아지면 마감 탄력은 약해진다.\","
                        "\"confidence\":\"medium\"},"
                        "\"narrative_blocks\":["
                        "{\"block_id\":\"morning_scenario_validation\",\"role\":\"opening\",\"title\":\"오전 검증\",\"text\":\"오전 시나리오는 부분 유효하다.\"},"
                        "{\"block_id\":\"liquidity_quality\",\"role\":\"analysis\",\"title\":\"수급의 질\",\"text\":\"수급은 주도 업종에 집중됐다.\"},"
                        "{\"block_id\":\"close_checkpoints\",\"role\":\"checkpoints\",\"title\":\"마감 체크\",\"text\":\"마감 전 확산 여부가 중요하다.\"}]}"
                )
                return LlmResponse(provider="fake", model_id="model", text=text, raw={})

        router = FakeRouter()
        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(output["analysis_flags"]["llm_route_step"], "primary")
        self.assertTrue(output["analysis_flags"]["afternoon_quality_signal_normalized"])
        self.assertIn("closing_watchpoints", output["analyst_take"])
        self.assertIn("briefing_contract", router.prompts["primary"])

    def test_afternoon_live_analysis_uses_gpt_fallback_prompt_after_primary_failure(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=0)

            def __init__(self):
                self.prompts = {}

            def select(self, briefing_type, step="primary"):
                provider = "gemini" if step == "primary" else "github_models_gpt"
                return SimpleNamespace(
                    provider=provider,
                    model_id=f"model-{step}",
                    credential_env=f"{step.upper()}_KEY",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                self.prompts[kwargs["step"]] = prompt
                if kwargs["step"] == "primary":
                    raise LlmError("primary quota")
                text = (
                    "{\"briefing_type\":\"afternoon_briefing\","
                    "\"analyst_take\":{"
                    "\"market_character\":\"오전 시나리오 검증 장세\","
                    "\"core_judgment\":\"오전 시나리오는 부분 유효하지만 거래대금 확산은 제한적이다.\","
                    "\"morning_flow_persistence\":\"오전 주도 흐름은 유지된다.\","
                    "\"liquidity_quality\":\"외국인과 기관 수급은 주도 업종에 집중됐다.\","
                    "\"turnover_expansion_view\":\"거래대금은 넓게 확산되기보다 주도 섹터에 편중됐다.\","
                    "\"industry_cycle_view\":\"주도 섹터 흐름은 CAPEX와 공급망 민감도를 통해 오후장 판단에 연결된다.\","
                    "\"sector_rotation_view\":\"섹터 확산은 제한적이다.\","
                    "\"program_trade_view\":\"프로그램 매매는 지수 하단을 받친다.\","
                    "\"afternoon_strategy_points\":[\"주도 섹터 거래대금 유지\", \"프로그램 매매 둔화 여부\"],"
                    "\"closing_watchpoints\":[\"마감 전 거래대금 확산\", \"프로그램 매매 방향\"],"
                    "\"risk_case\":\"거래대금이 한 업종에 더 좁아지면 마감 탄력은 약해진다.\","
                    "\"confidence\":\"medium\"},"
                    "\"analysis_flags\":{\"template_like_output\":false,"
                    "\"has_liquidity_quality_view\":true,\"has_program_trade_view\":true},"
                    "\"narrative_blocks\":["
                    "{\"block_id\":\"morning_scenario_validation\",\"role\":\"opening\",\"title\":\"오전 검증\",\"text\":\"오전 시나리오는 수급이 주도 업종에 남아 있어 부분 유효하지만 확산이 약해 마감 탄력은 제한된다.\"},"
                    "{\"block_id\":\"liquidity_quality\",\"role\":\"analysis\",\"title\":\"수급의 질\",\"text\":\"외국인과 기관 수급이 일부 업종에 집중돼 지수 하단은 받치지만, 거래대금 폭이 좁아 추세 신뢰도는 낮아진다.\"},"
                    "{\"block_id\":\"close_checkpoints\",\"role\":\"checkpoints\",\"title\":\"마감 체크\",\"text\":\"마감 전 거래대금이 확산되면 오전 시나리오가 보강되고, 프로그램 매매가 둔화되면 방어력이 약해진다.\"}]}"
                )
                return LlmResponse(provider="fake", model_id="model", text=text, raw={})

        router = FakeRouter()
        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(output["analysis_flags"]["llm_route_step"], "fallback")
        self.assertIn(
            "analysis.afternoon.gpt_fallback.compact.v1",
            router.prompts["fallback"],
        )
        self.assertNotIn("briefing_contract", router.prompts["fallback"])

    def test_afternoon_live_analysis_template_flag_uses_retry(self) -> None:
        fixture = load_fixture(self.root / "fixtures" / "afternoon_sample_input.json")
        evidence = generate_evidence_pack(fixture)

        class FakeRouter:
            runtime = SimpleNamespace(llm_max_retries=1)

            def __init__(self):
                self.calls = 0

            def select(self, briefing_type, step="primary"):
                return SimpleNamespace(
                    provider="fake",
                    model_id=f"model-{step}",
                    credential_env=f"{step.upper()}_KEY",
                    credential_status="present",
                )

            def generate(self, briefing_type, prompt, **kwargs):
                self.calls += 1
                template_like = "true" if self.calls == 1 else "false"
                text = (
                    "{\"briefing_type\":\"afternoon_briefing\","
                    "\"analyst_take\":{"
                    "\"market_character\":\"오전 시나리오 검증 장세\","
                    "\"core_judgment\":\"오전 시나리오는 부분 유효하지만 거래대금 확산은 제한적이다.\","
                    "\"morning_flow_persistence\":\"오전 주도 흐름은 유지된다.\","
                    "\"liquidity_quality\":\"외국인과 기관 수급은 주도 업종에 집중됐다.\","
                    "\"turnover_expansion_view\":\"거래대금은 주도 섹터에 편중됐다.\","
                    "\"industry_cycle_view\":\"주도 섹터 흐름은 CAPEX와 공급망 민감도를 통해 판단에 연결된다.\","
                    "\"sector_rotation_view\":\"섹터 확산은 제한적이다.\","
                    "\"program_trade_view\":\"프로그램 매매는 지수 하단을 받친다.\","
                    "\"afternoon_strategy_points\":[\"주도 섹터 거래대금 유지\", \"프로그램 매매 둔화 여부\"],"
                    "\"closing_watchpoints\":[\"마감 전 거래대금 확산\", \"프로그램 매매 방향\"],"
                    "\"risk_case\":\"거래대금이 더 좁아지면 마감 탄력은 약해진다.\","
                    "\"confidence\":\"medium\"},"
                    "\"analysis_flags\":{\"template_like_output\":" + template_like + ","
                    "\"has_liquidity_quality_view\":true,\"has_program_trade_view\":true},"
                    "\"narrative_blocks\":["
                    "{\"block_id\":\"morning_scenario_validation\",\"role\":\"opening\",\"title\":\"오전 검증\",\"text\":\"오전 시나리오는 부분 유효하다.\"},"
                    "{\"block_id\":\"liquidity_quality\",\"role\":\"analysis\",\"title\":\"수급의 질\",\"text\":\"수급은 주도 업종에 집중됐다.\"},"
                    "{\"block_id\":\"close_checkpoints\",\"role\":\"checkpoints\",\"title\":\"마감 체크\",\"text\":\"마감 전 확산 여부가 중요하다.\"}]}"
                )
                return LlmResponse(provider="fake", model_id="model", text=text, raw={})

        router = FakeRouter()
        output = generate_analysis_output(
            project_root=self.root,
            fixture=fixture,
            evidence_pack=evidence,
            llm_mode="live",
            llm_router=router,
        )

        self.assertEqual(router.calls, 2)
        self.assertFalse(output["analysis_flags"]["template_like_output"])

    def test_strategy_briefing_live_prompt_requires_specific_contracts(self) -> None:
        cases = {
            "closing_sample_input.json": [
                "what_matters_tomorrow",
                "base_case",
                "tomorrow_checkpoints",
                "closing_market_structure",
                "tomorrow_strategy",
            ],
            "weekly_strategy_sample_input.json": [
                "weekly_market_structure",
                "sector_rotation_summary",
                "next_week_priority",
                "next_week_checkpoints",
                "next_week_strategy",
            ],
            "monthly_strategy_sample_input.json": [
                "monthly_market_structure",
                "industry_cycle_view",
                "capital_flow_view",
                "next_month_priority",
                "next_month_checkpoints",
            ],
        }

        for fixture_name, expected_tokens in cases.items():
            with self.subTest(fixture_name=fixture_name):
                fixture = load_fixture(self.root / "fixtures" / fixture_name)
                evidence = generate_evidence_pack(fixture)
                prompt = _analysis_prompt(fixture, evidence)

                self.assertIn("briefing_contract", prompt)
                for token in expected_tokens:
                    self.assertIn(token, prompt)

    def test_strategy_gpt_primary_uses_compact_analysis_prompt(self) -> None:
        cases = {
            "closing_sample_input.json": "analysis.closing.gpt_primary.compact.v1",
            "weekly_strategy_sample_input.json": "analysis.weekly.gpt_primary.compact.v1",
            "monthly_strategy_sample_input.json": "analysis.monthly.gpt_primary.compact.v1",
        }

        for fixture_name, profile in cases.items():
            with self.subTest(fixture_name=fixture_name):
                fixture = load_fixture(self.root / "fixtures" / fixture_name)
                evidence = generate_evidence_pack(fixture)
                prompt = _analysis_prompt(
                    fixture,
                    evidence,
                    step="primary",
                    provider="github_models_gpt",
                )

                self.assertIn(profile, prompt)
                self.assertIn("decision_order", prompt)
                self.assertIn("field_quality_targets", prompt)
                self.assertIn("narrative_blocks_exact_ids", prompt)
                self.assertNotIn("briefing_contract", prompt)

    def test_strategy_gemini_fallback_uses_compact_analysis_prompt(self) -> None:
        cases = {
            "closing_sample_input.json": "analysis.closing.gpt_primary.compact.v1",
            "weekly_strategy_sample_input.json": "analysis.weekly.gpt_primary.compact.v1",
            "monthly_strategy_sample_input.json": "analysis.monthly.gpt_primary.compact.v1",
        }

        for fixture_name, profile in cases.items():
            with self.subTest(fixture_name=fixture_name):
                fixture = load_fixture(self.root / "fixtures" / fixture_name)
                evidence = generate_evidence_pack(fixture)
                prompt = _analysis_prompt(
                    fixture,
                    evidence,
                    step="fallback",
                    provider="gemini",
                )

                self.assertIn(profile, prompt)
                self.assertIn("decision_order", prompt)
                self.assertIn("field_quality_targets", prompt)
                self.assertIn("narrative_blocks_exact_ids", prompt)
                self.assertNotIn("briefing_contract", prompt)

    def test_strategy_live_analysis_strips_intraday_fields(self) -> None:
        for briefing_type in (
            "closing_briefing",
            "weekly_strategy_report",
            "monthly_strategy_report",
        ):
            with self.subTest(briefing_type=briefing_type):
                parsed = _valid_strategy_analysis_payload(briefing_type)
                parsed["analyst_take"].update(
                    {
                        "next_1h_checkpoints": ["intraday-only"],
                        "opening_30min_check": ["morning-only"],
                        "after_hours_trigger": "after-hours-only",
                    }
                )

                normalized = _normalize_live_analysis(parsed, briefing_type)
                analyst_take = normalized["analyst_take"]

                self.assertNotIn("next_1h_checkpoints", analyst_take)
                self.assertNotIn("opening_30min_check", analyst_take)
                self.assertNotIn("after_hours_trigger", analyst_take)
                for field in _briefing_analysis_contract(briefing_type)["required_analyst_take_fields"]:
                    self.assertIn(field, analyst_take)

    def test_phase11_analysis_contract_rejects_english_strategy_output(self) -> None:
        payload = {
            "briefing_type": "closing_briefing",
            "analyst_take": {
                "market_character": "Event-driven close",
                "core_judgment": "The close was concentrated in event-driven stocks.",
                "liquidity_quality": "Liquidity was selective.",
                "program_trade_view": "Program trade was balanced.",
                "sector_rotation_view": "Sector rotation was limited.",
                "what_matters_tomorrow": "Tomorrow depends on disclosure follow-through.",
                "base_case": "The base case holds if liquidity persists.",
                "tomorrow_checkpoints": [
                    "foreign and institutional flow",
                    "program trade direction",
                ],
                "risk_case": "The view weakens if turnover narrows.",
                "confidence": "medium",
            },
            "narrative_blocks": [
                {
                    "block_id": "closing_market_structure",
                    "role": "opening",
                    "title": "closing structure",
                    "text": "The close was driven by selective liquidity.",
                },
                {
                    "block_id": "tomorrow_strategy",
                    "role": "checkpoints",
                    "title": "tomorrow",
                    "text": "Tomorrow is verified through flow and turnover.",
                },
            ],
        }

        with self.assertRaisesRegex(Exception, "Korean analyst prose"):
            _assert_briefing_analysis_contract(payload, "closing_briefing")

    def test_closing_live_analysis_normalizes_core_and_risk_signals(self) -> None:
        payload = _valid_strategy_analysis_payload("closing_briefing")
        payload["analyst_take"]["core_judgment"] = (
            "대형 주도 업종의 자금 유입이 제한된 가운데 개별 기업 공시가 내일 변수로 부각됐다."
        )
        payload["analyst_take"]["risk_case"] = (
            "개별 기업 이슈가 투자심리 위축으로 이어지고 외국인 프로그램 매도세가 강화되면 하방 압력이 커질 수 있다."
        )

        normalized = _normalize_live_analysis(payload, "closing_briefing")
        analyst_take = normalized["analyst_take"]

        self.assertIn("핵심은 장마감 수급과 거래대금", analyst_take["core_judgment"])
        self.assertIn("거래대금이 둔화", analyst_take["risk_case"])
        self.assertIn("전환", analyst_take["risk_case"])
        self.assertTrue(normalized["analysis_flags"]["closing_quality_signal_normalized"])
        _assert_briefing_analysis_contract(normalized, "closing_briefing")

    def test_closing_live_analysis_rewrites_generic_market_character(self) -> None:
        payload = _valid_strategy_analysis_payload("closing_briefing")
        payload["analyst_take"]["market_character"] = (
            "반도체 대형주 급락과 프로그램 매도 확대가 시장 전체에 충격을 준 약세 장세로 마감."
        )
        payload["analyst_take"]["core_judgment"] = (
            "오늘 장은 반도체 대형주 중심의 급락과 프로그램 매도 확대가 "
            "시장 전반의 유동성 약화로 이어졌으며, 내일은 외국인·기관 "
            "수급 방향과 프로그램 매매의 추가 변동이 단기 반등 여부를 "
            "결정할 핵심 변수다."
        )
        payload["analyst_take"]["liquidity_quality"] = (
            "외국인·기관 동반 순매도세가 장 막판까지 지속되며 "
            "수급의 질이 약화됐다."
        )
        payload["analyst_take"]["program_trade_view"] = (
            "프로그램 매도 확대가 장 막판 하락 압력을 키웠다."
        )

        normalized = _normalize_live_analysis(payload, "closing_briefing")
        market_character = normalized["analyst_take"]["market_character"]

        self.assertIn("수급", market_character)
        self.assertIn("프로그램", market_character)
        self.assertIn("중심", market_character)
        self.assertNotIn("약세 장세로 마감", market_character)
        self.assertTrue(normalized["analysis_flags"]["closing_quality_signal_normalized"])
        _assert_briefing_analysis_contract(normalized, "closing_briefing")

    def test_closing_live_analysis_rewrites_template_phrase_and_balances_scenarios(self) -> None:
        payload = _valid_strategy_analysis_payload("closing_briefing")
        payload["analyst_take"]["market_character"] = (
            "공식 수급 및 프로그램 매매 기록에 기반한 대형주 중심 약세 장세가 "
            "확인되었으며, 유동성은 장 후반까지 축소된 채 마감했다."
        )
        payload["analyst_take"]["core_judgment"] = (
            "오늘 장은 공식 수급 및 프로그램 매매 기록에 기반한 대형주 중심 "
            "약세 마감으로, 외국인과 기관의 동시 매도세가 시장 전반에 "
            "유입되었으며, 내일 역시 수급 변화 여부가 핵심 변수로 작용할 전망이다."
        )
        payload["analyst_take"]["base_case"] = (
            "내일 시장은 공식 수급 및 프로그램 매매 기록이 추가 변동 없이 유지될 경우, "
            "외국인과 기관의 동시 매도세가 반영된 대형주 중심 약세 흐름이 지속될 "
            "가능성이 높다."
        )
        payload["analyst_take"]["risk_case"] = (
            "내일 외국인과 기관의 매도세가 약해지면, 프로그램 매매 흐름이 둔화되어 "
            "대형주 중심 약세가 완화될 수 있으나, 개별 이벤트로 인한 변동성이 "
            "전환될 경우 시장 전체의 방향성은 추가 약세로 전환될 수 있다."
        )

        normalized = _normalize_live_analysis(payload, "closing_briefing")
        analyst_take = normalized["analyst_take"]
        combined = " ".join(
            str(analyst_take.get(key, ""))
            for key in ("market_character", "core_judgment", "base_case", "risk_case")
        )

        self.assertNotIn("공식 수급 및 프로그램 매매 기록", combined)
        self.assertIn("프로그램 매매 중심", analyst_take["market_character"])
        self.assertNotIn("프로그램 매도 중심", analyst_take["market_character"])
        self.assertIn("반대로", analyst_take["risk_case"])
        self.assertIn("수급 이탈이 실제로 멈추는지", analyst_take["risk_case"])
        self.assertNotIn("개별 이벤트", analyst_take["risk_case"])
        self.assertTrue(normalized["analysis_flags"]["closing_quality_signal_normalized"])
        _assert_briefing_analysis_contract(normalized, "closing_briefing")

    def test_closing_live_analysis_promotes_watch_items_and_clears_template_false_positive(self) -> None:
        payload = _valid_strategy_analysis_payload("closing_briefing")
        payload["analysis_flags"]["template_like_output"] = True
        payload["analyst_take"]["core_judgment"] = (
            "핵심은 장마감 수급과 거래대금의 확산 여부이며, 프로그램 매매 흐름이 내일 지수 하단을 결정한다."
        )
        payload["analyst_take"]["risk_case"] = (
            "다만 거래대금이 둔화하고 프로그램 매매가 매도 전환되면 다음 거래일 하방 압력이 커진다."
        )
        payload["analyst_take"].pop("tomorrow_checkpoints", None)
        payload["analyst_take"]["what_to_watch"] = [
            "장 초반 외국인과 기관 수급 방향",
            "거래대금 확산 폭과 프로그램 매매 방향",
        ]

        normalized = _normalize_live_analysis(payload, "closing_briefing")
        self.assertEqual(
            normalized["analyst_take"]["tomorrow_checkpoints"],
            [
                "장 초반 외국인과 기관 수급 방향",
                "거래대금 확산 폭과 프로그램 매매 방향",
            ],
        )
        self.assertFalse(normalized["analysis_flags"]["template_like_output"])
        self.assertTrue(normalized["analysis_flags"]["template_like_output_auto_corrected"])
        _assert_briefing_analysis_contract(normalized, "closing_briefing")

    def test_weekly_live_analysis_normalizes_industry_linkage_and_risk_condition(self) -> None:
        payload = _valid_strategy_analysis_payload("weekly_strategy_report")
        payload["analysis_flags"]["template_like_output"] = True
        payload["analyst_take"]["sector_rotation_view"] = (
            "섹터 로테이션은 단기 테마가 아니라 폭과 지속성으로 구분한다."
        )
        payload["analyst_take"]["sector_rotation_summary"] = (
            "로테이션의 질은 섹터 폭과 후속 거래대금으로 구분한다."
        )
        payload["analyst_take"]["core_judgment"] = (
            "이번 주 시장은 공식 이벤트와 매크로 변수에 따라 수급 반응이 빠르게 전환됐고 ETF와 프로그램 매매가 변동성을 키웠다."
        )
        payload["analyst_take"]["risk_case"] = (
            "외국인 수급과 프로그램 매매가 약화하고 ETF 흐름이 흔들릴 경우 다음 주 우선순위가 낮아진다."
        )

        normalized = _normalize_live_analysis(payload, "weekly_strategy_report")
        analyst_take = normalized["analyst_take"]

        self.assertIn("반도체", analyst_take["sector_rotation_view"])
        self.assertIn("AI/HBM", analyst_take["sector_rotation_summary"])
        self.assertIn("CAPEX", analyst_take["sector_rotation_summary"])
        self.assertIn("핵심은 다음 주 수급과 거래대금", analyst_take["core_judgment"])
        self.assertIn("거래대금이 둔화", analyst_take["risk_case"])
        self.assertIn("전환", analyst_take["risk_case"])
        self.assertTrue(normalized["analysis_flags"]["weekly_quality_signal_normalized"])
        self.assertFalse(normalized["analysis_flags"]["template_like_output"])
        self.assertTrue(normalized["analysis_flags"]["template_like_output_auto_corrected"])
        _assert_briefing_analysis_contract(normalized, "weekly_strategy_report")

        structured = {
            "briefing_type": "weekly_strategy_report",
            "purpose": "한 주간 시장 구조, 수급, 거래대금, ETF, 프로그램 매매와 섹터 로테이션을 종합해 다음 주에도 이어질 가능성이 높은 흐름을 선별한다.",
            "reader_question": "다음 주에도 이어질 가능성이 높은 시장 구조와 우선 확인 섹터는 무엇인가?",
            "one_line": analyst_take["core_judgment"],
            "market_character": analyst_take["market_character"],
            "analyst_take": analyst_take,
            "narrative_blocks": normalized["narrative_blocks"],
            "risk_notes": [analyst_take["risk_case"]],
            "source_refs": [{"source": "fixture"}],
            "judgment_refs": [{"judgment_id": "risk_case"}],
            "telegram": {
                "max_parts": 2,
                "parts": [
                    "이번 주 판단은 수급과 거래대금, ETF, 프로그램 매매가 만든 구조를 기준으로 본다.\n\n"
                    "섹터 로테이션은 산업 연결성과 거래대금 확산으로 검증한다.\n\n"
                    "다음 주에는 외국인·기관 수급과 프로그램 매매가 유지되는지 확인한다."
                ],
            },
            "quality_flags": {"template_like_output": False},
        }
        professional = evaluate_professional_quality(structured, {})

        self.assertGreaterEqual(professional["score"], 88)
        self.assertNotIn("weak_core_conclusion", professional["issue_codes"])
        self.assertNotIn("weak_industry_linkage", professional["issue_codes"])
        self.assertNotIn("generic_risk_comment", professional["issue_codes"])

    def test_weekly_risk_normalization_does_not_create_bad_particle(self) -> None:
        payload = _valid_strategy_analysis_payload("weekly_strategy_report")
        payload["analyst_take"]["risk_case"] = (
            "프로그램 매매 둔화와 수급 약화가 확인되면 우선순위가 낮아진다."
        )

        normalized = _normalize_live_analysis(payload, "weekly_strategy_report")
        risk_case = normalized["analyst_take"]["risk_case"]

        self.assertIn("약해지면", risk_case)
        self.assertIn("약화가 확인되면", risk_case)
        self.assertNotIn("약해지면가", risk_case)
        self.assertNotIn("둔화(약해지면)", risk_case)

    def test_monthly_live_analysis_normalizes_core_signal_density(self) -> None:
        payload = _valid_strategy_analysis_payload("monthly_strategy_report")
        payload["analyst_take"]["core_judgment"] = (
            "6월 시장은 공식 이벤트와 매크로 변수에 민감하게 반응하는 구조적 조정 국면이다."
        )
        payload["analyst_take"]["risk_case"] = (
            "외국인과 기관 매도세가 지속될 경우 방어적 섹터 집중이 심화될 수 있다."
        )

        normalized = _normalize_live_analysis(payload, "monthly_strategy_report")
        analyst_take = normalized["analyst_take"]

        self.assertIn("핵심은 월간 자금 흐름", analyst_take["core_judgment"])
        self.assertIn("거래대금", analyst_take["core_judgment"])
        self.assertIn("프로그램 매매", analyst_take["core_judgment"])
        self.assertIn("약해지면", analyst_take["risk_case"])
        self.assertIn("전환", analyst_take["risk_case"])
        self.assertTrue(normalized["analysis_flags"]["monthly_quality_signal_normalized"])
        _assert_briefing_analysis_contract(normalized, "monthly_strategy_report")

        structured = {
            "briefing_type": "monthly_strategy_report",
            "purpose": "월간 시장 구조, 산업 사이클, 자금 흐름, 이벤트 성과를 종합해 다음 달 투자 우선순위를 재정렬한다.",
            "reader_question": "다음 달에도 우선 확인할 시장 구조와 산업 사이클은 무엇인가?",
            "one_line": analyst_take["core_judgment"],
            "market_character": analyst_take["market_character"],
            "analyst_take": analyst_take,
            "narrative_blocks": normalized["narrative_blocks"],
            "risk_notes": [analyst_take["risk_case"]],
            "source_refs": [{"source": "fixture"}],
            "judgment_refs": [{"judgment_id": "core_judgment"}],
            "telegram": {"max_parts": 2, "parts": ["핵심은 월간 자금 흐름과 거래대금, 프로그램 매매입니다.\n\n다음 달 우선순위를 점검합니다."]},
        }
        professional = evaluate_professional_quality(structured, {})
        self.assertNotIn("weak_core_conclusion", professional["issue_codes"])

    def test_monthly_clears_template_flag_for_case_specific_strategy_analysis(
        self,
    ) -> None:
        payload = _valid_strategy_analysis_payload("monthly_strategy_report")
        payload["analysis_flags"]["template_like_output"] = True

        normalized = _normalize_live_analysis(
            payload,
            "monthly_strategy_report",
        )

        self.assertFalse(normalized["analysis_flags"]["template_like_output"])
        self.assertTrue(
            normalized["analysis_flags"]["template_like_output_auto_corrected"]
        )
        _assert_briefing_analysis_contract(
            normalized,
            "monthly_strategy_report",
        )

    def test_strategy_live_analysis_missing_required_fields_uses_fallback(self) -> None:
        for fixture_name in (
            "closing_sample_input.json",
            "weekly_strategy_sample_input.json",
            "monthly_strategy_sample_input.json",
        ):
            with self.subTest(fixture_name=fixture_name):
                fixture = load_fixture(self.root / "fixtures" / fixture_name)
                evidence = generate_evidence_pack(fixture)

                class FakeRouter:
                    runtime = SimpleNamespace(llm_max_retries=0)

                    def __init__(self):
                        self.calls = 0

                    def select(self, briefing_type, step="primary"):
                        return SimpleNamespace(
                            provider="fake",
                            model_id=f"model-{step}",
                            credential_env=f"{step.upper()}_KEY",
                            credential_status="present",
                        )

                    def generate(self, briefing_type, prompt, **kwargs):
                        self.calls += 1
                        if kwargs["step"] == "primary":
                            payload = {
                                "briefing_type": briefing_type,
                                "analyst_take": {
                                    "market_character": "generic strategy view",
                                    "core_judgment": "required strategy fields are missing",
                                },
                                "narrative_blocks": [
                                    {
                                        "block_id": "generic",
                                        "role": "analysis",
                                        "title": "generic",
                                        "text": "generic text",
                                    }
                                ],
                            }
                        else:
                            payload = _valid_strategy_analysis_payload(briefing_type)
                        return LlmResponse(
                            provider="fake",
                            model_id="model",
                            text=json.dumps(payload, ensure_ascii=False),
                            raw={},
                        )

                router = FakeRouter()
                output = generate_analysis_output(
                    project_root=self.root,
                    fixture=fixture,
                    evidence_pack=evidence,
                    llm_mode="live",
                    llm_router=router,
                )

                self.assertEqual(router.calls, 2)
                self.assertEqual(output["analysis_flags"]["llm_route_step"], "fallback")
                for field in _briefing_analysis_contract(fixture.briefing_type)["required_analyst_take_fields"]:
                    self.assertIn(field, output["analyst_take"])


def _runtime_with_live_keys(
    root: Path,
    *,
    llm_max_retries: int,
    llm_run_call_budget: int = 0,
) -> RuntimeConfig:
    return RuntimeConfig(
        app_env="test",
        timezone="Asia/Seoul",
        output_dir=root / "outputs",
        log_level="INFO",
        llm_max_retries=llm_max_retries,
        llm_timeout_seconds=60,
        llm_daily_budget_limit=0,
        llm_run_call_budget=llm_run_call_budget,
        env={
            "GITHUB_MODELS_TOKEN": "test-github-token",
            "GEMINI_API_KEY": "test-gemini-key",
            "MODEL_GPT_STRATEGIST": "openai/gpt-4.1",
            "MODEL_GPT_MINI": "openai/gpt-4.1-mini",
            "MODEL_GEMINI_FLASH": "gemini-3.5-flash",
            "MODEL_GEMINI_LITE": "gemini-2.5-flash-lite",
        },
    )


class _ClientRouter(LlmRouter):
    def __init__(self, runtime, routing, clients):
        super().__init__(runtime, routing)
        self.clients = clients
        self.client_calls: dict[tuple[str, str], int] = {}

    def client_for(self, selection):
        key = (selection.provider, selection.model_id)
        self.client_calls[key] = self.client_calls.get(key, 0) + 1
        return self.clients[key]


class _FailingClient:
    def __init__(
        self,
        provider: str,
        error_category: str,
        http_status: int,
        *,
        retry_after_seconds: int | None = None,
    ):
        self.provider_name = provider
        self.error_category = error_category
        self.http_status = http_status
        self.retry_after_seconds = retry_after_seconds

    def generate(self, request):
        raise LlmError(
            f"LLM HTTP {self.http_status}: simulated {self.error_category}",
            http_status=self.http_status,
            error_category=self.error_category,
            retry_after_seconds=self.retry_after_seconds,
        )


class _SuccessClient:
    def __init__(self, provider: str):
        self.provider_name = provider

    def generate(self, request):
        return LlmResponse(
            provider=self.provider_name,
            model_id=request.model_id,
            text="{\"ok\": true}",
            raw={},
        )


class _RawNetworkClient:
    provider_name = "gemini"

    def generate(self, request):
        raise http.client.IncompleteRead(b"", 126)


def _valid_strategy_analysis_payload(briefing_type: str) -> dict:
    base = {
        "briefing_type": briefing_type,
        "analyst_take": {
            "market_character": "수급 주도 전략 장세",
            "core_judgment": "수급의 지속성, 거래대금 확산, ETF 흐름, 프로그램 매매가 이번 판단의 중심이다.",
            "liquidity_quality": "수급의 질은 투자자별 흐름과 거래대금 확산 폭을 함께 보며 판단한다.",
            "program_trade_view": "프로그램 매매는 방향보다 지속성과 시장 폭을 지지하는지 여부가 중요하다.",
            "sector_rotation_view": "섹터 로테이션은 단기 테마가 아니라 폭과 지속성으로 구분한다.",
            "risk_case": "거래대금이 좁아지면 기본 판단의 설득력이 약해진다.",
            "confidence": "medium",
        },
        "analysis_flags": {
            "template_like_output": False,
            "has_liquidity_quality_view": True,
            "has_program_trade_view": True,
        },
        "narrative_blocks": [],
    }
    if briefing_type == "closing_briefing":
        base["analyst_take"].update(
            {
                "what_matters_tomorrow": "내일 첫 확인 변수는 마감 수급의 지속 여부다.",
                "base_case": "다음 거래일 기본 시나리오는 거래대금과 프로그램 매매가 지지적으로 유지될 때 성립한다.",
                "tomorrow_checkpoints": [
                    "장 초반 외국인과 기관 수급 방향",
                    "거래대금 확산 폭과 프로그램 매매 방향",
                ],
            }
        )
        base["narrative_blocks"] = [
            {
                "block_id": "closing_market_structure",
                "role": "opening",
                "title": "마감 구조",
                "text": "오늘 마감 구조는 수급의 질과 거래대금 확산 폭이 함께 만든 장세로 해석한다.",
            },
            {
                "block_id": "tomorrow_strategy",
                "role": "checkpoints",
                "title": "내일 확인 변수",
                "text": "내일 장세는 장 초반 수급과 프로그램 매매 방향이 유지되는지로 검증한다.",
            },
        ]
    elif briefing_type == "weekly_strategy_report":
        base["analyst_take"].update(
            {
                "weekly_market_structure": "이번 주는 좁지만 지속된 자금 흐름이 시장 구조를 규정했다.",
                "sector_rotation_summary": "로테이션의 질은 섹터 폭과 후속 거래대금으로 구분한다.",
                "next_week_priority": "다음 주 우선순위는 거래대금 지지가 이어지는 흐름에 둔다.",
                "next_week_checkpoints": [
                    "주간 섹터 확산 폭",
                    "ETF 흐름과 프로그램 매매의 지지 여부",
                ],
            }
        )
        base["narrative_blocks"] = [
            {
                "block_id": "weekly_market_structure",
                "role": "opening",
                "title": "주간 시장 구조",
                "text": "주간 시장 구조는 자금 흐름의 지속성과 거래대금 확산 여부로 판단한다.",
            },
            {
                "block_id": "next_week_strategy",
                "role": "checkpoints",
                "title": "다음 주 전략",
                "text": "다음 주 우선순위는 거래대금 폭과 ETF 흐름이 함께 유지될 때 확인된다.",
            },
        ]
    elif briefing_type == "monthly_strategy_report":
        base["analyst_take"].update(
            {
                "monthly_market_structure": "이번 달 시장은 자금 흐름을 기준으로 우선순위가 재정렬된 구조다.",
                "industry_cycle_view": "산업 사이클은 CAPEX와 실적 민감도가 뒷받침되는지로 판단한다.",
                "capital_flow_view": "자금 흐름의 질은 투자자별 수급, ETF, 프로그램 매매 채널을 함께 본다.",
                "next_month_priority": "다음 달 우선순위는 사이클과 자금 지지가 동시에 남는 흐름이다.",
                "next_month_checkpoints": [
                    "월간 ETF와 투자자별 수급의 지속성",
                    "산업 사이클 확인 이벤트",
                ],
            }
        )
        base["narrative_blocks"] = [
            {
                "block_id": "monthly_market_structure",
                "role": "opening",
                "title": "월간 시장 구조",
                "text": "월간 시장 구조는 시장 레짐과 자금 흐름이 함께 바뀌었는지로 판단한다.",
            },
            {
                "block_id": "next_month_priority",
                "role": "checkpoints",
                "title": "다음 달 우선순위",
                "text": "다음 달 우선순위는 수급과 산업 사이클 근거가 동시에 유지될 때 확인된다.",
            },
        ]
    else:
        raise AssertionError(f"Unsupported strategy briefing_type={briefing_type}")
    return base


def _valid_morning_intraday_analysis_json(*, template_like: bool = False) -> str:
    payload = {
        "briefing_type": "morning_intraday_briefing",
        "analyst_take": {
            "market_character": "장중 수급 중심의 선택적 반등 흐름",
            "core_judgment": (
                "현재 장중 판단은 외국인과 기관 수급이 거래대금 확산과 프로그램 매매 방향을 "
                "함께 만들 때만 오후 초입까지 이어질 수 있는 선택적 흐름이다."
            ),
            "liquidity_quality": (
                "수급은 일부 주도 업종에 집중되어 있어 거래대금이 ETF와 현물로 넓어지는지가 "
                "흐름의 질을 가른다."
            ),
            "sector_rotation_view": (
                "반도체와 AI/HBM, 전력 인프라 관련 흐름은 CAPEX와 공급망 민감도를 실제 "
                "거래대금으로 검증해야 한다."
            ),
            "program_trade_view": (
                "프로그램 매매가 순매수로 유지되면 지수 하단을 받치지만 매도로 전환되면 "
                "장중 탄력이 약해진다."
            ),
            "next_1h_checkpoints": [
                "외국인과 기관 수급이 같은 방향으로 유지되는지",
                "거래대금이 반도체 외 ETF와 테마로 확산되는지",
            ],
            "risk_case": (
                "거래대금 확산이 둔화되고 프로그램 매매가 매도로 전환되면 장중 판단은 "
                "방어적으로 약해진다."
            ),
            "confidence": "medium",
        },
        "analysis_flags": {
            "template_like_output": template_like,
            "has_liquidity_quality_view": True,
            "has_program_trade_view": True,
        },
        "narrative_blocks": [
            {
                "block_id": "opening_view",
                "role": "opening",
                "title": "장중 판단",
                "text": (
                    "뉴스보다 수급과 거래대금, 프로그램 매매가 현재 시장 성격을 결정하고 있어 "
                    "오전장 후반은 선택적 반등의 질을 확인하는 구간이다."
                ),
            },
            {
                "block_id": "liquidity_quality",
                "role": "analysis",
                "title": "수급의 질",
                "text": (
                    "외국인과 기관 수급이 거래대금 확산으로 이어지고 ETF와 테마 흐름이 "
                    "동행해야 오후 초입까지 판단 강도가 유지된다."
                ),
            },
        ],
    }
    return json.dumps(payload, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()


def _valid_morning_analysis_json(
    *,
    risk_case: str = "초반 외국인 수급이 약해지면 출발 판단은 방어적으로 전환된다.",
    template_like: bool = False,
) -> str:
    template_value = "true" if template_like else "false"
    return (
        "{\"briefing_type\":\"morning_briefing\","
        "\"analyst_take\":{"
        "\"market_character\":\"장전 수급 검증 중심 흐름\","
        "\"core_judgment\":\"오늘 핵심은 해외 변수를 한국장 첫 30분 수급과 거래대금으로 검증하는 출발 방향이다.\","
        "\"overnight_to_korea_link\":\"해외 변수는 한국장 초반 위험선호와 외국인 선물 흐름에 연결된다.\","
        "\"what_changed_since_close\":\"전일 마감 이후 매크로와 지정학 변수가 출발 부담으로 남았다.\","
        "\"liquidity_quality\":\"외국인과 기관의 초반 동행 여부가 수급의 질을 가른다.\","
        "\"sector_rotation_view\":\"섹터 반응은 반도체와 방어주 사이에서 갈릴 수 있다.\","
        "\"program_trade_view\":\"프로그램 매매 방향은 지수 하단과 첫 변곡을 확인하는 변수다.\","
        "\"opening_30min_check\":[\"외국인 선물 방향\", \"거래대금 확산 여부\"],"
        "\"risk_case\":\"" + risk_case + "\","
        "\"confidence\":\"medium\"},"
        "\"analysis_flags\":{\"template_like_output\":" + template_value + ","
        "\"has_liquidity_quality_view\":true,\"has_program_trade_view\":true},"
        "\"narrative_blocks\":["
        "{\"block_id\":\"opening_direction\",\"role\":\"opening\",\"title\":\"출발 방향\",\"text\":\"한국장은 첫 30분 수급과 거래대금으로 출발 방향을 확인한다.\"},"
        "{\"block_id\":\"overnight_to_korea_link\",\"role\":\"analysis\",\"title\":\"해외 변수\",\"text\":\"해외 변수는 외국인 선물과 업종별 위험선호에 연결된다.\"},"
        "{\"block_id\":\"opening_30min_check\",\"role\":\"checkpoints\",\"title\":\"첫 30분\",\"text\":\"외국인 선물과 거래대금 확산 여부가 핵심이다.\"}]}"
    )
