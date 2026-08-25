from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TelegramRecoveryDeploymentContext:
    project_id: str
    region: str
    service_name: str
    runtime_service_account: str
    artifact_bucket: str
    recovery_prefix: str
    audit_prefix: str
    audit_recovery_prefix: str
    bot_token_secret: str
    chat_id_secret: str
    thread_id_secret: str | None

    @property
    def runtime_service_account_email(self) -> str:
        return (
            f"{self.runtime_service_account}@{self.project_id}.iam.gserviceaccount.com"
        )

    @property
    def secret_references(self) -> tuple[tuple[str, str], ...]:
        required = (
            ("TELEGRAM_BOT_TOKEN", self.bot_token_secret),
            ("TELEGRAM_CHAT_ID", self.chat_id_secret),
        )
        if self.thread_id_secret is None:
            return required
        return (*required, ("TELEGRAM_MESSAGE_THREAD_ID", self.thread_id_secret))


@dataclass(frozen=True, slots=True)
class TelegramRecoveryDeploymentScripts:
    inspect: str
    iam_enable: str
    secret_bindings: str
    prepare: str
    pre_enable_verify: str
    activate: str
    core_verify: str
    post_enable_verify: str
    rollback: str
