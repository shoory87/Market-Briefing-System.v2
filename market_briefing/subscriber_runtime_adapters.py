from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta, timezone
import hashlib
import threading
from typing import Any, Self

import requests

from .dashboard_iap import DashboardIapError
from .dashboard_publications import DashboardPublicationIdentity, DashboardPublicationRepository
from .dashboard_gcs_store import GcsDashboardArtifactStore
from .subscriber_audit import SubscriberAuditEvent
from .subscriber_audit_storage import SubscriberActivityReadError, SubscriberActivitySummary
from .subscriber_core_app import VerifiedAsset, VerifiedCaller, VerifiedRelease
from .subscriber_models import SubscriberInvite, SubscriberRecord, SubscriberSession
from .subscriber_publication import SubscriberPublicationError, SubscriberWebApproval
from .subscriber_tokens import TokenKeyRing
from .subscriber_publication_storage import SubscriberPublicationStorage


_PUBLIC_ISSUE_PREFIX = {
    "weekly_strategy_report": "weekly",
    "monthly_strategy_report": "monthly",
}


class SecretManagerTokenKeyRing(TokenKeyRing):
    def __init__(self, *, project_id: str, current_name: str, previous_name: str) -> None:
        if not project_id or not current_name or not previous_name:
            raise ValueError("token_key_secret_names_required")
        self._project_id = project_id
        self._names = (current_name, previous_name)
        self._client: Any | None = None
        self._cache: dict[str, bytes] | None = None
        self._lock = threading.RLock()

    def current(self) -> tuple[str, bytes]:
        keys = self._load()
        return self._names[0], keys[self._names[0]]

    def verify_keys(self) -> tuple[tuple[str, bytes], ...]:
        keys = self._load()
        return tuple((name, keys[name]) for name in self._names if name in keys)

    def _load(self) -> dict[str, bytes]:
        with self._lock:
            if self._cache is not None:
                return dict(self._cache)
            from google.cloud import secretmanager

            self._client = self._client or secretmanager.SecretManagerServiceClient()
            loaded: dict[str, bytes] = {}
            for name in self._names:
                resource = f"projects/{self._project_id}/secrets/{name}/versions/latest"
                response = self._client.access_secret_version(request={"name": resource})
                value = bytes(response.payload.data)
                if len(value) < 32:
                    raise ValueError("token_key_too_short")
                loaded[name] = value
            self._cache = loaded
            return dict(loaded)


class GoogleServiceIdentityVerifier:
    def __init__(
        self,
        *,
        audience: str,
        dashboard_accounts: frozenset[str],
        web_accounts: frozenset[str],
        scheduler_accounts: frozenset[str] = frozenset(),
    ) -> None:
        self._audience = audience
        self._dashboard_accounts = dashboard_accounts
        self._web_accounts = web_accounts
        self._scheduler_accounts = scheduler_accounts

    def verify(self, value: str | None) -> VerifiedCaller | None:
        if not value:
            return None
        try:
            from google.auth import jwt

            certs_response = requests.get("https://www.googleapis.com/oauth2/v1/certs", timeout=10)
            certs_response.raise_for_status()
            claims = jwt.decode(value, certs=certs_response.json(), audience=self._audience)
            email = str(claims.get("email", ""))
            if claims.get("iss") not in {"https://accounts.google.com", "accounts.google.com"}:
                return None
            expires = datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc)
            match email:
                case email if email in self._dashboard_accounts:
                    kind = "dashboard_admin"
                case email if email in self._web_accounts:
                    kind = "subscriber_web"
                case email if email in self._scheduler_accounts:
                    kind = "subscriber_scheduler"
                case _:
                    return None
            return VerifiedCaller(
                kind=kind,
                actor_ref=email,
                audience=str(claims.get("aud", "")),
                service_account=email,
                expires_at=expires,
            )
        except (KeyError, TypeError, ValueError, DashboardIapError):
            return None


class GoogleIdTokenProvider:
    def id_token(self, *, audience: str) -> str:
        from google.auth.transport.requests import Request
        from google.auth import compute_engine

        request = Request()
        credentials = compute_engine.IDTokenCredentials(
            request,
            target_audience=audience,
            use_metadata_identity_endpoint=True,
        )
        credentials.refresh(request)
        if not credentials.token:
            raise RuntimeError("core_id_token_unavailable")
        return credentials.token


class RequestsCoreHttpTransport:
    def __init__(self, *, timeout_seconds: float = 15.0) -> None:
        self._timeout_seconds = timeout_seconds
        self._session = requests.Session()

    def request(self, *, method: str, url: str, headers: dict[str, str], json: dict[str, Any] | None = None) -> Any:
        return self._session.request(method, url, headers=headers, json=json, timeout=self._timeout_seconds, allow_redirects=False)


class FirestoreSubscriberReadState:
    COLLECTION = "subscriber_read_state"

    def __init__(self, *, client: Any, database: str) -> None:
        self._client = client
        self.database = database

    @classmethod
    def from_default_credentials(cls, *, project_id: str, database: str) -> Self:
        from google.cloud import firestore

        return cls(client=firestore.Client(project=project_id, database=database), database=database)

    def is_read(self, *, subscriber_id: str, issue_id: str) -> bool:
        return bool(self._doc(subscriber_id, issue_id).get().exists)

    def mark_read(self, *, subscriber_id: str, issue_id: str) -> None:
        now = datetime.now(timezone.utc)
        reference = self._doc(subscriber_id, issue_id)
        reference.set({"subscriber_id": subscriber_id, "issue_id": issue_id, "read_at": now}, merge=True)

    def _doc(self, subscriber_id: str, issue_id: str) -> Any:
        digest = hashlib.sha256(f"{subscriber_id}\0{issue_id}".encode("utf-8")).hexdigest()
        return self._client.collection(self.COLLECTION).document(digest)


class FirestoreSubscriberPublicationStorage(SubscriberPublicationStorage):
    COLLECTION = "subscriber_publication_metadata"

    def __init__(self, *, client: Any, database: str) -> None:
        self._client = client
        self.database = database

    @classmethod
    def from_default_credentials(cls, *, project_id: str, database: str) -> Self:
        from google.cloud import firestore

        return cls(client=firestore.Client(project=project_id, database=database), database=database)

    def create_approval(self, approval: Any) -> Any:
        reference = self._doc("approval", approval.approval_id)
        if reference.get().exists:
            found = self._approval(reference.get().to_dict())
            if found is None or found.model_dump(mode="json") != approval.model_dump(mode="json"):
                raise ValueError("approval_conflict")
            return found
        reference.create({"record_type": "approval", "value": approval.model_dump(mode="json")})
        return approval

    def get_approval(self, approval_id: str) -> Any | None:
        snapshot = self._doc("approval", approval_id).get()
        return None if not snapshot.exists else self._approval(snapshot.to_dict())

    def publish_release(self, release: Any, idempotency_key: str, published_at: Any) -> Any:
        idempotency_ref = self._doc("idempotency", hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest())
        release_ref = self._doc("release", release.public_version_id)
        transaction = self._client.transaction()
        existing_idempotency = transaction.get(idempotency_ref)
        if existing_idempotency.exists:
            prior_id = existing_idempotency.to_dict().get("release_id")
            found = self.get_release(str(prior_id)) if prior_id else None
            if found is None:
                raise ValueError("publication_idempotency_state_invalid")
            return found
        existing = transaction.get(release_ref)
        if existing.exists:
            found = self._release(existing.to_dict())
            transaction.set(idempotency_ref, {"record_type": "idempotency", "release_id": found.public_version_id})
            transaction.commit()
            return found
        current = self.list_releases(release.issue_id)
        published = [item for item in current if item.state == "PUBLISHED"]
        if len(published) > 1:
            raise ValueError("current_release_conflict")
        payload = release.model_copy(update={"state": "PUBLISHED", "published_at": published_at})
        if published and published[0].content_hash == payload.content_hash:
            raise ValueError("current_release_conflict")
        if published:
            predecessor_ref = self._doc("release", published[0].public_version_id)
            transaction.update(predecessor_ref, {"value.state": "SUPERSEDED", "value.replacement_version_id": payload.public_version_id})
        transaction.create(release_ref, {"record_type": "release", "value": payload.model_dump(mode="json")})
        transaction.create(idempotency_ref, {"record_type": "idempotency", "release_id": payload.public_version_id})
        transaction.commit()
        return payload

    def withdraw_release(self, public_version_id: str, actor: str, reason_code: str, withdrawn_at: Any) -> Any:
        reference = self._doc("release", public_version_id)
        transaction = self._client.transaction()
        snapshot = transaction.get(reference)
        if not snapshot.exists:
            raise ValueError("release_not_found")
        found = self._release(snapshot.to_dict())
        if found.state != "PUBLISHED":
            raise ValueError("invalid_release_transition")
        payload = found.model_copy(update={"state": "WITHDRAWN", "withdrawn_by": actor, "withdrawal_reason_code": reason_code, "withdrawn_at": withdrawn_at})
        transaction.update(reference, {"value": payload.model_dump(mode="json")})
        transaction.commit()
        return payload

    def get_release(self, public_version_id: str) -> Any | None:
        snapshot = self._doc("release", public_version_id).get()
        return None if not snapshot.exists else self._release(snapshot.to_dict())

    def list_releases(self, issue_id: str) -> tuple[Any, ...]:
        query = self._client.collection(self.COLLECTION).where("record_type", "==", "release").where("value.issue_id", "==", issue_id)
        return tuple(item for snapshot in query.stream() if (item := self._release(snapshot.to_dict())) is not None)

    def _doc(self, kind: str, identifier: str) -> Any:
        return self._client.collection(self.COLLECTION).document(f"{kind}-{identifier}")

    @staticmethod
    def _approval(payload: dict[str, Any] | None) -> SubscriberWebApproval | None:
        if not payload or payload.get("record_type") != "approval":
            return None
        try:
            return SubscriberWebApproval.model_validate(payload["value"])
        except (KeyError, TypeError, ValueError):
            return None

    @staticmethod
    def _release(payload: dict[str, Any] | None) -> Any | None:
        if not payload or payload.get("record_type") != "release":
            return None
        from .subscriber_publication import SubscriberRelease

        try:
            return SubscriberRelease.model_validate(payload["value"])
        except (KeyError, TypeError, ValueError):
            return None


class GcsSubscriberPublicationReader:
    def __init__(self, *, store: GcsDashboardArtifactStore, repository: DashboardPublicationRepository, root_prefix: str = "publications") -> None:
        self._store = store
        self._repository = repository
        self._root_prefix = root_prefix.rstrip("/")
        self._identities: dict[str, DashboardPublicationIdentity] = {}

    @classmethod
    def from_default_credentials(cls, *, bucket_name: str, project_id: str, root_prefix: str = "publications") -> Self:
        store = GcsDashboardArtifactStore.from_default_credentials(bucket_name, project_id=project_id)
        return cls(store=store, repository=DashboardPublicationRepository(store, root_prefix), root_prefix=root_prefix)

    def current(self, issue_id: str, now: date) -> VerifiedRelease | None:
        candidates = [item for item in self._all(now) if item.issue_id == issue_id and item.state == "PUBLISHED"]
        return candidates[0] if len(candidates) == 1 else None

    def recent(self, now: date, limit: int) -> tuple[VerifiedRelease, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("invalid_publication_limit")
        return tuple(sorted(self._all(now), key=lambda item: item.issue_date, reverse=True)[:limit])

    def get(self, public_version_id: str, now: date) -> VerifiedRelease | None:
        return next((item for item in self._all(now) if item.public_version_id == public_version_id), None)

    def read_verified_asset(self, release: VerifiedRelease, asset_id: str) -> VerifiedAsset:
        if asset_id not in {"html", "pdf"}:
            raise ValueError("invalid_asset_id")
        identity = self._identities.get(release.public_version_id)
        if identity is None:
            raise ValueError("publication_identity_unavailable")
        publication = self._repository.load_detail(identity)
        payload = self._repository.read_asset(identity, asset_id)  # type: ignore[arg-type]
        checksum = hashlib.sha256(payload).hexdigest()
        expected = release.html_checksum if asset_id == "html" else release.pdf_checksum
        if checksum != expected:
            raise ValueError("asset_checksum_mismatch")
        return VerifiedAsset(public_version_id=release.public_version_id, asset_id=asset_id, mime_type="text/html; charset=utf-8" if asset_id == "html" else "application/pdf", checksum=checksum, payload=payload)

    def publish(self, *, actor: str, approval_id: str, idempotency_key: str) -> object:
        del actor, approval_id, idempotency_key
        raise SubscriberPublicationError("publication_requires_dashboard_pipeline")

    def withdraw(self, *, actor: str, public_version_id: str, reason_code: str) -> object:
        del actor, public_version_id, reason_code
        raise SubscriberPublicationError("publication_requires_dashboard_pipeline")

    def _all(self, now: date) -> tuple[VerifiedRelease, ...]:
        cutoff = now.replace(year=now.year - 1) if now.month != 2 or now.day != 29 else now.replace(year=now.year - 1, day=28)
        dates: set[date] = set()
        for key in self._store.list_keys(self._root_prefix + "/"):
            parts = key.removeprefix(self._root_prefix + "/").split("/")
            if len(parts) == 5 and parts[-1] in {"publication_manifest.json", "publication_package.json"}:
                try:
                    found = date.fromisoformat(parts[0])
                except ValueError:
                    continue
                if cutoff <= found <= now:
                    dates.add(found)
        releases: list[VerifiedRelease] = []
        for day in dates:
            snapshot = self._repository.load_date(day)
            for publication in snapshot.publications:
                if publication.status not in {"QA_PASS", "APPROVED"} or publication.identity.briefing_type not in {"weekly_strategy_report", "monthly_strategy_report"}:
                    continue
                assets = {asset.asset_id: asset.checksum for asset in publication.assets}
                if "report_html" not in assets or "report_pdf" not in assets:
                    continue
                release_id = "release-" + hashlib.sha256(f"{publication.identity.briefing_type}:{day}:{publication.identity.content_hash}".encode("utf-8")).hexdigest()
                identity = DashboardPublicationIdentity(
                    date_kst=publication.identity.date_kst,
                    briefing_type=publication.identity.briefing_type,
                    namespace=publication.identity.namespace,
                    content_hash=publication.identity.content_hash,
                )
                self._identities[release_id] = identity
                releases.append(VerifiedRelease(issue_id=f"{_PUBLIC_ISSUE_PREFIX[publication.identity.briefing_type]}-{day.isoformat()}", public_version_id=release_id, issue_date=day, state="PUBLISHED", title=publication.title, date_label=day.isoformat(), summary=publication.summary, cover="", disclosure=publication.editorial.disclosure, html_checksum=assets["report_html"], pdf_checksum=assets["report_pdf"]))
        return tuple(releases)


class GcsSubscriberActivityReader:
    def __init__(self, *, client: Any, bucket_name: str, prefix: str = "subscriber_audit") -> None:
        self._client = client
        self._bucket_name = bucket_name
        self._prefix = prefix.rstrip("/")

    @classmethod
    def from_default_credentials(cls, *, bucket_name: str, project_id: str, prefix: str = "subscriber_audit") -> Self:
        from google.cloud import storage

        return cls(client=storage.Client(project=project_id), bucket_name=bucket_name, prefix=prefix)

    def activity_for_subscriber(self, *, subscriber_id: str, now: datetime, limit: int) -> tuple[SubscriberActivitySummary, ...]:
        if now.tzinfo is None or now.utcoffset() is None or not 1 <= limit <= 100:
            raise SubscriberActivityReadError("invalid_activity_request")
        earliest = now - timedelta(days=90)
        grouped: dict[tuple[str, str, str | None], list[datetime]] = {}
        day = earliest.date()
        while day <= now.date():
            prefix = f"{self._prefix}/{day:%Y/%m/%d}/"
            for blob in self._client.list_blobs(self._bucket_name, prefix=prefix, max_results=1000):
                try:
                    event = SubscriberAuditEvent.model_validate_json(blob.download_as_text(encoding="utf-8"))
                except Exception:
                    continue
                if event.subscriber_id != subscriber_id or not earliest <= event.occurred_at <= now:
                    continue
                identity = event.publication_identity
                publication_id = None if identity is None else ":".join((identity.date_kst.isoformat(), identity.briefing_type, identity.namespace))
                grouped.setdefault((subscriber_id, event.action, publication_id), []).append(event.occurred_at)
            day += timedelta(days=1)
        summaries = [SubscriberActivitySummary(subscriber_id=key[0], action=key[1], publication_id=key[2], event_count=len(values), last_seen=max(values)) for key, values in grouped.items()]
        return tuple(sorted(summaries, key=lambda item: item.last_seen, reverse=True)[:limit])
