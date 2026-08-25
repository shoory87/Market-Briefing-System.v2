import hashlib
from typing_extensions import override
import urllib.error
import urllib.parse
import urllib.request

from .durable_idempotency_models import (
    BLOCKING_IDEMPOTENCY_STATUSES,
    DurableIdempotencyError,
    DurableIdempotencyStore,
    IdempotencyClaim,
    VersionedIdempotencyRecord,
    parse_record,
    record_digest,
    serialize_record,
)
from .durable_idempotency_receipt import IdempotencyWriteReceipt
from .gcp_metadata import MetadataTokenError, metadata_access_token
from .http_urlopen import open_http_response
from .json_types import JsonObject


class GcsIdempotencyStore(DurableIdempotencyStore):
    store_name: str = "gcs"

    def __init__(
        self,
        *,
        bucket: str,
        prefix: str,
        token: str | None = None,
        timeout_seconds: int = 10,
    ) -> None:
        self.bucket: str = bucket
        self.prefix: str = prefix.strip("/")
        self.token: str | None = token
        self.timeout_seconds: int = timeout_seconds

    @override
    def claim(self, key: str, record: JsonObject) -> IdempotencyClaim:
        object_name = self._object_name(key)
        try:
            _ = self._upload(
                object_name,
                record,
                {"uploadType": "media", "name": object_name, "ifGenerationMatch": "0"},
            )
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            if code in {409, 412}:
                return self._claim_existing(object_name=object_name, record=record)
            return _claim_error(f"GCS claim failed with HTTP {code}.")
        except (OSError, DurableIdempotencyError, MetadataTokenError) as exc:
            return _claim_error(str(exc))
        return IdempotencyClaim(claimed=True)

    def _claim_existing(
        self, *, object_name: str, record: JsonObject
    ) -> IdempotencyClaim:
        try:
            existing, generation = self._read_versioned(object_name)
        except (OSError, DurableIdempotencyError) as exc:
            return _claim_error(str(exc))
        if (
            existing
            and existing.get("dispatch_status") in BLOCKING_IDEMPOTENCY_STATUSES
        ):
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category="duplicate_send",
                error_message="GCS idempotency object already has a blocking record.",
            )
        if not generation:
            return _claim_error("GCS generation metadata was unavailable.", existing)
        try:
            _ = self._upload(
                object_name,
                record,
                {
                    "uploadType": "media",
                    "name": object_name,
                    "ifGenerationMatch": generation,
                },
            )
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            category = (
                "duplicate_send" if code in {409, 412} else "idempotency_store_error"
            )
            return IdempotencyClaim(
                False, existing, category, "GCS retry claim was rejected."
            )
        except (OSError, DurableIdempotencyError, MetadataTokenError) as exc:
            return _claim_error(str(exc), existing)
        return IdempotencyClaim(claimed=True)

    @override
    def update(self, key: str, record: JsonObject) -> IdempotencyWriteReceipt:
        object_name = self._object_name(key)
        payload = serialize_record(record)
        generation = self._upload_payload(
            object_name,
            payload,
            {"uploadType": "media", "name": object_name},
        )
        if not generation:
            raise DurableIdempotencyError("idempotency_write_generation_missing")
        return IdempotencyWriteReceipt(
            object_name=object_name,
            generation=generation,
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
            record_digest=record_digest(record),
            record=parse_record(payload),
        )

    @override
    def read_versioned(self, key: str) -> VersionedIdempotencyRecord:
        object_name = self._object_name(key)
        record, generation, payload = self._read_versioned_bytes(object_name)
        if record is None or not generation:
            raise DurableIdempotencyError("idempotency_record_unavailable")
        return VersionedIdempotencyRecord(
            object_name=object_name,
            generation=generation,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
            record_digest=record_digest(record),
            record=record,
            payload=payload,
        )

    def _object_name(self, key: str) -> str:
        name = f"{hashlib.sha256(key.encode()).hexdigest()}.json"
        return f"{self.prefix}/{name}" if self.prefix else name

    def _read(self, object_name: str) -> JsonObject | None:
        record, _ = self._read_versioned(object_name)
        return record

    def _read_versioned(self, object_name: str) -> tuple[JsonObject | None, str | None]:
        record, generation, _ = self._read_versioned_bytes(object_name)
        return record, generation

    def _read_versioned_bytes(
        self,
        object_name: str,
    ) -> tuple[JsonObject | None, str | None, bytes]:
        encoded = urllib.parse.quote(object_name, safe="")
        url = (
            "https://storage.googleapis.com/download/storage/v1/b/"
            f"{urllib.parse.quote(self.bucket, safe='')}/o/{encoded}?alt=media"
        )
        request = urllib.request.Request(url, headers=self._headers(), method="GET")
        try:
            with open_http_response(request, timeout=self.timeout_seconds) as response:
                payload = response.read()
                generation = response.headers.get("x-goog-generation")
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            if code == 404:
                return None, None, b""
            raise
        return parse_record(payload), generation, payload

    def _upload(
        self,
        object_name: str,
        record: JsonObject,
        query: dict[str, str],
    ) -> str | None:
        return self._upload_payload(object_name, serialize_record(record), query)

    def _upload_payload(
        self,
        object_name: str,
        payload: bytes,
        query: dict[str, str],
    ) -> str | None:
        del object_name
        url = (
            "https://storage.googleapis.com/upload/storage/v1/b/"
            f"{urllib.parse.quote(self.bucket, safe='')}/o?{urllib.parse.urlencode(query)}"
        )
        request = urllib.request.Request(
            url,
            data=payload,
            headers={**self._headers(), "Content-Type": "application/json"},
            method="POST",
        )
        with open_http_response(request, timeout=self.timeout_seconds) as response:
            return response.headers.get("x-goog-generation")

    def _headers(self) -> dict[str, str]:
        token = self.token or metadata_access_token(self.timeout_seconds)
        return {"Authorization": f"Bearer {token}"}


def _claim_error(message: str, existing: JsonObject | None = None) -> IdempotencyClaim:
    return IdempotencyClaim(False, existing, "idempotency_store_error", message)
