from typing import ClassVar

from pydantic import BaseModel, ConfigDict, ValidationError
import urllib.error
import urllib.request

from .errors import MarketBriefingError
from .http_urlopen import open_http_response


class _MetadataToken(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="ignore", frozen=True, strict=True
    )

    access_token: str


class MetadataTokenError(MarketBriefingError):
    """Raised when a Google metadata token cannot be obtained."""


def metadata_access_token(timeout_seconds: int) -> str:
    request = urllib.request.Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
        headers={"Metadata-Flavor": "Google"},
        method="GET",
    )
    try:
        with open_http_response(request, timeout=timeout_seconds) as response:
            body = response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MetadataTokenError("google_metadata_token_unavailable") from exc
    try:
        token = _MetadataToken.model_validate_json(body).access_token
    except ValidationError as exc:
        raise MetadataTokenError("google_metadata_token_invalid") from exc
    if not token:
        raise MetadataTokenError("google_metadata_token_invalid")
    return token
