import hashlib
import mimetypes
import urllib.parse
import urllib.request
from pathlib import Path

from .durable_output_models import (
    DurableOutputError,
    ObjectWriteReceipt,
    StoredObjectEvidence,
    UploadResult,
)
from .gcp_metadata import metadata_access_token
from .http_urlopen import open_http_response


class FileOutputStore:
    store_name: str = "file"

    def __init__(self, root: Path, namespace: str) -> None:
        self.root: Path = root
        self.namespace: str = sanitize_namespace(namespace)

    def upload_file(self, *, source: Path, relative_path: str) -> UploadResult:
        payload = source.read_bytes()
        target = self.root / self.namespace / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = target.write_bytes(payload)
        observed = target.stat()
        receipt = ObjectWriteReceipt(
            relative_path=relative_path,
            object_name=target.as_posix(),
            generation=f"file-{observed.st_mtime_ns}-{observed.st_size}",
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
        )
        return UploadResult(
            relative_path=relative_path,
            destination_uri=str(target),
            size_bytes=len(payload),
            status="uploaded",
            object_name=receipt.object_name,
            generation=receipt.generation,
            byte_sha256=receipt.byte_sha256,
            receipt=receipt,
        )

    def read_object_evidence(self, relative_path: str) -> StoredObjectEvidence:
        target = self.root / self.namespace / relative_path
        payload = target.read_bytes()
        observed = target.stat()
        return StoredObjectEvidence(
            relative_path=relative_path,
            object_name=target.as_posix(),
            generation=f"file-{observed.st_mtime_ns}-{observed.st_size}",
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
        )


class GcsOutputStore:
    store_name: str = "gcs"

    def __init__(
        self,
        *,
        bucket: str,
        prefix: str,
        namespace: str,
        token: str | None = None,
        timeout_seconds: int = 20,
    ) -> None:
        self.bucket: str = bucket
        self.prefix: str = prefix.strip("/")
        self.namespace: str = sanitize_namespace(namespace)
        self.token: str | None = token
        self.timeout_seconds: int = timeout_seconds

    def upload_file(self, *, source: Path, relative_path: str) -> UploadResult:
        payload = source.read_bytes()
        object_name = self._object_name(relative_path)
        url = (
            "https://storage.googleapis.com/upload/storage/v1/b/"
            f"{urllib.parse.quote(self.bucket, safe='')}/o?"
            f"{urllib.parse.urlencode({'uploadType': 'media', 'name': object_name})}"
        )
        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": self._authorization_header(),
                "Content-Type": content_type(source),
            },
            method="POST",
        )
        with open_http_response(request, timeout=self.timeout_seconds) as response:
            generation = response.headers.get("x-goog-generation")
        if not generation:
            raise DurableOutputError("durable_output_generation_missing")
        receipt = ObjectWriteReceipt(
            relative_path=relative_path,
            object_name=object_name,
            generation=generation,
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
        )
        return UploadResult(
            relative_path=relative_path,
            destination_uri=f"gs://{self.bucket}/{object_name}",
            size_bytes=len(payload),
            status="uploaded",
            object_name=object_name,
            generation=generation,
            byte_sha256=receipt.byte_sha256,
            receipt=receipt,
        )

    def read_object_evidence(self, relative_path: str) -> StoredObjectEvidence:
        object_name = self._object_name(relative_path)
        encoded = urllib.parse.quote(object_name, safe="")
        url = (
            "https://storage.googleapis.com/download/storage/v1/b/"
            f"{urllib.parse.quote(self.bucket, safe='')}/o/{encoded}?alt=media"
        )
        request = urllib.request.Request(
            url,
            headers={"Authorization": self._authorization_header()},
            method="GET",
        )
        with open_http_response(request, timeout=self.timeout_seconds) as response:
            payload = response.read()
            generation = response.headers.get("x-goog-generation")
        if not generation:
            raise DurableOutputError("durable_output_generation_missing")
        return StoredObjectEvidence(
            relative_path=relative_path,
            object_name=object_name,
            generation=generation,
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
        )

    def _object_name(self, relative_path: str) -> str:
        return "/".join(
            piece.strip("/")
            for piece in (self.prefix, self.namespace, relative_path)
            if piece.strip("/")
        )

    def _authorization_header(self) -> str:
        if not self.token:
            self.token = metadata_access_token(self.timeout_seconds)
        return f"Bearer {self.token}"


def sanitize_namespace(value: str) -> str:
    pieces: list[str] = []
    for raw in value.strip().replace("\\", "/").split("/"):
        part = raw.strip()
        if not part or part in {".", ".."}:
            continue
        pieces.append(
            "".join(
                character
                if character.isalnum() or character in {"-", "_", ".", ":", " "}
                else "-"
                for character in part
            )
        )
    return "/".join(pieces)


def content_type(path: Path) -> str:
    if path.suffix.lower() == ".json":
        return "application/json; charset=utf-8"
    if path.suffix.lower() in {".txt", ".md", ".log", ".csv"}:
        return "text/plain; charset=utf-8"
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"
