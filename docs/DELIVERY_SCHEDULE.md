# DELIVERY_SCHEDULE.md

## Runtime due-time gate

`scheduled-briefing-job --due-only`는 시장 캘린더와 발송 시각을 모두 통과해야 실행한다.

```text
schedule_due = calendar_due AND time_due
time_due = evaluated_at_kst >= send_at_kst
```

같은 영업일이어도 발송 시각 전 수동 실행은 `skipped_not_due`로 종료하며 수집, LLM, Telegram 단계에 진입하지 않는다. 미래 컷오프를 `as_of_kst`로 표시한 사전 실행 산출물은 운영 증거로 인정하지 않는다.

모든 시간은 `Asia/Seoul` KST 기준이다.

데이터 컷오프는 모든 브리핑에서 발송 10분 전으로 고정한다.

| 브리핑 | briefing_type | 발송 시간 | 데이터 컷오프 | 발송 정책 |
|---|---|---:|---:|---|
| 오전 | `morning_briefing` | 08:00 | 07:50 | 정규 고정 |
| 오전장중 | `morning_intraday_briefing` | 10:40 | 10:30 | 정규 고정 |
| 오후 | `afternoon_briefing` | 12:30 | 12:20 | 정규 고정 |
| 오후장중 | `afternoon_intraday_briefing` | 14:20 | 14:10 | 정규 고정 |
| 장마감 | `closing_briefing` | 16:20 | 16:10 | 정규 고정 |
| 주말뉴스 | `weekend_news_briefing` | 다음 영업일 전날 07:40 | 07:30 | 정규 고정 |
| 주간 전략 리포트 | `weekly_strategy_report` | 다음 주 첫 영업일 전날 20:00 | 19:50 | 정규 고정 |
| 월간 전략 리포트 | `monthly_strategy_report` | 다음 달 첫 영업일 전날 20:00 | 19:50 | 정규 고정 |
| 시간외 | `after_hours_briefing` | 20:30 | 20:20 | 비정규 조건부 |

## 공통 컷오프 원칙

```text
as_of_kst = 해당 브리핑의 데이터 컷오프 시각
published_at / data_as_of_kst는 컷오프 이전 데이터만 허용
컷오프 이후 이벤트는 다음 정규 브리핑 입력 후보로 넘긴다
```

`retrieved_at`은 실제 조회시각을 기록하며 과거 시각으로 바꾸지 않는다. 정규장 종료 후
조회한 공식 장마감 스냅샷은 다음 조건을 모두 만족할 때만 현재 브리핑에 포함할 수 있다.

```text
- 공식 API가 정규장 종료 후에도 같은 최종 장마감 데이터를 반환한다고 명시
- data_as_of_kst가 정규장 종료시각이며 브리핑 컷오프 이전
- retrieved_at에 실제 조회시각 보존
- provider business date가 대상 거래일과 일치
```

뉴스·공시·지표 이벤트에는 이 예외를 적용하지 않는다.

정규 브리핑은 데이터가 부족해도 결방하지 않는다. 다만 최종 발송문에는 `확인 필요`, `데이터 없음`, `자료 없음` 같은 라벨을 직접 노출하지 않는다.

시간외 브리핑은 다음 조건을 만족할 때만 발송 후보가 된다.

```text
- after_hours_trigger 존재
- quality_score >= 85
- professional_quality.score >= 88
- professional_quality.issue_codes == []
- unresolved BLOCK 없음
- Telegram parts <= 2
```

조건 미달 시 `do_not_send`로 기록하고 Telegram API를 호출하지 않는다.

## 시장 시간 기준

```text
KRX 정규장: 09:00~15:30
KRX 시간외: 15:40~18:00
NXT 프리마켓: 08:00~08:50
NXT 메인마켓: 09:00:30~15:20
NXT 애프터마켓: 15:40~20:00
```

참고:

```text
KRX: https://global.krx.co.kr/contents/GLB/06/0602/0602010201/GLB0602010201T1.jsp
Nextrade: https://www.nextrade.co.kr/en/transactionSys/content.do
FSC: https://www.fsc.go.kr/eng/pr010101/82268
```
