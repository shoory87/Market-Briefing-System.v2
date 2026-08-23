from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from .errors import MarketBriefingError
from .jsonio import load_json_file


SOURCE_TIERS = {"S", "A", "B", "C", "unrated"}
ACCESS_METHODS = {
    "official_api",
    "official_webpage",
    "rss",
    "official_download",
    "licensed_api",
}
REQUIRED_SOURCE_KEYS = {
    "source_id",
    "name",
    "source_tier",
    "access_method",
    "collector_stage",
    "output_keys",
    "briefing_types",
    "enabled",
}
KIS_LIQUIDITY_MARKETS: Final = frozenset({"KOSPI", "KOSDAQ"})
KIS_INVESTOR_PARAM_KEYS: Final = frozenset(
    {
        "FID_COND_MRKT_DIV_CODE",
        "FID_INPUT_ISCD",
        "FID_INPUT_ISCD_1",
        "FID_INPUT_ISCD_2",
    }
)
KIS_PROGRAM_PARAM_KEYS: Final = frozenset(
    {
        "FID_COND_MRKT_DIV_CODE",
        "FID_MRKT_CLS_CODE",
        "FID_SCTN_CLS_CODE",
        "FID_INPUT_ISCD",
        "FID_COND_MRKT_DIV_CODE1",
        "FID_INPUT_HOUR_1",
    }
)


class SourceRegistryError(MarketBriefingError):
    """Raised when source registry configuration is invalid."""


@dataclass(frozen=True)
class SourceRegistry:
    data: dict[str, Any]

    @property
    def schema_version(self) -> str:
        return str(self.data["schema_version"])

    @property
    def sources(self) -> list[dict[str, Any]]:
        return [source for source in self.data["sources"] if isinstance(source, dict)]

    def sources_for_briefing(self, briefing_type: str) -> list[dict[str, Any]]:
        required = self.data["briefing_requirements"].get(briefing_type)
        if not isinstance(required, list):
            raise SourceRegistryError(f"No source requirements for briefing_type={briefing_type}")
        source_by_id = {str(source["source_id"]): source for source in self.sources}
        return [
            source_by_id[source_id]
            for source_id in required
            if source_id in source_by_id and source_by_id[source_id].get("enabled") is True
        ]

    def output_keys_for_briefing(self, briefing_type: str) -> list[str]:
        keys: list[str] = []
        for source in self.sources_for_briefing(briefing_type):
            for key in source.get("output_keys", []):
                if isinstance(key, str) and key not in keys:
                    keys.append(key)
        return keys

    def source_health_template(self, briefing_type: str) -> dict[str, dict[str, str]]:
        return {
            str(source["source_id"]): {
                "status": "planned",
                "source_tier": str(source["source_tier"]),
                "access_method": str(source["access_method"]),
            }
            for source in self.sources_for_briefing(briefing_type)
        }


def load_source_registry(path: Path) -> SourceRegistry:
    data = load_json_file(path)
    validate_source_registry(data, path)
    return SourceRegistry(data)


def validate_source_registry(data: dict[str, Any], path: Path) -> None:
    for key in ("schema_version", "timezone", "default_cutoff_rule", "sources", "briefing_requirements"):
        if key not in data:
            raise SourceRegistryError(f"{path} is missing required key: {key}")
    if not isinstance(data["sources"], list) or not data["sources"]:
        raise SourceRegistryError("source registry sources must be a non-empty array")
    if not isinstance(data["briefing_requirements"], dict):
        raise SourceRegistryError("source registry briefing_requirements must be an object")

    source_ids: set[str] = set()
    for index, source in enumerate(data["sources"]):
        if not isinstance(source, dict):
            raise SourceRegistryError(f"sources[{index}] must be an object")
        missing = sorted(REQUIRED_SOURCE_KEYS - set(source))
        if missing:
            raise SourceRegistryError(f"sources[{index}] missing keys: {', '.join(missing)}")
        source_id = str(source["source_id"])
        if source_id in source_ids:
            raise SourceRegistryError(f"duplicate source_id: {source_id}")
        source_ids.add(source_id)
        if source["source_tier"] not in SOURCE_TIERS:
            raise SourceRegistryError(f"{source_id}.source_tier is invalid")
        if source["access_method"] not in ACCESS_METHODS:
            raise SourceRegistryError(f"{source_id}.access_method is invalid")
        if not isinstance(source["output_keys"], list) or not source["output_keys"]:
            raise SourceRegistryError(f"{source_id}.output_keys must be a non-empty array")
        if not isinstance(source["briefing_types"], list) or not source["briefing_types"]:
            raise SourceRegistryError(f"{source_id}.briefing_types must be a non-empty array")
        if source_id == "kis_market_liquidity":
            _validate_kis_liquidity_source(source)

    for briefing_type, required_sources in data["briefing_requirements"].items():
        if not isinstance(required_sources, list) or not required_sources:
            raise SourceRegistryError(f"{briefing_type} requirements must be a non-empty array")
        missing_sources = [source_id for source_id in required_sources if source_id not in source_ids]
        if missing_sources:
            raise SourceRegistryError(
                f"{briefing_type} references unknown sources: {', '.join(missing_sources)}"
            )


def _validate_kis_liquidity_source(source: dict[str, Any]) -> None:
    markets = source.get("markets")
    if not isinstance(markets, list):
        raise SourceRegistryError(
            "kis_market_liquidity.markets must contain KOSPI and KOSDAQ"
        )
    market_names = {
        str(item.get("market", ""))
        for item in markets
        if isinstance(item, dict)
    }
    if market_names != KIS_LIQUIDITY_MARKETS:
        raise SourceRegistryError(
            "kis_market_liquidity.markets must contain KOSPI and KOSDAQ"
        )
    for item in markets:
        if not isinstance(item, dict):
            raise SourceRegistryError("kis_market_liquidity market config is invalid")
        market = str(item.get("market", ""))
        _require_param_keys(
            label=f"kis_market_liquidity.{market}.investor_params",
            value=item.get("investor_params"),
            required=KIS_INVESTOR_PARAM_KEYS,
        )
        _require_param_keys(
            label=f"kis_market_liquidity.{market}.program_params",
            value=item.get("program_params"),
            required=KIS_PROGRAM_PARAM_KEYS,
        )


def _require_param_keys(
    *,
    label: str,
    value: Any,
    required: frozenset[str],
) -> None:
    if not isinstance(value, dict):
        missing = sorted(required)
    else:
        missing = sorted(required - set(value))
    if missing:
        raise SourceRegistryError(
            f"{label} missing keys: {', '.join(missing)}"
        )
