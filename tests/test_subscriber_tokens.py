from __future__ import annotations

from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import re
import unittest

from market_briefing.subscriber_tokens import (
    issue_opaque_token,
    scrub_token_for_log,
    verify_token_secret,
)


NOW = datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc)
CURRENT_KEY_ID = "token-key-2026-08"
CURRENT_KEY = b"current-key-material-for-test-only-32"
RETIRED_KEY = b"retired-key-material-for-test-only-32"


class SubscriberTokenTests(unittest.TestCase):
    def test_issued_token_has_url_safe_256_bit_secret_and_bound_audience(self) -> None:
        issued = issue_opaque_token(
            now=NOW,
            expires_at=NOW + timedelta(minutes=15),
            purpose="initial_login",
            key_id=CURRENT_KEY_ID,
            key=CURRENT_KEY,
        )

        token_id, secret = issued.token.split(".")
        self.assertEqual(token_id, issued.token_id)
        self.assertTrue(token_id.startswith("subscriber-web-initial_login-"))
        self.assertEqual(issued.key_id, CURRENT_KEY_ID)
        self.assertRegex(secret, r"^[A-Za-z0-9_-]+$")
        self.assertGreaterEqual(len(base64.urlsafe_b64decode(secret + "=")), 32)
        self.assertRegex(issued.secret_hmac, r"^[0-9a-f]{64}$")
        self.assertTrue(
            verify_token_secret(
                presented=issued.token,
                stored_hmac=issued.secret_hmac,
                key=CURRENT_KEY,
            )
        )

    def test_issue_rejects_expired_or_unknown_purpose(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid_token_expiry"):
            issue_opaque_token(
                now=NOW,
                expires_at=NOW,
                purpose="initial_login",
                key_id=CURRENT_KEY_ID,
                key=CURRENT_KEY,
            )

        with self.assertRaisesRegex(ValueError, "invalid_token_purpose"):
            issue_opaque_token(
                now=NOW,
                expires_at=NOW + timedelta(minutes=15),
                purpose="administrator",
                key_id=CURRENT_KEY_ID,
                key=CURRENT_KEY,
            )

        with self.assertRaisesRegex(ValueError, "invalid_token_key"):
            issue_opaque_token(
                now=NOW,
                expires_at=NOW + timedelta(minutes=15),
                purpose="initial_login",
                key_id="../unsafe",
                key=b"",
            )

    def test_token_bearing_invalid_input_never_echoes_the_raw_secret(self) -> None:
        raw_secret = "raw-secret-must-not-appear"
        malformed_token = f"subscriber-web-initial_login-id.{raw_secret}"

        with self.assertRaisesRegex(ValueError, "invalid_token_key") as captured:
            issue_opaque_token(
                now=NOW,
                expires_at=NOW + timedelta(minutes=15),
                purpose="initial_login",
                key_id=malformed_token,
                key=CURRENT_KEY,
            )

        self.assertNotIn(raw_secret, str(captured.exception))

    def test_verify_token_secret_uses_keyed_hmac_and_rejects_malformed_tokens(self) -> None:
        key = b"k" * 32
        presented = "subscriber-web-initial_login-id.opaque-secret"
        stored_hmac = hmac.new(
            key,
            presented.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        self.assertTrue(
            verify_token_secret(
                presented=presented,
                stored_hmac=stored_hmac,
                key=key,
            )
        )
        self.assertFalse(
            verify_token_secret(
                presented=presented + "x",
                stored_hmac=stored_hmac,
                key=key,
            )
        )
        self.assertFalse(
            verify_token_secret(
                presented="too.many.delimiters",
                stored_hmac=stored_hmac,
                key=key,
            )
        )

    def test_key_rotation_keeps_retired_key_verifiable_by_its_recorded_key_id(self) -> None:
        old_issued = issue_opaque_token(
            now=NOW,
            expires_at=NOW + timedelta(minutes=15),
            purpose="initial_login",
            key_id="token-key-2026-07",
            key=RETIRED_KEY,
        )
        current_issued = issue_opaque_token(
            now=NOW,
            expires_at=NOW + timedelta(minutes=15),
            purpose="initial_login",
            key_id=CURRENT_KEY_ID,
            key=CURRENT_KEY,
        )

        self.assertTrue(
            verify_token_secret(
                presented=old_issued.token,
                stored_hmac=old_issued.secret_hmac,
                key=RETIRED_KEY,
            )
        )
        self.assertFalse(
            verify_token_secret(
                presented=old_issued.token,
                stored_hmac=old_issued.secret_hmac,
                key=CURRENT_KEY,
            )
        )
        self.assertTrue(
            verify_token_secret(
                presented=current_issued.token,
                stored_hmac=current_issued.secret_hmac,
                key=CURRENT_KEY,
            )
        )
    def test_scrubbing_and_representation_never_expose_the_raw_secret(self) -> None:
        issued = issue_opaque_token(
            now=NOW,
            expires_at=NOW + timedelta(minutes=15),
            purpose="re_login",
            key_id=CURRENT_KEY_ID,
            key=CURRENT_KEY,
        )

        self.assertEqual(
            scrub_token_for_log(issued.token),
            f"{issued.token_id}.[REDACTED]",
        )
        self.assertNotIn(issued.token, repr(issued))
        self.assertNotIn(issued.token.split(".")[1], repr(issued))
        self.assertEqual(scrub_token_for_log("not-a-token"), "[REDACTED]")


if __name__ == "__main__":
    unittest.main()
