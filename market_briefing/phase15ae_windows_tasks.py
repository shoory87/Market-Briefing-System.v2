from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .phase15ae_windows_task_registration import (
    render_register_script,
    render_status_script,
    render_unregister_script,
)
from .phase15ae_windows_task_rendering import (
    render_checked_wrapper,
    render_fetch_verify_restore_wrapper,
)


@dataclass(frozen=True, slots=True)
class Phase15AEWindowsTaskArtifacts:
    task_register_script: Path
    task_status_script: Path
    task_unregister_script: Path
    isolate_wrapper_script: Path
    monitoring_wrapper_script: Path
    fetch_verify_restore_wrapper_script: Path
    restore_failsafe_wrapper_script: Path

    def as_dict(self) -> dict[str, str]:
        return {
            "windows_task_register_script": str(self.task_register_script),
            "windows_task_status_script": str(self.task_status_script),
            "windows_task_unregister_script": str(self.task_unregister_script),
            "windows_task_isolate_wrapper_script": str(self.isolate_wrapper_script),
            "windows_task_monitoring_wrapper_script": str(self.monitoring_wrapper_script),
            "windows_task_fetch_verify_restore_wrapper_script": str(
                self.fetch_verify_restore_wrapper_script
            ),
            "windows_task_restore_failsafe_wrapper_script": str(
                self.restore_failsafe_wrapper_script
            ),
        }


def phase15ae_windows_task_artifacts(report_dir: Path) -> Phase15AEWindowsTaskArtifacts:
    return Phase15AEWindowsTaskArtifacts(
        task_register_script=report_dir / "gcloud_15ae_windows_task_register.operator_run.ps1",
        task_status_script=report_dir / "gcloud_15ae_windows_task_status.dry_run.ps1",
        task_unregister_script=report_dir / "gcloud_15ae_windows_task_unregister.operator_run.ps1",
        isolate_wrapper_script=report_dir / "windows_task_15ae_1030_isolate.operator_run.ps1",
        monitoring_wrapper_script=report_dir / "windows_task_15ae_1035_monitoring.dry_run.ps1",
        fetch_verify_restore_wrapper_script=(
            report_dir / "windows_task_15ae_1635_fetch_verify_restore.operator_run.ps1"
        ),
        restore_failsafe_wrapper_script=(
            report_dir / "windows_task_15ae_1705_restore_failsafe.operator_run.ps1"
        ),
    )


def write_phase15ae_windows_task_artifacts(*, report_dir: Path, date_kst: str) -> None:
    artifacts = phase15ae_windows_task_artifacts(report_dir)
    root = _workspace_root(report_dir)
    stamp = date_kst.replace("-", "")
    phase_dir_relative = _phase_dir_relative(root=root, report_dir=report_dir)

    files = {
        artifacts.task_register_script: render_register_script(
            root=root,
            phase_dir_relative=phase_dir_relative,
            date_kst=date_kst,
            stamp=stamp,
        ),
        artifacts.task_status_script: render_status_script(date_stamp=stamp),
        artifacts.task_unregister_script: render_unregister_script(date_stamp=stamp),
        artifacts.isolate_wrapper_script: render_checked_wrapper(
            root=root,
            phase_dir_relative=phase_dir_relative,
            date_kst=date_kst,
            title="10:30 isolate targets live",
            log_prefix="1030_isolate",
            child_script="gcloud_15ae_isolate_targets_live.operator_run.ps1",
            live_window=True,
        ),
        artifacts.monitoring_wrapper_script: render_checked_wrapper(
            root=root,
            phase_dir_relative=phase_dir_relative,
            date_kst=date_kst,
            title="10:35 monitoring guard",
            log_prefix="1035_monitoring",
            child_script="gcloud_15ae_monitoring.dry_run.ps1",
            live_window=False,
        ),
        artifacts.fetch_verify_restore_wrapper_script: render_fetch_verify_restore_wrapper(
            root=root,
            phase_dir_relative=phase_dir_relative,
            date_kst=date_kst,
        ),
        artifacts.restore_failsafe_wrapper_script: render_checked_wrapper(
            root=root,
            phase_dir_relative=phase_dir_relative,
            date_kst=date_kst,
            title="17:05 restore failsafe",
            log_prefix="1705_restore_failsafe",
            child_script="gcloud_15ae_restore_dry_run.operator_run.ps1",
            live_window=False,
        ),
    }
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")


def _workspace_root(report_dir: Path) -> Path:
    resolved = report_dir.resolve()
    if resolved.parent.name == "phase15ae_limited_live_rollout":
        return resolved.parents[2]
    return resolved.parents[1]


def _phase_dir_relative(*, root: Path, report_dir: Path) -> str:
    try:
        return str(report_dir.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(report_dir.resolve())
