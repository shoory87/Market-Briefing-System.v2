from __future__ import annotations

import urllib.error
import unittest

from market_briefing.durable_idempotency import GcsIdempotencyStore


def _precondition_error() -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://storage.googleapis.com/example",
        code=412,
        msg="precondition failed",
        hdrs={},
        fp=None,
    )


class _GcsStoreProbe(GcsIdempotencyStore):
    def __init__(
        self,
        *,
        existing_status: str,
        second_upload_conflicts: bool = False,
    ) -> None:
        super().__init__(bucket="bucket", prefix="prefix", token="token")
        self.existing_status = existing_status
        self.second_upload_conflicts = second_upload_conflicts
        self.upload_queries: list[dict[str, str]] = []

    def _upload(
        self,
        object_name: str,
        record: dict[str, object],
        query: dict[str, str],
    ) -> None:
        del object_name, record
        self.upload_queries.append(query)
        if len(self.upload_queries) == 1 or self.second_upload_conflicts:
            raise _precondition_error()

    def _read_versioned(
        self,
        object_name: str,
    ) -> tuple[dict[str, object] | None, str | None]:
        del object_name
        return {"dispatch_status": self.existing_status}, "7"


class GcsIdempotencyRetryTests(unittest.TestCase):
    def test_failed_record_is_reclaimed_with_generation_precondition(self) -> None:
        store = _GcsStoreProbe(existing_status="failed")

        claim = store.claim("key", {"dispatch_status": "pending"})

        self.assertTrue(claim.claimed)
        self.assertEqual(len(store.upload_queries), 2)
        self.assertEqual(
            store.upload_queries[1]["ifGenerationMatch"],
            "7",
        )

    def test_sent_record_remains_a_duplicate(self) -> None:
        store = _GcsStoreProbe(existing_status="sent")

        claim = store.claim("key", {"dispatch_status": "pending"})

        self.assertFalse(claim.claimed)
        self.assertEqual(claim.error_category, "duplicate_send")
        self.assertEqual(len(store.upload_queries), 1)

    def test_concurrent_failed_record_reclaim_is_rejected(self) -> None:
        store = _GcsStoreProbe(
            existing_status="failed",
            second_upload_conflicts=True,
        )

        claim = store.claim("key", {"dispatch_status": "pending"})

        self.assertFalse(claim.claimed)
        self.assertEqual(claim.error_category, "duplicate_send")
        self.assertEqual(len(store.upload_queries), 2)


if __name__ == "__main__":
    unittest.main()
