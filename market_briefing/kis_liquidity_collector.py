from __future__ import annotations

import urllib.parse

from . import collectors as collector_core
from .json_types import JsonObject
from .kis_liquidity_contract import (
    INVESTOR_FIELDS,
    INVESTOR_PATH,
    PROGRAM_PATH,
    PROGRAM_TR_ID,
    KIS_API_ROOT,
    KisCollectionSession,
    KisEndpointRequest,
    KisLiquidityError,
    amount_multiplier,
    first_output_row,
    investor_records,
    investor_request,
    program_record,
    raise_on_provider_error,
    required_market_configs,
)
from .time_utils import now_kst


def _current_retrieval_timestamp(context: collector_core.CollectorContext) -> str:
    requested_date = collector_core.parse_as_of(context.as_of_kst).date()
    current_time = now_kst()
    if requested_date != current_time.date():
        raise KisLiquidityError(
            "KIS program quotation is today-only; historical or future collection is blocked"
        )
    return current_time.strftime("%Y-%m-%d %H:%M:%S")


class KisMarketLiquidityCollector(collector_core.BaseCollector):
    """Collect read-only Korean market investor and program direction from KIS."""

    required_env = ("KIS_APP_KEY", "KIS_APP_SECRET")

    def _collect(
        self,
        context: collector_core.CollectorContext,
    ) -> collector_core.CollectorResult:
        retrieved_at_kst = _current_retrieval_timestamp(context)
        multiplier = amount_multiplier(context.source.get("amount_multiplier_krw"))
        access_token = collector_core.kis_access_token(context)
        session = KisCollectionSession(
            context=context,
            headers={
                "authorization": f"Bearer {access_token}",
                "appkey": context.runtime.value("KIS_APP_KEY"),
                "appsecret": context.runtime.value("KIS_APP_SECRET"),
            },
            multiplier=multiplier,
            retrieved_at_kst=retrieved_at_kst,
        )
        markets = required_market_configs(context.source.get("markets"))
        records: list[JsonObject] = []
        for market in markets:
            investor_row = self._request_row(session, investor_request(session, market))
            records.extend(
                investor_records(
                    session=session,
                    market=market.market,
                    row=investor_row,
                )
            )
            program_row = self._request_row(
                session,
                KisEndpointRequest(
                    path=PROGRAM_PATH,
                    tr_id=PROGRAM_TR_ID,
                    params=market.program_params,
                ),
            )
            normalized_program = program_record(
                session=session,
                market=market.market,
                row=program_row,
            )
            if normalized_program is not None:
                records.append(normalized_program)

        expected_record_count = len(markets) * (len(INVESTOR_FIELDS) + 1)
        if len(records) != expected_record_count:
            raise KisLiquidityError(
                "KIS liquidity response is incomplete; no partial records were promoted"
            )
        return collector_core.CollectorResult(
            status="collected",
            record_group="liquidity_snapshot",
            records=records,
            notes=[
                "KIS read-only investor and program quotation records were normalized; order and account endpoints are excluded."
            ],
        )

    def _request_row(
        self,
        session: KisCollectionSession,
        request: KisEndpointRequest,
    ) -> JsonObject:
        if not request.params:
            return {}
        url = (
            f"{KIS_API_ROOT}{request.path}?"
            f"{urllib.parse.urlencode(request.params)}"
        )
        payload = collector_core.http_get_json(
            url,
            headers={**session.headers, "tr_id": request.tr_id},
            timeout=collector_core._collector_timeout(session.context.runtime),
        )
        raise_on_provider_error(payload)
        return first_output_row(payload.get("output"))
