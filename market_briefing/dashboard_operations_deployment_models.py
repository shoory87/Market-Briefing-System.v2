from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DashboardOperationsScriptContext:
    project_id: str
    region: str
    repository: str
    image_name: str
    image_tag: str
    service_name: str
    runtime_service_account: str
    artifact_bucket: str

    @property
    def build_image(self) -> str:
        return (
            f"{self.region}-docker.pkg.dev/{self.project_id}/"
            f"{self.repository}/{self.image_name}:{self.image_tag}"
        )


@dataclass(frozen=True, slots=True)
class DashboardOperationsScripts:
    precheck: str
    build: str
    image_update: str
    iam_enable: str
    verify: str
    safety_restore: str
