from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class CloseoutEvidenceModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class DailySummary(CloseoutEvidenceModel):
    overall_status: str
    target_count: int
    target_pass_count: int
    telegram_api_call_performed_count: int
    live_send_confirmed_count: int
    non_target_live_send_count: int
    broad_live_telegram_closed: bool
    verification_calls_telegram_api: bool


class DailyTargetResult(CloseoutEvidenceModel):
    briefing_type: str
    status: str
    scheduled_status: str
    durable_output_status: str
    telegram_send_mode: str
    telegram_dispatch_status: str
    telegram_api_call_performed: bool
    live_send_confirmed: bool


class DailyVerificationReport(CloseoutEvidenceModel):
    schema_version: str
    date_kst: str
    strict_after_rollout: bool
    network_execution: bool
    gcp_execution: bool
    telegram_api_execution: bool
    summary: DailySummary
    target_results: tuple[DailyTargetResult, ...]


class RuntimeJobState(CloseoutEvidenceModel):
    briefing_type: str
    llm_mode: str
    llm_run_call_budget: int
    llm_max_retries: int
    telegram_mode: str
    collector_mode: str
    due_only: bool


class RuntimeSchedulerState(CloseoutEvidenceModel):
    briefing_type: str
    state: str


class RuntimeStateSnapshot(CloseoutEvidenceModel):
    schema_version: str
    date_kst: str
    project_id: str
    region: str
    temporary_run_developer_binding_count: int
    gcp_mutation_performed: bool
    telegram_api_execution: bool
    jobs: tuple[RuntimeJobState, ...]
    schedulers: tuple[RuntimeSchedulerState, ...]
