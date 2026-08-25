from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique
from typing import Final

SCHEMA_NAMES: Final = (
    "evidence-pack.schema.json",
    "analysis-output.schema.json",
    "structured-briefing.schema.json",
    "quality-review.schema.json",
    "analyst-review.schema.json",
    "event-clusters.schema.json",
    "analyst-memo.schema.json",
    "final-briefing.schema.json",
    "source-ref.schema.json",
    "telegram-send-manifest.schema.json",
    "telegram-partial-recovery.schema.json",
    "incident-action-catalog.schema.json",
    "instagram-package.schema.json",
    "instagram-manifest.schema.json",
    "youtube-package.schema.json",
    "youtube-manifest.schema.json",
)
EXPECTED_SAMPLE_SCHEMA_INDEX: Final = (
    ("evidence_pack.sample.json", "evidence-pack.schema.json"),
    ("analysis_output.sample.json", "analysis-output.schema.json"),
    ("structured_briefing.sample.json", "structured-briefing.schema.json"),
    ("quality_review.sample.json", "quality-review.schema.json"),
    ("analyst_review.sample.json", "analyst-review.schema.json"),
    ("telegram_send_manifest.sample.json", "telegram-send-manifest.schema.json"),
    (
        "telegram_partial_recovery.sample.json",
        "telegram-partial-recovery.schema.json",
    ),
)
EXPECTED_SAMPLE_SCHEMAS: Final = dict(EXPECTED_SAMPLE_SCHEMA_INDEX)
INCIDENT_CATALOG_LABEL: Final = "configs/incident_action_catalog.example.json"
INCIDENT_CATALOG_SCHEMA: Final = "incident-action-catalog.schema.json"


@unique
class ConfigSampleKind(StrEnum):
    MODEL_ROUTING = "MODEL_ROUTING"
    SOURCE_REGISTRY = "SOURCE_REGISTRY"
    SOURCE_DATASET_MAPPING = "SOURCE_DATASET_MAPPING"
    AUTOMATION_SCHEDULE = "AUTOMATION_SCHEDULE"
    MARKET_CALENDAR = "MARKET_CALENDAR"
    MASTER_CONTEXT = "MASTER_CONTEXT"


@dataclass(frozen=True, slots=True)
class ConfigSample:
    label: str
    kind: ConfigSampleKind


CONFIG_SAMPLES: Final = (
    ConfigSample("configs/model_routing.example.json", ConfigSampleKind.MODEL_ROUTING),
    ConfigSample(
        "configs/source_registry.example.json", ConfigSampleKind.SOURCE_REGISTRY
    ),
    ConfigSample(
        "configs/source_dataset_mapping.example.json",
        ConfigSampleKind.SOURCE_DATASET_MAPPING,
    ),
    ConfigSample(
        "configs/automation_schedule.example.json",
        ConfigSampleKind.AUTOMATION_SCHEDULE,
    ),
    ConfigSample(
        "configs/market_calendar.example.json", ConfigSampleKind.MARKET_CALENDAR
    ),
    ConfigSample(
        "configs/master_context.example.json", ConfigSampleKind.MASTER_CONTEXT
    ),
)
