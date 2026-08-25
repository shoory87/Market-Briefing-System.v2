from __future__ import annotations

import hashlib
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from market_briefing.config import RuntimeConfig
from market_briefing.durable_output_models import (
    ObjectWriteReceipt,
    StoredObjectEvidence,
    UploadResult,
)
from market_briefing.durable_outputs import persist_run_outputs


class EvidenceStore:
    store_name: str = "evidence"
    namespace: str = "2026-08-23/closing_briefing/execution-1"

    def __init__(self, mismatch: str | None = None) -> None:
        self._mismatch: str | None = mismatch
        self._generation: int = 0
        self._receipts: dict[str, ObjectWriteReceipt] = {}
        self.reads: list[str] = []

    def upload_file(self, *, source: Path, relative_path: str) -> UploadResult:
        payload = source.read_bytes()
        self._generation += 1
        object_name = f"scheduled_outputs/{self.namespace}/{relative_path}"
        receipt = ObjectWriteReceipt(
            relative_path=relative_path,
            object_name=object_name,
            generation=f"opaque-{self._generation}",
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
        )
        self._receipts[relative_path] = receipt
        return UploadResult(
            relative_path=relative_path,
            destination_uri=f"memory://{object_name}",
            size_bytes=len(payload),
            status="uploaded",
            object_name=receipt.object_name,
            generation=receipt.generation,
            byte_sha256=receipt.byte_sha256,
            receipt=receipt,
        )

    def read_object_evidence(self, relative_path: str) -> StoredObjectEvidence:
        self.reads.append(relative_path)
        receipt = self._receipts[relative_path]
        evidence = StoredObjectEvidence(
            relative_path=receipt.relative_path,
            object_name=receipt.object_name,
            generation=receipt.generation,
            payload=receipt.payload,
            byte_sha256=receipt.byte_sha256,
        )
        mismatch = self._mismatch
        if mismatch == "object_name":
            return replace(evidence, object_name=f"{evidence.object_name}.wrong")
        if mismatch == "generation":
            return replace(evidence, generation="rewritten-generation")
        if mismatch == "hash":
            return replace(evidence, byte_sha256="f" * 64)
        if mismatch == "bytes":
            return replace(evidence, payload=evidence.payload + b"x")
        if mismatch is not None:
            raise AssertionError(f"unexpected mismatch: {mismatch}")
        return evidence


ReadFailure = Literal["outage", "missing", "extra"]


class MutableEvidenceReader:
    """Mutable point-reader used to expose consistency-pass ordering."""

    def __init__(
        self,
        values: tuple[StoredObjectEvidence, ...],
        events: list[str],
    ) -> None:
        self._initial: dict[str, StoredObjectEvidence] = {
            value.relative_path: value for value in values
        }
        self._current: dict[str, StoredObjectEvidence] = dict(self._initial)
        self._events: list[str] = events
        self._read_counts: dict[str, int] = {name: 0 for name in self._initial}
        self.mutate_after_first: set[str] = set()
        self.mutate_during_second: tuple[int, str] | None = None
        self.failure_during_second: tuple[int, ReadFailure] | None = None
        self.first_read_count: int = 0
        self.second_read_count: int = 0

    def collect_first_reads(self) -> tuple[StoredObjectEvidence, ...]:
        return tuple(self.read_object_evidence(name) for name in self._initial)

    def read_object_evidence(self, relative_path: str) -> StoredObjectEvidence:
        count = self._read_counts[relative_path] + 1
        self._read_counts[relative_path] = count
        self._events.append(f"durable:{count}:{relative_path}")
        if count == 1:
            self.first_read_count += 1
            observed = self._current[relative_path]
            if relative_path in self.mutate_after_first:
                self._mutate(relative_path)
            return observed
        self.second_read_count += 1
        mutation = self.mutate_during_second
        if mutation is not None and mutation[0] == self.second_read_count:
            self._mutate(mutation[1])
        failure = self.failure_during_second
        if failure is not None and failure[0] == self.second_read_count:
            failure_kind = failure[1]
            if failure_kind == "outage":
                raise OSError("second_pass_outage")
            if failure_kind == "missing":
                raise FileNotFoundError(relative_path)
            observed = self._current[relative_path]
            return replace(observed, relative_path=f"{relative_path}.extra")
        return self._current[relative_path]

    def current_mismatches(self) -> int:
        return sum(
            self._current[name] != initial for name, initial in self._initial.items()
        )

    def _mutate(self, relative_path: str) -> None:
        current = self._current[relative_path]
        payload = current.payload + b"x"
        self._current[relative_path] = replace(
            current,
            generation=f"{current.generation}-mutated",
            payload=payload,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
        )


class DurableOutputEvidenceTests(unittest.TestCase):
    def test_final_upload_receipts_are_preserved_before_exact_point_reads(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir)
            _ = (run_dir / "final_briefing.json").write_bytes(b'{"final":true}\n')
            runtime = _runtime(run_dir)
            store = EvidenceStore()

            # When
            result = persist_run_outputs(
                run_dir=run_dir,
                runtime=runtime,
                briefing_type="closing_briefing",
                date_kst="2026-08-23",
                as_of_kst="2026-08-23 16:10",
                store=store,
            )

        # Then
        if result is None:
            self.fail("configured store returned no result")
        self.assertTrue(result.evidence_verified)
        self.assertEqual(len(result.uploaded_objects), len(result.pinned_objects))
        self.assertEqual(
            tuple(receipt.relative_path for receipt in result.uploaded_objects),
            tuple(store.reads),
        )
        for receipt, observed in zip(
            result.uploaded_objects, result.pinned_objects, strict=True
        ):
            self.assertEqual(observed.object_name, receipt.object_name)
            self.assertEqual(observed.generation, receipt.generation)
            self.assertEqual(observed.payload, receipt.payload)
            self.assertEqual(
                observed.byte_sha256, hashlib.sha256(observed.payload).hexdigest()
            )

    def test_post_upload_point_read_mismatch_produces_no_pins(self) -> None:
        for mismatch in ("object_name", "generation", "hash", "bytes"):
            with self.subTest(mismatch=mismatch):
                # Given
                with TemporaryDirectory() as temp_dir:
                    run_dir = Path(temp_dir)
                    _ = (run_dir / "final_briefing.json").write_bytes(
                        b'{"final":true}\n'
                    )
                    store = EvidenceStore(mismatch)

                    # When
                    result = persist_run_outputs(
                        run_dir=run_dir,
                        runtime=_runtime(run_dir),
                        briefing_type="closing_briefing",
                        date_kst="2026-08-23",
                        as_of_kst="2026-08-23 16:10",
                        store=store,
                    )

                # Then
                if result is None:
                    self.fail("configured store returned no result")
                self.assertFalse(result.evidence_verified)
                self.assertEqual(result.pinned_objects, ())


def _runtime(output_dir: Path) -> RuntimeConfig:
    return RuntimeConfig(
        app_env="test",
        timezone="Asia/Seoul",
        output_dir=output_dir,
        log_level="INFO",
        llm_max_retries=0,
        llm_timeout_seconds=10,
        llm_daily_budget_limit=0,
        env={},
    )


if __name__ == "__main__":
    _ = unittest.main()
