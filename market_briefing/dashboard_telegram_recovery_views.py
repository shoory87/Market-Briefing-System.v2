from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from .dashboard_telegram_recovery_status import (
    DashboardRecoveryState,
    DashboardRecoveryStatus,
)
from .telegram_recovery_audit_projection import AuditIntegrity


@dataclass(frozen=True, slots=True)
class RecoveryStatePresentation:
    label: str
    tone: str
    guidance_prefix: str
    guidance_group: str
    allows_preview: bool
    allows_reconciliation: bool
    allows_audit_repair: bool = False


@dataclass(frozen=True, slots=True)
class RecoveryCaseView:
    case_id: str
    state_code: str
    state: RecoveryStatePresentation
    read_only: bool
    integrity_label: str
    integrity_available: bool
    known_message_ids: tuple[int, ...]
    retry_at: str | None
    attempt_count: int
    confirmation_count: int
    unknown_count: int
    reason_codes: tuple[str, ...]


_PRESENTATIONS: Final = {
    DashboardRecoveryState.ACTION_REQUIRED: RecoveryStatePresentation(
        "조치 필요",
        "warning",
        "아직 보내지 않은",
        "가장 낮은 part만 승인할 수 있습니다.",
        True,
        False,
    ),
    DashboardRecoveryState.EXECUTING: RecoveryStatePresentation(
        "실행 중",
        "info",
        "서버 결과를 기다리는 중입니다.",
        "새 명령을 보내지 마세요.",
        False,
        False,
    ),
    DashboardRecoveryState.RETRY_WAIT: RecoveryStatePresentation(
        "재시도 대기",
        "warning",
        "표시된 안전 시각 전에는",
        "재시도할 수 없습니다.",
        False,
        False,
    ),
    DashboardRecoveryState.RECONCILIATION_REQUIRED: RecoveryStatePresentation(
        "재조정 필요",
        "error",
        "서버가 검증한 내구 증거 후보로",
        "확인된 발송 사실만 증명합니다.",
        False,
        True,
    ),
    DashboardRecoveryState.RECOVERED: RecoveryStatePresentation(
        "복구 완료",
        "success",
        "남은 suffix가",
        "안전하게 처리됐습니다.",
        False,
        False,
    ),
    DashboardRecoveryState.CLOSED: RecoveryStatePresentation(
        "종료",
        "neutral",
        "이 사례는 닫혀 있으며",
        "조회만 가능합니다.",
        False,
        False,
    ),
}
_PREFEATURE_READ_ONLY: Final = RecoveryStatePresentation(
    "조회 전용",
    "neutral",
    "복구 기능 적용 전이므로 상태만 확인할 수 있으며",
    "복구 호출은 차단됩니다.",
    False,
    False,
)
_UNAVAILABLE: Final = RecoveryStatePresentation(
    "무결성 확인 불가",
    "error",
    "감사 무결성을 확인할 수 없어",
    "모든 조작을 차단했습니다.",
    False,
    False,
)


def build_recovery_case_view(
    status: DashboardRecoveryStatus,
    *,
    controls_enabled: bool = True,
) -> RecoveryCaseView:
    integrity_available = status.integrity is AuditIntegrity.VERIFIED
    read_only = not controls_enabled
    if read_only:
        presentation = _PREFEATURE_READ_ONLY
        state_code = "PREFEATURE_READ_ONLY"
    elif integrity_available:
        presentation = _state_presentation(status.state)
        state_code = "UNKNOWN" if status.state is None else status.state.value
    else:
        presentation = _UNAVAILABLE
        state_code = "INTEGRITY_UNAVAILABLE"
    allows_audit_repair = (
        controls_enabled
        and not integrity_available
        and status.state is DashboardRecoveryState.ACTION_REQUIRED
    )
    return RecoveryCaseView(
        case_id=str(status.case_id),
        state_code=state_code,
        state=RecoveryStatePresentation(
            presentation.label,
            presentation.tone,
            presentation.guidance_prefix,
            presentation.guidance_group,
            presentation.allows_preview,
            presentation.allows_reconciliation,
            allows_audit_repair,
        ),
        read_only=read_only,
        integrity_label="검증됨" if integrity_available else "확인 불가",
        integrity_available=integrity_available,
        known_message_ids=tuple(int(item) for item in status.message_ids),
        retry_at=status.retry_at,
        attempt_count=status.attempt_count,
        confirmation_count=status.confirmation_count,
        unknown_count=status.unknown_count,
        reason_codes=status.reason_codes,
    )


def _state_presentation(
    state: DashboardRecoveryState | None,
) -> RecoveryStatePresentation:
    if state is None:
        return _UNAVAILABLE
    return _PRESENTATIONS[state]
