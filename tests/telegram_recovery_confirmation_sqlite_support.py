from __future__ import annotations

from contextlib import closing
import hmac
from pathlib import Path
import sqlite3

from pydantic import ValidationError

from market_briefing.telegram_recovery_confirmation import (
    RecoveryConfirmationError,
    RecoveryConfirmationIntent,
)
from tests.sqlite_text_rows import fetch_text_row


def read_raw_confirmation_row(database_path: Path) -> tuple[str, ...] | None:
    with closing(sqlite3.connect(database_path)) as connection:
        return fetch_text_row(
            connection.execute("SELECT token_digest, payload FROM confirmation_intents")
        )


class LocalSqliteRecoveryConfirmationIntentRepository:
    """Process-local deterministic test adapter; never production durability."""

    def __init__(self, database_path: Path) -> None:
        self._database_path: Path = database_path
        database_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with closing(sqlite3.connect(database_path)) as connection, connection:
                _ = connection.execute(
                    "".join(
                        (
                            "CREATE TABLE IF NOT EXISTS confirmation_intents (",
                            "token_digest TEXT PRIMARY KEY, payload TEXT NOT NULL)",
                        )
                    )
                )
        except sqlite3.Error as exc:
            raise RecoveryConfirmationError("confirmation_store_unavailable") from exc

    def create(self, intent: RecoveryConfirmationIntent) -> None:
        try:
            with (
                closing(sqlite3.connect(self._database_path)) as connection,
                connection,
            ):
                _ = connection.execute(
                    "INSERT INTO confirmation_intents(token_digest, payload) VALUES (?, ?)",
                    (intent.token_digest, intent.model_dump_json()),
                )
        except sqlite3.IntegrityError as exc:
            raise RecoveryConfirmationError("confirmation_token_collision") from exc
        except sqlite3.Error as exc:
            raise RecoveryConfirmationError("confirmation_store_unavailable") from exc

    def read(self, token_digest: str) -> RecoveryConfirmationIntent | None:
        try:
            with closing(sqlite3.connect(self._database_path)) as connection:
                row = fetch_text_row(
                    connection.execute(
                        "SELECT payload FROM confirmation_intents WHERE token_digest = ?",
                        (token_digest,),
                    )
                )
        except sqlite3.Error as exc:
            raise RecoveryConfirmationError("confirmation_store_unavailable") from exc
        if row is None or len(row) != 1:
            return None
        try:
            intent = RecoveryConfirmationIntent.model_validate_json(row[0])
        except ValidationError as exc:
            raise RecoveryConfirmationError("confirmation_store_corrupt") from exc
        if not hmac.compare_digest(token_digest, intent.token_digest):
            raise RecoveryConfirmationError("confirmation_store_corrupt")
        return intent
