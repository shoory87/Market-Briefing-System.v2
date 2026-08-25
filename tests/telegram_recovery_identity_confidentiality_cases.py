from __future__ import annotations

from dataclasses import asdict, is_dataclass
import pickle
import traceback
import unittest

from pydantic import ValidationError

from market_briefing.telegram_recovery_identities import RecoveryContractError
from market_briefing.telegram_recovery_identity import canonical_origin
from tests.telegram_recovery_identity_test_support import (
    OriginFixtureChanges,
    PayloadCollectionFixture,
    origin_input,
)


class TelegramRecoveryIdentityConfidentialityTests(unittest.TestCase):
    def test_prior_structured_validation_surfaces_never_retain_payload(self) -> None:
        # Given
        marker = "STRUCTURED_RAW_PAYLOAD_MARKER"

        # When
        try:
            _ = origin_input(OriginFixtureChanges(payloads=((marker,),)))
        except ValidationError as error:
            rendered = (
                f"{error!s}{error!r}{error.errors()}{error.json(include_input=True)}"
            )
        except RecoveryContractError as error:
            rendered = (
                f"{error!s}{error!r}{error.args}{traceback.format_exception(error)}"
            )
        else:
            self.fail("malformed_payload_accepted")

        # Then
        self.assertNotIn(marker, rendered)

    def test_valid_payload_is_hidden_from_repr_asdict_and_pickle_surfaces(self) -> None:
        # Given
        marker = "VALID_RAW_PAYLOAD_MARKER"
        value = origin_input(OriginFixtureChanges(payloads=(marker.encode("utf-8"),)))

        # When
        rendered = f"{value!s}{value!r}"
        if is_dataclass(value):
            rendered += repr(asdict(value))
        try:
            rendered += pickle.dumps(value).decode("latin-1")
        except RecoveryContractError as error:
            rendered += f"{error!s}{error!r}{error.args}"

        # Then
        self.assertNotIn(marker, rendered)

    def test_non_utf8_payload_hashes_without_disclosure(self) -> None:
        # Given
        payload = b"\xff\xfe\x80NON_UTF8_RAW_MARKER"
        value = origin_input(OriginFixtureChanges(payloads=(payload,)))

        # When
        origin = canonical_origin(value)

        # Then
        self.assertNotIn("NON_UTF8_RAW_MARKER", f"{value!r}{origin.model_dump_json()}")

    def test_large_payload_hashes_without_disclosure(self) -> None:
        # Given
        marker = b"LARGE_RAW_PAYLOAD_MARKER"
        value = origin_input(
            OriginFixtureChanges(payloads=(marker + b"x" * 1_048_576,))
        )

        # When
        origin = canonical_origin(value)

        # Then
        self.assertNotIn(marker.decode("ascii"), f"{value!r}{origin.model_dump_json()}")

    def test_malformed_payload_values_raise_only_redacted_domain_errors(self) -> None:
        # Given
        marker = "MALFORMED_RAW_PAYLOAD_MARKER"
        malformed: tuple[PayloadCollectionFixture, ...] = (
            (bytearray(marker.encode("utf-8")),),
            (memoryview(marker.encode("utf-8")),),
            (marker,),
            (7,),
            (None,),
            ((marker,),),
            (b"",),
            (b"1", b"2", b"3", b"4", b"5"),
            [],
        )

        # When / Then
        for payloads in malformed:
            with self.subTest(payloads_type=type(payloads).__name__):
                try:
                    _ = origin_input(OriginFixtureChanges(payloads=payloads))
                except RecoveryContractError as error:
                    rendered = f"{error!s}{error!r}{error.args}{traceback.format_exception(error)}"
                    self.assertNotIn(marker, rendered)
                except ValidationError as error:
                    self.fail(
                        f"payload_reached_pydantic_validation:{error.error_count()}"
                    )
                else:
                    self.fail("malformed_payload_accepted")
