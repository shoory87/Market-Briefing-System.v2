from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from . import collectors as collector_core
from .json_types import JsonObject, JsonValue
from .source_registry import (
    KIS_INVESTOR_PARAM_KEYS,
    KIS_LIQUIDITY_MARKETS,
    KIS_PROGRAM_PARAM_KEYS,
)


KIS_API_ROOT: Final = "https://openapi.koreainvestment.com:9443"
INVESTOR_PATH: Final = (
    "/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market"
)
PROGRAM_PATH: Final = "/uapi/domestic-stock/v1/quotations/comp-program-trade-today"
INVESTOR_TR_ID: Final = "FHPTJ04040000"
PROGRAM_TR_ID: Final = "FHPPG04600101"
INVESTOR_FIELDS: Final = (
    ("foreign", "frgn_ntby_tr_pbmn"),
    ("institution", "orgn_ntby_tr_pbmn"),
    ("individual", "prsn_ntby_tr_pbmn"),
    ("financial_investment", "scrt_ntby_tr_pbmn"),
    ("fund", "fund_ntby_tr_pbmn"),
)


class KisLiquidityError(ValueError):
    """Raised when the configured KIS liquidity contract cannot be honored."""


@dataclass(frozen=True, slots=True)
class KisMarketRequest:
    market: str
    investor_params: dict[str, str]
    program_params: dict[str, str]


@dataclass(frozen=True, slots=True)
class KisEndpointRequest:
    path: str
    tr_id: str
    params: dict[str, str]


@dataclass(frozen=True, slots=True)
class KisCollectionSession:
    context: collector_core.CollectorContext
    headers: dict[str, str]
    multiplier: float
    retrieved_at_kst: str


def required_market_configs(value: JsonValue) -> list[KisMarketRequest]:
    markets = _market_configs(value)
    if {item.market for item in markets} != KIS_LIQUIDITY_MARKETS:
        raise KisLiquidityError("KIS liquidity config must contain KOSPI and KOSDAQ")
    for market in markets:
        missing_investor = KIS_INVESTOR_PARAM_KEYS - set(market.investor_params)
        missing_program = KIS_PROGRAM_PARAM_KEYS - set(market.program_params)
        if missing_investor or missing_program:
            missing = sorted(missing_investor | missing_program)
            raise KisLiquidityError(
                f"KIS liquidity config for {market.market} is missing: {', '.join(missing)}"
            )
    return markets


def investor_request(
    session: KisCollectionSession,
    market: KisMarketRequest,
) -> KisEndpointRequest:
    date = collector_core.parse_as_of(session.context.as_of_kst).strftime("%Y%m%d")
    return KisEndpointRequest(
        path=INVESTOR_PATH,
        tr_id=INVESTOR_TR_ID,
        params={
            **market.investor_params,
            "FID_INPUT_DATE_1": date,
            "FID_INPUT_DATE_2": date,
        },
    )


def amount_multiplier(value: JsonValue) -> float:
    if isinstance(value, bool):
        raise KisLiquidityError("KIS amount_multiplier_krw must be a positive number")
    try:
        multiplier = float(value)
    except (TypeError, ValueError) as exc:
        raise KisLiquidityError("KIS amount_multiplier_krw must be configured") from exc
    if multiplier <= 0:
        raise KisLiquidityError("KIS amount_multiplier_krw must be a positive number")
    return multiplier


def first_output_row(value: JsonValue) -> JsonObject:
    if isinstance(value, dict):
        return value
    if not isinstance(value, list):
        return {}
    for item in value:
        if isinstance(item, dict):
            return item
    return {}


def raise_on_provider_error(payload: JsonObject) -> None:
    result_code = payload.get("rt_cd")
    if result_code not in (None, 0, "0"):
        provider_code = str(payload.get("msg_cd", "unknown_error")).strip()
        provider_message = collector_core._safe_error_message(
            KisLiquidityError(str(payload.get("msg1", "provider rejected request")))
        )
        raise KisLiquidityError(
            f"KIS read-only quotation failure [{provider_code}]: {provider_message}"
        )


def investor_records(
    *,
    session: KisCollectionSession,
    market: str,
    row: JsonObject,
) -> list[JsonObject]:
    records: list[JsonObject] = []
    data_as_of_kst = _regular_session_close_kst(session, row)
    for investor, field in INVESTOR_FIELDS:
        provider_value = row.get(field)
        net_buy_krw = _scaled_krw(provider_value, session.multiplier)
        if net_buy_krw is None:
            continue
        record = collector_core.base_record(
            session.context,
            url=f"{KIS_API_ROOT}{INVESTOR_PATH}",
        )
        record.update(
            {
                "record_id": f"kis:investor-flow:{market.lower()}:{investor}",
                "record_type": "investor_flow",
                "market": market,
                "investor": investor,
                "net_buy_krw": net_buy_krw,
                "provider_field": field,
                "provider_value": provider_value,
                "amount_multiplier_krw": session.multiplier,
                "retrieved_at": session.retrieved_at_kst,
                "published_at": data_as_of_kst,
                "data_as_of_kst": data_as_of_kst,
                "verification_status": "confirmed",
            }
        )
        records.append(record)
    return records


def program_record(
    *,
    session: KisCollectionSession,
    market: str,
    row: JsonObject,
) -> JsonObject | None:
    field = "whol_smtn_ntby_tr_pbmn"
    provider_value = row.get(field)
    net_buy_krw = _scaled_krw(provider_value, session.multiplier)
    if net_buy_krw is None:
        return None
    data_as_of_kst = _regular_session_close_kst(session, row)
    record = collector_core.base_record(
        session.context,
        url=f"{KIS_API_ROOT}{PROGRAM_PATH}",
    )
    record.update(
        {
            "record_id": f"kis:program-trade:{market.lower()}",
            "record_type": "program_trade",
            "market": market,
            "net_buy_krw": net_buy_krw,
            "provider_field": field,
            "provider_value": provider_value,
            "amount_multiplier_krw": session.multiplier,
            "retrieved_at": session.retrieved_at_kst,
            "published_at": data_as_of_kst,
            "data_as_of_kst": data_as_of_kst,
            "provider_observation_time": str(
                row.get("bsop_hour") or row.get("stck_cntg_hour") or ""
            ),
            "verification_status": "confirmed",
        }
    )
    return record


def _regular_session_close_kst(
    session: KisCollectionSession,
    row: JsonObject,
) -> str:
    requested_date = collector_core.parse_as_of(
        session.context.as_of_kst
    ).date().isoformat()
    provider_date = str(row.get("stck_bsop_date", "")).strip()
    if provider_date:
        if len(provider_date) != 8 or not provider_date.isdigit():
            raise KisLiquidityError("KIS business date has an invalid format")
        normalized_date = (
            f"{provider_date[:4]}-{provider_date[4:6]}-{provider_date[6:8]}"
        )
        if normalized_date != requested_date:
            raise KisLiquidityError(
                "KIS business date does not match the requested briefing date"
            )
    else:
        normalized_date = requested_date
    return f"{normalized_date} 15:30:00"


def _market_configs(value: JsonValue) -> list[KisMarketRequest]:
    if not isinstance(value, list):
        return []
    requests: list[KisMarketRequest] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        market = str(item.get("market", "")).strip()
        if not market:
            continue
        requests.append(
            KisMarketRequest(
                market=market,
                investor_params=_request_params(item.get("investor_params")),
                program_params=_request_params(item.get("program_params")),
            )
        )
    return requests


def _request_params(value: JsonValue) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key): str(item)
        for key, item in value.items()
        if str(key).strip()
    }


def _scaled_krw(value: JsonValue, multiplier: float) -> int | float | None:
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = float(str(value).replace(",", "")) * multiplier
    except ValueError:
        return None
    return int(number) if number.is_integer() else number
