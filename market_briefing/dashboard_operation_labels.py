from __future__ import annotations

from typing import Final


OPERATION_LABELS: Final = {
    "run_sample": "샘플 실행",
    "run_provider": "실제 모델 검증",
    "retry_failed": "실패 재시도",
    "pause_scheduler": "자동 실행 일시정지",
    "resume_scheduler": "자동 실행 재개",
    "apply_safe_profile": "전체 안전 프로필",
    "apply_core3_live_profile": "핵심 3종 자동 운영",
    "run_live_due": "제한 실발송",
}
LLM_LABELS: Final = {
    "sample": "안전 검증",
    "live": "실제 모델",
    "unknown": "상태 미확인",
}
TELEGRAM_LABELS: Final = {
    "dry_run": "미발송",
    "live": "실발송",
    "unknown": "상태 미확인",
}
SCHEDULER_LABELS: Final = {
    "enabled": "자동 실행",
    "paused": "일시정지",
    "unknown": "상태 미확인",
    "unchanged": "유지",
    "pause": "일시정지",
    "resume": "재개",
}
