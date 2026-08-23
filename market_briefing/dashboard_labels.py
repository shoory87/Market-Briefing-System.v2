from __future__ import annotations

from .dashboard_models import DashboardStatus


BRIEFING_LABELS = {
    "morning_briefing": "오전",
    "morning_intraday_briefing": "오전 장중",
    "afternoon_briefing": "오후",
    "afternoon_intraday_briefing": "오후 장중",
    "closing_briefing": "장마감",
    "weekend_news_briefing": "주말 뉴스",
    "weekly_strategy_report": "주간 전략",
    "monthly_strategy_report": "월간 전략",
    "after_hours_briefing": "시간외",
}
STATUS_LABELS = {
    DashboardStatus.NORMAL: "정상",
    DashboardStatus.RUNNING: "진행 중",
    DashboardStatus.REVIEW: "주의",
    DashboardStatus.FAILED: "실패",
    DashboardStatus.PENDING: "미실행",
}
PIPELINE_LABELS = {
    "completed": "완료",
    "running": "진행 중",
    "started": "시작됨",
    "failed": "실패",
    "repair_required": "보정 필요",
    "skipped_not_due": "실행 시간 전",
    "not_due": "실행 시간 전",
    "pending": "대기",
}
DELIVERY_LABELS = {
    "send": "발송 가능",
    "ready_to_send": "발송 준비 완료",
    "repair_then_send": "보정 후 발송",
    "do_not_send": "미발송",
}
TELEGRAM_LABELS = {
    "ready": "발송 준비 완료",
    "sent": "발송 완료",
    "dry_run": "모의 발송 완료",
    "do_not_send": "미발송",
    "failed": "실패",
}
DURABLE_LABELS = {
    "completed": "저장 완료",
    "running": "저장 중",
    "failed": "저장 실패",
}


def display_label(value: str | None, labels: dict[str, str]) -> str:
    if value is None:
        return "대기"
    return labels.get(value, "상태 확인 필요")
