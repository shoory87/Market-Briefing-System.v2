from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file


SOURCE_DATASET_MAPPING_SCHEMA_VERSION = "source_dataset_mapping.v1"
SOURCE_DATASET_MAPPING_STAGE = "phase8_source_dataset_mapping"


class SourceDatasetMappingError(MarketBriefingError):
    """Raised when source dataset mapping configuration is invalid."""


@dataclass(frozen=True)
class SourceDatasetMapping:
    data: dict[str, Any]

    @property
    def schema_version(self) -> str:
        return str(self.data["schema_version"])

    @property
    def mapping_stage(self) -> str:
        return str(self.data["mapping_stage"])

    def source_config(self, source_id: str) -> dict[str, Any] | None:
        sources = self.data.get("sources", {})
        if not isinstance(sources, dict):
            return None
        value = sources.get(source_id)
        return value if isinstance(value, dict) else None

    def macro_alias(self, source_id: str, metric_id: str) -> dict[str, Any] | None:
        aliases = self.data.get("macro_metric_aliases", {})
        if not isinstance(aliases, dict):
            return None
        source_aliases = aliases.get(source_id, {})
        if not isinstance(source_aliases, dict):
            return None
        value = source_aliases.get(metric_id)
        return value if isinstance(value, dict) else None

    def market_key(self, value: Any) -> str | None:
        aliases = self.data.get("market_aliases", {})
        key = str(value or "").strip()
        if not key or not isinstance(aliases, dict):
            return None
        mapped = aliases.get(key) or aliases.get(key.upper())
        return str(mapped) if mapped else None

    def investor_key(self, value: Any) -> str | None:
        aliases = self.data.get("investor_aliases", {})
        key = str(value or "").strip()
        if not key or not isinstance(aliases, dict):
            return None
        mapped = aliases.get(key) or aliases.get(key.lower()) or aliases.get(key.upper())
        return str(mapped) if mapped else None


def load_source_dataset_mapping(path: Path) -> SourceDatasetMapping:
    data = load_json_file(path)
    validate_source_dataset_mapping(data, path)
    return SourceDatasetMapping(data)


def validate_source_dataset_mapping(data: dict[str, Any], path: Path) -> None:
    for key in ("schema_version", "mapping_stage", "sources"):
        if key not in data:
            raise SourceDatasetMappingError(f"{path}: missing {key}")
    if data["schema_version"] != SOURCE_DATASET_MAPPING_SCHEMA_VERSION:
        raise SourceDatasetMappingError(
            f"{path}: schema_version must be {SOURCE_DATASET_MAPPING_SCHEMA_VERSION}"
        )
    if data["mapping_stage"] != SOURCE_DATASET_MAPPING_STAGE:
        raise SourceDatasetMappingError(
            f"{path}: mapping_stage must be {SOURCE_DATASET_MAPPING_STAGE}"
        )
    sources = data["sources"]
    if not isinstance(sources, dict) or not sources:
        raise SourceDatasetMappingError(f"{path}: sources must be a non-empty object")

    for source_id, config in sources.items():
        if not isinstance(source_id, str) or not source_id:
            raise SourceDatasetMappingError(f"{path}: source id must be a non-empty string")
        if not isinstance(config, dict):
            raise SourceDatasetMappingError(f"{path}: {source_id} must be an object")
        for key in ("target_group", "record_types", "mapping_policy"):
            if key not in config:
                raise SourceDatasetMappingError(f"{path}: {source_id}.{key} is required")
        if config["target_group"] not in {
            "events",
            "market_snapshot",
            "liquidity_snapshot",
            "after_hours_snapshot",
            "macro_snapshot",
        }:
            raise SourceDatasetMappingError(f"{path}: {source_id}.target_group is invalid")
        record_types = config["record_types"]
        if not isinstance(record_types, list) or not all(isinstance(item, str) for item in record_types):
            raise SourceDatasetMappingError(f"{path}: {source_id}.record_types must be a string array")
        if config["mapping_policy"] != "explicit_fields_only":
            raise SourceDatasetMappingError(
                f"{path}: {source_id}.mapping_policy must be explicit_fields_only"
            )


def apply_dataset_mapping(
    raw_data: dict[str, Any],
    mapping: SourceDatasetMapping | None,
) -> dict[str, Any]:
    if mapping is None:
        return raw_data
    existing_metadata = raw_data.get("mapping_metadata")
    if (
        isinstance(existing_metadata, dict)
        and existing_metadata.get("mapping_stage") == SOURCE_DATASET_MAPPING_STAGE
    ):
        return raw_data

    result = deepcopy(raw_data)
    _ensure_base_containers(result)
    metadata = {
        "schema_version": SOURCE_DATASET_MAPPING_SCHEMA_VERSION,
        "mapping_stage": SOURCE_DATASET_MAPPING_STAGE,
        "policy": "No facts, numbers, or labels are inferred; only explicit provider fields are promoted.",
        "applied_sources": [],
        "mapped_record_count": 0,
        "unmapped_record_count": 0,
    }
    applied_sources: set[str] = set()

    for group in ("market_snapshot", "liquidity_snapshot", "after_hours_snapshot", "macro_snapshot"):
        records = _records(result, group)
        for record in records:
            if not isinstance(record, dict):
                continue
            source_id = str(record.get("source_id", "")).strip()
            source_config = mapping.source_config(source_id)
            if not source_config:
                metadata["unmapped_record_count"] += 1
                continue
            if not _record_type_allowed(record, source_config):
                metadata["unmapped_record_count"] += 1
                continue

            mapped = _map_record(result, record, source_config, mapping)
            if mapped:
                metadata["mapped_record_count"] += 1
                applied_sources.add(source_id)
            else:
                metadata["unmapped_record_count"] += 1

    metadata["applied_sources"] = sorted(applied_sources)
    result["mapping_metadata"] = metadata
    return result


def _map_record(
    raw_data: dict[str, Any],
    record: dict[str, Any],
    source_config: dict[str, Any],
    mapping: SourceDatasetMapping,
) -> bool:
    target_group = str(source_config.get("target_group", ""))
    if target_group == "market_snapshot":
        return _map_market_record(raw_data, record, mapping)
    if target_group == "liquidity_snapshot":
        return _map_liquidity_record(raw_data, record, mapping)
    if target_group == "after_hours_snapshot":
        return _map_after_hours_record(raw_data, record)
    if target_group == "macro_snapshot":
        return _map_macro_record(raw_data, record, mapping)
    return False


def _map_market_record(
    raw_data: dict[str, Any],
    record: dict[str, Any],
    mapping: SourceDatasetMapping,
) -> bool:
    record_type = str(record.get("record_type", ""))
    market_snapshot = _object(raw_data, "market_snapshot")
    if record_type == "market_quote":
        quote = _market_quote(record)
        if not quote:
            return False
        _list_at(market_snapshot, "stock_quotes").append(quote)
        return True

    if record_type in {"market_index", "index_snapshot"}:
        market_key = mapping.market_key(record.get("market") or record.get("index_id") or record.get("metric_id"))
        if not market_key:
            return False
        index_data = market_snapshot.setdefault(market_key, {})
        if not isinstance(index_data, dict):
            return False
        changed = False
        for output_key, input_keys in {
            "level": ("level", "index_value", "close", "value"),
            "change_pct": ("change_pct", "change_percent", "fluctuation_rate"),
            "trading_value_krw": ("trading_value_krw", "acc_trdval", "trading_value"),
        }.items():
            value = _first_present(record, input_keys)
            if value is not None:
                index_data[output_key] = _number_or_original(value)
                changed = True
        if changed:
            index_data["source_id"] = record.get("source_id")
            index_data["published_at"] = record.get("published_at")
            index_data["verification_status"] = record.get("verification_status")
        return changed

    if record_type == "turnover_top":
        item = _compact_record(
            record,
            ("rank", "ticker", "symbol", "name", "sector", "trading_value_krw", "change_pct"),
        )
        if not item:
            return False
        _list_at(raw_data, "turnover_top").append(item)
        return True
    if record_type in {"public_data_item", "stock_price_info"}:
        quote = _data_go_stock_quote(record)
        if not quote:
            return False
        _list_at(market_snapshot, "stock_quotes").append(quote)
        return True
    if record_type == "listed_company_info":
        company = _data_go_listed_company(record)
        if not company:
            return False
        _list_at(market_snapshot, "listed_companies").append(company)
        return True
    return False


def _map_liquidity_record(
    raw_data: dict[str, Any],
    record: dict[str, Any],
    mapping: SourceDatasetMapping,
) -> bool:
    record_type = str(record.get("record_type", ""))
    liquidity = _object(raw_data, "liquidity_snapshot")
    if record_type == "investor_flow":
        investor_key = mapping.investor_key(record.get("investor") or record.get("investor_type"))
        market_key = mapping.market_key(record.get("market") or record.get("market_id"))
        value = _first_present(record, ("net_buy_krw", "net_amount_krw", "value"))
        if not investor_key or not market_key or value is None:
            return False
        target = liquidity.setdefault(investor_key, {})
        if not isinstance(target, dict):
            return False
        target[f"{market_key}_net_buy_krw"] = _number_or_original(value)
        target["source_id"] = record.get("source_id")
        target["published_at"] = record.get("published_at")
        target["data_as_of_kst"] = record.get("data_as_of_kst")
        target["verification_status"] = record.get("verification_status")
        return True

    if record_type == "investor_top_net_buy":
        investor_key = mapping.investor_key(record.get("investor") or record.get("investor_type"))
        if not investor_key:
            return False
        target = liquidity.setdefault(investor_key, {})
        if not isinstance(target, dict):
            return False
        item = _compact_record(record, ("ticker", "symbol", "name", "sector", "net_buy_krw"))
        if not item:
            return False
        _list_at(target, "top_net_buy").append(item)
        return True

    if record_type == "program_trade":
        market_key = mapping.market_key(record.get("market") or record.get("market_id"))
        value = _first_present(record, ("net_buy_krw", "net_amount_krw", "value"))
        if not market_key or value is None:
            return False
        target = liquidity.setdefault("program_trade", {})
        if not isinstance(target, dict):
            return False
        numeric_value = _number_or_original(value)
        target[f"{market_key}_net_buy_krw"] = numeric_value
        if market_key == "kospi" or "direction" not in target:
            target["direction"] = _direction(numeric_value)
        target["source_id"] = record.get("source_id")
        target["published_at"] = record.get("published_at")
        target["data_as_of_kst"] = record.get("data_as_of_kst")
        target["verification_status"] = record.get("verification_status")
        return True

    if record_type in {"etf_theme_flow", "theme_flow"}:
        value = _first_present(record, ("net_flow_krw", "net_buy_krw", "value"))
        theme = str(record.get("theme") or record.get("name") or record.get("metric_id") or "").strip()
        if not theme or value is None:
            return False
        numeric_value = _number_or_original(value)
        _list_at(liquidity, "etf_theme_flows").append(
            {
                "theme": theme,
                "net_flow_krw": numeric_value,
                "flow_direction": _flow_direction(numeric_value),
                "source_id": record.get("source_id"),
                "published_at": record.get("published_at"),
                "verification_status": record.get("verification_status"),
            }
        )
        return True
    return False


def _map_after_hours_record(raw_data: dict[str, Any], record: dict[str, Any]) -> bool:
    record_type = str(record.get("record_type", ""))
    if record_type == "official_webpage_snapshot":
        return False
    after_hours = _object(raw_data, "after_hours_snapshot")
    if record_type in {"after_hours_quote", "market_quote"}:
        quote = _market_quote(record)
        if not quote:
            return False
        _list_at(after_hours, "quotes").append(quote)
        return True
    trigger = _compact_record(
        record,
        ("record_id", "record_type", "headline", "symbol", "value", "change_pct", "change_percent"),
    )
    if not trigger:
        return False
    trigger["source_id"] = record.get("source_id")
    trigger["published_at"] = record.get("published_at")
    trigger["verification_status"] = record.get("verification_status")
    _list_at(after_hours, "triggers").append(trigger)
    return True


def _map_macro_record(
    raw_data: dict[str, Any],
    record: dict[str, Any],
    mapping: SourceDatasetMapping,
) -> bool:
    metric_id = str(record.get("metric_id") or record.get("symbol") or "").strip()
    value = _first_present(record, ("value", "price", "rate"))
    if not metric_id or value is None:
        return False
    macro_snapshot = _object(raw_data, "macro_snapshot")
    observation = {
        "metric_id": metric_id,
        "value": _number_or_original(value),
        "source_id": record.get("source_id"),
        "source_tier": record.get("source_tier"),
        "published_at": record.get("published_at"),
        "retrieved_at": record.get("retrieved_at"),
        "verification_status": record.get("verification_status"),
    }
    change_pct = _first_present(record, ("change_pct", "change_percent"))
    if change_pct is not None:
        observation["change_pct"] = _number_or_original(change_pct)

    metrics = macro_snapshot.setdefault("metrics", {})
    if not isinstance(metrics, dict):
        return False
    metrics[metric_id] = observation

    alias = mapping.macro_alias(str(record.get("source_id", "")), metric_id)
    if alias:
        target_path = str(alias.get("target_path", "")).strip()
        if target_path:
            mapped = dict(observation)
            if alias.get("label"):
                mapped["label"] = alias["label"]
            if alias.get("unit"):
                mapped["unit"] = alias["unit"]
            _set_path(raw_data, target_path, mapped)
    return True


def _ensure_base_containers(raw_data: dict[str, Any]) -> None:
    raw_data.setdefault("events", [])
    raw_data.setdefault("turnover_top", [])
    for key in ("market_snapshot", "liquidity_snapshot", "after_hours_snapshot", "macro_snapshot"):
        value = raw_data.setdefault(key, {})
        if isinstance(value, dict):
            value.setdefault("records", [])


def _records(raw_data: dict[str, Any], group: str) -> list[Any]:
    value = raw_data.get(group)
    if not isinstance(value, dict):
        return []
    records = value.get("records", [])
    return records if isinstance(records, list) else []


def _record_type_allowed(record: dict[str, Any], source_config: dict[str, Any]) -> bool:
    allowed = source_config.get("record_types", [])
    if not isinstance(allowed, list):
        return False
    return str(record.get("record_type", "")) in {str(item) for item in allowed}


def _object(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if isinstance(value, dict):
        return value
    value = {}
    parent[key] = value
    return value


def _list_at(parent: dict[str, Any], key: str) -> list[Any]:
    value = parent.get(key)
    if isinstance(value, list):
        return value
    value = []
    parent[key] = value
    return value


def _first_present(record: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    return None


def _number_or_original(value: Any) -> Any:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value).strip()
    if not text:
        return value
    cleaned = text.replace(",", "").replace("%", "")
    try:
        return float(cleaned)
    except ValueError:
        return value


def _direction(value: Any) -> str:
    number = value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    if number is None:
        return ""
    if number > 0:
        return "net_buy"
    if number < 0:
        return "net_sell"
    return "neutral"


def _flow_direction(value: Any) -> str:
    direction = _direction(value)
    if direction == "net_buy":
        return "inflow"
    if direction == "net_sell":
        return "outflow"
    return "neutral"


def _market_quote(record: dict[str, Any]) -> dict[str, Any]:
    symbol = str(record.get("symbol") or record.get("ticker") or "").strip()
    value = _first_present(record, ("value", "price", "close"))
    if not symbol or value is None:
        return {}
    quote = {
        "symbol": symbol,
        "price": _number_or_original(value),
        "source_id": record.get("source_id"),
        "published_at": record.get("published_at"),
        "verification_status": record.get("verification_status"),
    }
    change = _first_present(record, ("change_pct", "change_percent"))
    if change is not None:
        quote["change_pct"] = _number_or_original(change)
    return quote


def _data_go_stock_quote(record: dict[str, Any]) -> dict[str, Any]:
    payload = record.get("payload", {})
    if not isinstance(payload, dict):
        return {}
    symbol = str(payload.get("srtnCd") or payload.get("ticker") or payload.get("symbol") or "").strip()
    value = _first_present(payload, ("clpr", "close", "price", "value"))
    if not symbol or value is None:
        return {}
    quote = {
        "symbol": symbol,
        "price": _number_or_original(value),
        "source_id": record.get("source_id"),
        "published_at": payload.get("basDt") or record.get("published_at"),
        "verification_status": record.get("verification_status"),
    }
    name = str(payload.get("itmsNm") or payload.get("name") or "").strip()
    if name:
        quote["name"] = name
    change_pct = _first_present(payload, ("fltRt", "change_pct", "change_percent"))
    if change_pct is not None:
        quote["change_pct"] = _number_or_original(change_pct)
    trading_value = _first_present(payload, ("trPrc", "trading_value_krw"))
    if trading_value is not None:
        quote["trading_value_krw"] = _number_or_original(trading_value)
    return quote


def _data_go_listed_company(record: dict[str, Any]) -> dict[str, Any]:
    payload = record.get("payload", {})
    if not isinstance(payload, dict):
        return {}
    symbol = str(payload.get("srtnCd") or payload.get("ticker") or payload.get("symbol") or "").strip()
    name = str(payload.get("itmsNm") or payload.get("corpNm") or payload.get("name") or "").strip()
    if not symbol and not name:
        return {}
    return {
        "symbol": symbol,
        "name": name,
        "market": payload.get("mrktCtg"),
        "source_id": record.get("source_id"),
        "published_at": payload.get("basDt") or record.get("published_at"),
        "verification_status": record.get("verification_status"),
    }


def _compact_record(record: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in keys:
        if key in record and record[key] not in (None, ""):
            output_key = "ticker" if key == "symbol" and "ticker" not in result else key
            result[output_key] = _number_or_original(record[key])
    return result


def _set_path(raw_data: dict[str, Any], target_path: str, value: Any) -> None:
    parts = [part for part in target_path.split(".") if part]
    if not parts:
        return
    current: dict[str, Any] = raw_data
    for part in parts[:-1]:
        next_value = current.get(part)
        if not isinstance(next_value, dict):
            next_value = {}
            current[part] = next_value
        current = next_value
    current[parts[-1]] = value
