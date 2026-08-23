"""Typed local rate-limit contract for Subscriber Web and Core."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import math
from threading import RLock
from typing import Literal, Protocol


RateLimitName = Literal[
    "public", "invite_exchange", "protected_html", "search", "pdf"
]


@dataclass(frozen=True, slots=True)
class RateLimitRule:
    name: RateLimitName
    max_requests: int
    window_seconds: int

    def __post_init__(self) -> None:
        if self.name not in {
            "public", "invite_exchange", "protected_html", "search", "pdf"
        } or not 1 <= self.max_requests <= 10_000 or not 1 <= self.window_seconds <= 86_400:
            raise ValueError("invalid_rate_limit_rule")


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after: int = 0

    def __post_init__(self) -> None:
        if (self.allowed and self.retry_after != 0) or (
            not self.allowed and not 1 <= self.retry_after <= 86_400
        ):
            raise ValueError("invalid_rate_limit_decision")


class SubscriberRateLimiter(Protocol):
    def check(
        self, *, rule: RateLimitRule, subject_key: str, now: datetime
    ) -> RateLimitDecision: ...


APPROVED_RATE_LIMITS: dict[RateLimitName, RateLimitRule] = {
    "public": RateLimitRule("public", 120, 60),
    "invite_exchange": RateLimitRule("invite_exchange", 10, 600),
    "protected_html": RateLimitRule("protected_html", 120, 600),
    "search": RateLimitRule("search", 30, 60),
    "pdf": RateLimitRule("pdf", 10, 3_600),
}


class InMemorySubscriberRateLimiter:
    """Thread-safe local adapter; distributed/cloud enforcement is a later gate."""

    def __init__(self) -> None:
        self._events: dict[tuple[str, str], list[datetime]] = {}
        self._lock = RLock()

    def check(
        self, *, rule: RateLimitRule, subject_key: str, now: datetime
    ) -> RateLimitDecision:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("rate_limit_time_timezone_required")
        if not isinstance(subject_key, str) or not 1 <= len(subject_key) <= 1_024:
            raise ValueError("invalid_rate_limit_subject")
        digest = hashlib.sha256(
            f"{rule.name}:".encode("ascii") + subject_key.encode("utf-8")
        ).hexdigest()
        key = (rule.name, digest)
        with self._lock:
            cutoff = now.timestamp() - rule.window_seconds
            events = [event for event in self._events.get(key, ()) if event.timestamp() > cutoff]
            if len(events) >= rule.max_requests:
                retry_after = max(
                    1,
                    min(
                        rule.window_seconds,
                        math.ceil(events[0].timestamp() + rule.window_seconds - now.timestamp()),
                    ),
                )
                self._events[key] = events
                return RateLimitDecision(allowed=False, retry_after=retry_after)
            events.append(now)
            self._events[key] = events
            return RateLimitDecision(allowed=True)
