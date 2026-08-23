"""Value-free, review-only deployment contract for Subscriber Web/Core."""
from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, field_validator, model_validator


_CONFIG = ConfigDict(extra="forbid", frozen=True)
_IDENTIFIER = re.compile(r"[a-z][a-z0-9-]{1,62}")
_SECRET_NAME = re.compile(r"subscriber-(?:invite|session)-hmac-(?:current|previous)")
_DIGEST = re.compile(r"[a-z0-9./_-]+@sha256:[a-f0-9]{64}")
_HOSTNAME = re.compile(r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")
_REQUIRED_DIGEST = "IMAGE_DIGEST_REQUIRED"
_FORBIDDEN_SECRET_TERMS = ("telegram", "email", "payment", "social", "bot")


class ServiceAccountGrant(BaseModel):
    """A proposed grant, not an instruction to mutate IAM."""

    model_config = _CONFIG
    service_account: str
    resource: str
    roles: tuple[str, ...]

    @field_validator("service_account", "resource")
    @classmethod
    def safe_identifier(cls, value: str) -> str:
        if not _IDENTIFIER.fullmatch(value):
            raise ValueError("unsafe_identifier")
        return value

    @field_validator("roles")
    @classmethod
    def nonempty_roles(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or any(not item.startswith("roles/") for item in value):
            raise ValueError("unsafe_role")
        return value


class SubscriberDeploymentPlan(BaseModel):
    """Static deployment boundary; it neither reads nor writes cloud state."""

    model_config = _CONFIG
    web_service: str
    core_service: str
    web_runtime_service_account: str
    core_runtime_service_account: str
    public_hosts: tuple[str, str]
    default_url_disabled: bool
    service_accounts: tuple[ServiceAccountGrant, ...]
    secret_names: tuple[str, ...]
    gcp_mutation_count: int
    external_publication_count: int
    telegram_api_call_count: int
    web_image: str = _REQUIRED_DIGEST
    core_image: str = _REQUIRED_DIGEST

    @field_validator("web_service", "core_service", "web_runtime_service_account", "core_runtime_service_account")
    @classmethod
    def service_names_are_safe(cls, value: str) -> str:
        if not _IDENTIFIER.fullmatch(value):
            raise ValueError("unsafe_service_identifier")
        return value

    @field_validator("secret_names")
    @classmethod
    def only_hmac_secret_names(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or any(_SECRET_NAME.fullmatch(item) is None for item in value):
            raise ValueError("secret_name_not_allowlisted")
        if any(term in item.lower() for item in value for term in _FORBIDDEN_SECRET_TERMS):
            raise ValueError("forbidden_secret_name")
        return value

    @field_validator("web_image", "core_image")
    @classmethod
    def immutable_image_or_required_placeholder(cls, value: str) -> str:
        if value != _REQUIRED_DIGEST and _DIGEST.fullmatch(value) is None:
            raise ValueError("immutable_image_digest_required")
        return value

    @field_validator("public_hosts")
    @classmethod
    def public_hosts_are_dns_names(cls, value: tuple[str, str]) -> tuple[str, str]:
        if len(value) != 2 or any(_HOSTNAME.fullmatch(host) is None for host in value):
            raise ValueError("public_hosts_must_be_dns_names")
        return value

    @model_validator(mode="after")
    def enforce_boundary(self) -> "SubscriberDeploymentPlan":
        if self.web_service == self.core_service:
            raise ValueError("web_and_core_must_be_separate")
        public_host, app_host = self.public_hosts
        if public_host == app_host or not app_host.endswith(f".{public_host}"):
            raise ValueError("app_host_must_be_public_host_subdomain")
        if not self.default_url_disabled:
            raise ValueError("default_url_must_be_disabled")
        if any(value != 0 for value in (self.gcp_mutation_count, self.external_publication_count, self.telegram_api_call_count)):
            raise ValueError("design_time_counters_must_be_zero")
        if self.web_runtime_service_account != "subscriber-web-runtime" or self.core_runtime_service_account != "subscriber-core-runtime":
            raise ValueError("unapproved_runtime_service_account")
        if self.web_runtime_service_account == self.core_runtime_service_account:
            raise ValueError("web_and_core_runtime_identities_must_differ")
        allowed = {
            (self.web_runtime_service_account, self.core_service, ("roles/run.invoker",)),
            ("dashboard-runtime", self.core_service, ("roles/run.invoker",)),
            (self.core_runtime_service_account, "subscriber-state", ("roles/datastore.user",)),
            (self.core_runtime_service_account, "publication-artifacts", ("roles/storage.objectViewer",)),
            (self.core_runtime_service_account, "subscriber-audit", ("roles/storage.objectCreator",)),
            *{(self.core_runtime_service_account, secret, ("roles/secretmanager.secretAccessor",)) for secret in self.secret_names},
        }
        actual = {(grant.service_account, grant.resource, grant.roles) for grant in self.service_accounts}
        if len(actual) != len(self.service_accounts) or actual != allowed:
            raise ValueError("iam_grants_must_match_exact_allowlist")
        return self


def build_subscriber_deployment_plan(
    public_host: str = "briefings.example.com",
    app_host: str = "app.briefings.example.com",
) -> SubscriberDeploymentPlan:
    """Return a static proposed topology with validated host overrides."""

    return SubscriberDeploymentPlan(
        web_service="subscriber-web",
        core_service="subscriber-core",
        web_runtime_service_account="subscriber-web-runtime",
        core_runtime_service_account="subscriber-core-runtime",
        public_hosts=(public_host, app_host),
        default_url_disabled=True,
        service_accounts=(
            ServiceAccountGrant(service_account="subscriber-web-runtime", resource="subscriber-core", roles=("roles/run.invoker",)),
            ServiceAccountGrant(service_account="subscriber-core-runtime", resource="subscriber-state", roles=("roles/datastore.user",)),
            ServiceAccountGrant(service_account="subscriber-core-runtime", resource="publication-artifacts", roles=("roles/storage.objectViewer",)),
            ServiceAccountGrant(service_account="subscriber-core-runtime", resource="subscriber-audit", roles=("roles/storage.objectCreator",)),
            ServiceAccountGrant(service_account="dashboard-runtime", resource="subscriber-core", roles=("roles/run.invoker",)),
            ServiceAccountGrant(service_account="subscriber-core-runtime", resource="subscriber-invite-hmac-current", roles=("roles/secretmanager.secretAccessor",)),
            ServiceAccountGrant(service_account="subscriber-core-runtime", resource="subscriber-invite-hmac-previous", roles=("roles/secretmanager.secretAccessor",)),
            ServiceAccountGrant(service_account="subscriber-core-runtime", resource="subscriber-session-hmac-current", roles=("roles/secretmanager.secretAccessor",)),
            ServiceAccountGrant(service_account="subscriber-core-runtime", resource="subscriber-session-hmac-previous", roles=("roles/secretmanager.secretAccessor",)),
        ),
        secret_names=("subscriber-invite-hmac-current", "subscriber-invite-hmac-previous", "subscriber-session-hmac-current", "subscriber-session-hmac-previous"),
        gcp_mutation_count=0,
        external_publication_count=0,
        telegram_api_call_count=0,
    )
