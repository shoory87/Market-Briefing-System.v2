from __future__ import annotations

import json
import unittest

from market_briefing.analyst_memo import _analyst_memo_prompt


class AnalystMemoPromptTests(unittest.TestCase):
    def test_closing_prompt_stays_below_provider_limit_with_live_input_shape(
        self,
    ) -> None:
        core_refs = [
            "raw_data.liquidity_snapshot.foreign_flow.kospi_net_buy_krw",
            "raw_data.liquidity_snapshot.institution_flow.kospi_net_buy_krw",
            "raw_data.liquidity_snapshot.program_trade.kospi_net_buy_krw",
        ]
        verified_facts = [
            {
                "fact_id": f"fact_{index:03d}",
                "text": "장마감 수급과 거래대금 근거 " + ("상세 설명 " * 35),
                "source": "C:/workspace/outputs/live/closing/briefing_input.json",
                "source_tier": "A",
                "verification_status": "confirmed",
                "numeric_values": [index + 1],
                "data_refs": [
                    core_refs[index]
                    if index < len(core_refs)
                    else f"raw_data.liquidity_snapshot.detail_{index}.value"
                ],
            }
            for index in range(8)
        ]
        source_health = {
            f"source_{index:02d}": {
                "status": "collected" if index < 16 else "licensed_required",
                "source_tier": "A",
                "access_method": "official_api",
                "collector_mode": "live",
                "record_group": "liquidity_snapshot",
                "output_keys": ["records", "market_snapshot", "source_refs"],
            }
            for index in range(17)
        }
        event_clusters = {
            "as_of_kst": "2026-07-16 16:10",
            "briefing_type": "closing_briefing",
            "clusters": [
                {
                    "cluster_id": f"cluster_{index:03d}",
                    "cluster_title": f"사건 클러스터 {index}",
                    "dominant_theme": "시장 구조와 산업 영향",
                    "verification_status": "confirmed",
                    "investment_impact_score": 80 - index,
                    "impact_rationale": "수급과 거래대금에 미치는 영향 " + ("근거 " * 35),
                    "event_ids": [f"event_{index}_{item}" for item in range(8)],
                    "fact_ids": [f"fact_{item:03d}" for item in range(8)],
                    "source_refs": [f"source_ref_{index}_{item}" for item in range(8)],
                    "data_refs": [f"raw_data.events.{index}.{item}" for item in range(8)],
                }
                for index in range(10)
            ],
            "dedupe_summary": {"input_count": 114, "cluster_count": 10},
        }
        structured_briefing = {
            "briefing_type": "closing_briefing",
            "title": "장마감 브리핑",
            "purpose": "장마감 시장 구조와 다음 거래일 변수를 해석한다.",
            "reader_question": "오늘 수급이 다음 거래일에도 이어질 수 있는가?",
            "one_line": "KOSPI 수급 방향을 중심으로 다음 거래일을 검증한다.",
            "market_character": "KOSPI 외국인·기관·프로그램 수급 중심 장세",
            "analyst_take": {
                f"field_{index}": "장마감 분석 문장 " + ("수급 거래대금 프로그램 " * 20)
                for index in range(12)
            },
            "narrative_blocks": [
                {"block_id": f"block_{index}", "text": "분석 문장 " * 40}
                for index in range(8)
            ],
            "summary_bullets": ["요약 문장 " * 25 for _ in range(8)],
            "risk_notes": ["조건형 리스크 문장 " * 20 for _ in range(8)],
            "judgment_refs": [
                {
                    "judgment_id": f"judgment_{index}",
                    "statement": "핵심 판단 " * 25,
                    "source_ref_ids": [f"source_ref_{index}_{item}" for item in range(8)],
                }
                for index in range(8)
            ],
            "source_refs": [
                {
                    "source_ref_id": f"source_ref_{index}",
                    "url": f"https://example.com/source/{index}",
                    "title": "공식 근거 " * 20,
                }
                for index in range(20)
            ],
        }
        baseline = {
            "as_of_kst": "2026-07-16 16:10",
            "briefing_type": "closing_briefing",
            "referenced_cluster_ids": [f"cluster_{index:03d}" for index in range(10)],
            "referenced_judgment_ids": [f"judgment_{index}" for index in range(8)],
            "evidence_constraints": ["새 사실과 숫자를 추가하지 않는다."],
        }

        prompt = _analyst_memo_prompt(
            master_context={
                "briefing_profile": {"focus": "장마감 구조 " * 30},
                "analyst_style": {"tone": "전문 애널리스트 " * 30},
                "quality_priorities": ["수급", "거래대금", "프로그램", "리스크"],
                "source_policy": source_health,
            },
            evidence_pack={
                "as_of_kst": "2026-07-16 16:10",
                "briefing_type": "closing_briefing",
                "verified_facts": verified_facts,
                "confirmed_events": [],
                "needs_confirmation": [],
                "source_health": source_health,
            },
            event_clusters=event_clusters,
            structured_briefing=structured_briefing,
            baseline=baseline,
        )

        payload = json.loads(prompt)
        compact_evidence = json.dumps(payload["evidence_pack"], ensure_ascii=False)
        self.assertLessEqual(len(prompt), 12_000)
        for data_ref in core_refs:
            self.assertIn(data_ref, compact_evidence)


if __name__ == "__main__":
    unittest.main()
