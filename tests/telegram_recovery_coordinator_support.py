from __future__ import annotations

from collections import deque
from datetime import datetime
from threading import Barrier, Event, Lock
from typing import TypeAlias, final

from pydantic import SecretStr
from typing_extensions import override

from market_briefing.telegram_recovery_confirmation import (
    RecoveryConfirmationError,
    RecoveryConfirmationIntent,
    RecoveryConfirmationStore,
    RecoveryConfirmationToken,
)
from market_briefing.telegram_recovery_coordinator import (
    RecoveryConfirmRequest,
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorControls,
    RecoveryCoordinatorExecution,
    RecoveryCoordinatorPersistence,
    TelegramRecoveryCoordinator,
)
from market_briefing.telegram_recovery_identity_inputs import RequestOption
from market_briefing.telegram_recovery_preview import (
    RecoveryPreviewRequest,
    TelegramRecoveryPreviewService,
)
from market_briefing.telegram_recovery_reducer import replay_recovery
from market_briefing.telegram_recovery_response_evidence_memory import (
    MemoryTransportResponseEvidenceStore,
)
from market_briefing.telegram_recovery_target_capture import RecoveryTargetCapture
from market_briefing.telegram_recovery_transport import (
    OneShotTelegramRecoveryTransport,
    RecoveryHttpFailure,
    Seconds,
    TelegramHttpRequest,
    TelegramHttpResponse,
)
from tests.telegram_recovery_coordinator_audit_support import (
    MemoryPreCallAuditStore,
)
from tests.telegram_recovery_coordinator_store_support import (
    AtomicMemoryCoordinatorStore,
)
from tests.telegram_recovery_origin_support import origin_input
from tests.telegram_recovery_preview_support import (
    NOW,
    ExactArtifactReader,
    MemoryIntentRepository,
    preview_fixture,
)

TransportAction: TypeAlias = TelegramHttpResponse | RecoveryHttpFailure | TimeoutError


class InjectedCoordinatorCrash(BaseException):
    """Test-only process crash signal that production boundaries do not catch."""


@final
class MutableUtcClock:
    """Mutable injected clock controlled only by deterministic test events."""

    def __init__(self, value: datetime = NOW) -> None:
        self._value = value
        self._lock = Lock()

    def __call__(self) -> datetime:
        with self._lock:
            return self._value

    def set(self, value: datetime) -> None:
        with self._lock:
            self._value = value


@final
class MutableTargetResolver:
    """Mutable resolver that records exact request-time capture count."""

    def __init__(self, target: RecoveryTargetCapture) -> None:
        self.target = target
        self.calls = 0

    def resolve(self) -> RecoveryTargetCapture:
        self.calls += 1
        return self.target


@final
class ScriptedTransportFactory:
    """Create Task 5 one-shot transports over a deterministic HTTP script."""

    def __init__(self, clock: MutableUtcClock) -> None:
        self.clock = clock
        self.actions: deque[TransportAction] = deque()
        self.requests: list[TelegramHttpRequest] = []
        self.entered: Event | None = None
        self.release: Event | None = None
        self.create_calls = 0
        self._lock = Lock()

    def create(self) -> OneShotTelegramRecoveryTransport:
        self.create_calls += 1
        return OneShotTelegramRecoveryTransport(self._send, self.clock)

    def _send(self, request: TelegramHttpRequest) -> TelegramHttpResponse:
        with self._lock:
            self.requests.append(request)
            action = self.actions.popleft()
        if self.entered is not None:
            self.entered.set()
        if self.release is not None and not self.release.wait(timeout=2):
            raise AssertionError("transport release signal not received")
        if isinstance(action, TelegramHttpResponse):
            return action
        raise action


@final
class CheckpointController:
    """Crash, synchronize, or advance time at an exact coordinator stage."""

    def __init__(self, clock: MutableUtcClock) -> None:
        self.clock = clock
        self.crash_at: RecoveryCoordinatorCheckpoint | None = None
        self.barrier_at: RecoveryCoordinatorCheckpoint | None = None
        self.barrier: Barrier | None = None
        self.advance_at: tuple[RecoveryCoordinatorCheckpoint, datetime] | None = None

    def __call__(self, checkpoint: RecoveryCoordinatorCheckpoint) -> None:
        if self.advance_at is not None and self.advance_at[0] is checkpoint:
            self.clock.set(self.advance_at[1])
        if self.barrier_at is checkpoint and self.barrier is not None:
            _ = self.barrier.wait(timeout=2)
        if self.crash_at is checkpoint:
            raise InjectedCoordinatorCrash


@final
class FaultingIntentRepository(MemoryIntentRepository):
    def __init__(self) -> None:
        super().__init__()
        self.read_outages = 0

    @override
    def create(self, intent: RecoveryConfirmationIntent) -> None:
        if intent.token_digest in self.values:
            raise RecoveryConfirmationError("confirmation_token_collision")
        super().create(intent)

    @override
    def read(self, token_digest: str):
        if self.read_outages > 0:
            self.read_outages -= 1
            raise RecoveryConfirmationError("confirmation_store_unavailable")
        return super().read(token_digest)


@final
class CoordinatorRig:
    """Compose verified Tasks 1-8 with Task 9 deterministic boundaries."""

    def __init__(self) -> None:
        delegate, artifacts, case_id, target_fingerprint = preview_fixture()
        self.store = AtomicMemoryCoordinatorStore(delegate, case_id)
        self.artifacts: ExactArtifactReader = artifacts
        self.case_id = case_id
        self.target_fingerprint = target_fingerprint
        self.clock = MutableUtcClock()
        self.intents = FaultingIntentRepository()
        self._token_index = 0
        self.confirmations = RecoveryConfirmationStore(
            self.intents,
            token_factory=self._next_token,
        )
        self.audit = MemoryPreCallAuditStore()
        self.resolver = MutableTargetResolver(matching_target())
        self.transports = ScriptedTransportFactory(self.clock)
        self.response_evidence = MemoryTransportResponseEvidenceStore()
        self.checkpoints = CheckpointController(self.clock)

    def issue(self, actor: str = "actor-1") -> RecoveryConfirmationToken:
        service = TelegramRecoveryPreviewService(
            self.store,
            self.artifacts,
            self.confirmations,
        )
        preview = service.preview(
            RecoveryPreviewRequest(
                self.case_id,
                actor,
                self.target_fingerprint,
                self.clock(),
            )
        )
        if preview is None:
            raise AssertionError("fixture must issue recovery preview")
        return preview.token

    def coordinator(self) -> TelegramRecoveryCoordinator:
        return TelegramRecoveryCoordinator(
            RecoveryCoordinatorPersistence(
                self.store,
                self.artifacts,
                self.confirmations,
            ),
            RecoveryCoordinatorExecution(
                self.resolver,
                self.audit,
                self.transports,
                self.response_evidence,
            ),
            RecoveryCoordinatorControls(self.clock, self.checkpoints),
        )

    def request(
        self,
        token: RecoveryConfirmationToken,
        actor: str = "actor-1",
    ) -> RecoveryConfirmRequest:
        return RecoveryConfirmRequest(self.case_id, actor, token)

    def view(self):
        return replay_recovery(self.store.read_case(self.case_id).envelope)

    def queue_response(self, message_id: int) -> None:
        self.transports.actions.append(
            TelegramHttpResponse(
                200,
                f'{{"ok":true,"result":{{"message_id":{message_id}}}}}'.encode(),
            )
        )

    def _next_token(self) -> str:
        self._token_index += 1
        return f"task9-token-{self._token_index}"


def matching_target() -> RecoveryTargetCapture:
    original = origin_input().original
    return RecoveryTargetCapture(
        bot_token=original.bot_token,
        chat_id=original.chat_id,
        message_thread_id=original.message_thread_id,
        request_method="POST",
        request_options=(RequestOption(name="disable_web_page_preview", value=True),),
        timeout=Seconds(7),
    )


def changed_target(field: str) -> RecoveryTargetCapture:
    target = matching_target()
    if field == "bot_token":
        return target.model_copy(update={"bot_token": SecretStr("rotated-token")})
    if field == "chat_id":
        return target.model_copy(update={"chat_id": SecretStr("rotated-chat")})
    if field == "thread":
        return target.model_copy(update={"message_thread_id": SecretStr("99")})
    if field == "options":
        return target.model_copy(
            update={
                "request_options": (
                    RequestOption(name="disable_web_page_preview", value=False),
                )
            }
        )
    raise AssertionError(f"unsupported target fixture field: {field}")
