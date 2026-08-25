from __future__ import annotations

from pathlib import Path

from .config import RuntimeConfig
from .durable_output_manifest import DEFAULT_DURABLE_OUTPUT_PREFIX, output_namespace
from .durable_output_models import DurableOutputStore
from .durable_output_stores import FileOutputStore, GcsOutputStore
from .json_types import JsonObject


def resolve_store(
    *,
    runtime: RuntimeConfig,
    run_dir: Path,
    briefing_type: str,
    date_kst: str,
    store: DurableOutputStore | None,
) -> tuple[DurableOutputStore | None, JsonObject | None]:
    del run_dir
    if store is not None:
        return store, None
    name = runtime.value("DURABLE_OUTPUT_STORE", "local").strip().lower() or "local"
    if name in {"off", "none", "local"}:
        return None, None
    namespace = output_namespace(
        runtime=runtime, date_kst=date_kst, briefing_type=briefing_type
    )
    if name in {"file", "local_file"}:
        configured = runtime.value("DURABLE_OUTPUT_FILE_DIR").strip()
        root = (
            Path(configured) if configured else runtime.output_dir / "durable_outputs"
        )
        return FileOutputStore(root, namespace), None
    if name in {"gcs", "google_cloud_storage"}:
        bucket = (
            runtime.value("DURABLE_OUTPUT_GCS_BUCKET").strip()
            or runtime.value("GCS_BUCKET").strip()
        )
        if not bucket:
            return None, {
                "category": "durable_output_store_not_configured",
                "message": "durable bucket missing",
            }
        prefix = runtime.value(
            "DURABLE_OUTPUT_GCS_PREFIX", DEFAULT_DURABLE_OUTPUT_PREFIX
        ).strip()
        token = runtime.value("GOOGLE_OAUTH_ACCESS_TOKEN").strip() or None
        return GcsOutputStore(
            bucket=bucket,
            prefix=prefix or DEFAULT_DURABLE_OUTPUT_PREFIX,
            namespace=namespace,
            token=token,
            timeout_seconds=runtime.llm_timeout_seconds,
        ), None
    return None, {
        "category": "durable_output_store_not_configured",
        "message": f"unsupported store: {name}",
    }
