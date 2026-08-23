from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlsplit

from .errors import MarketBriefingError
from .publication_models import PublicationSource


_PROHIBITED_PATTERNS = (
    re.compile(r"\b(?:buy|sell|buying|selling)\b", re.IGNORECASE),
    re.compile(
        r"(?:매수|매도)\s*(?:를\s*)?"
        r"(?:추천|권고|하세요|하십시오|하라|해라|해\s*주세요|"
        r"해야\s*합니다|하시기\s*바랍니다|바랍니다)"
    ),
    re.compile(
        r"(?:^|[\n\r.!?;•-]\s*)(?:please\s+)?(?:buy|sell)"
        r"(?=\s|:|$)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:recommend(?:ed)?|should|must)\s+(?:buy|sell)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:target\s+price|price\s+target|stop[\s-]*loss|"
        r"take[\s-]*profit)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:\b(?:allocate|allocation)\b.{0,80}\d+(?:\.\d+)?\s*%|"
        r"\d+(?:\.\d+)?\s*%.{0,40}\b(?:allocation|portfolio\s+weight)\b)",
        re.IGNORECASE,
    ),
    re.compile(
        r"[가-힣A-Za-z0-9·_-]+(?:을|를)\s+(?:지금\s+)?(?:사|파)"
        r"(?:세요|십시오|라|야\s*합니다|시기\s*바랍니다)"
    ),
    re.compile(r"목표\s*(?:가|가격)\s*(?::|은|는)?\s*\d"),
    re.compile(r"손절\s*(?:가|선|라인|기준)"),
    re.compile(
        r"손절\s*(?:을\s*)?"
        r"(?:하세요|하십시오|하라|해라|해야\s*합니다|하시기\s*바랍니다|"
        r"바랍니다)"
    ),
    re.compile(
        r"포트폴리오(?:에서|에)?\s+"
        r"[가-힣A-Za-z0-9·_-]+(?:을|를)\s+"
        r"\d+(?:\.\d+)?\s*%\s*(?:담으세요|편입하세요)"
    ),
    re.compile(
        r"(?:[가-힣A-Za-z0-9·_-]+\s+){0,3}"
        r"비중(?:을|를|은|는)?\s*"
        r"(?:\d+(?:\.\d+)?\s*%(?:\s*(?:로|까지|이상|이하))?\s*)?"
        r"(?:"
        r"(?:확대|축소|상향|하향|조정|설정|배분|유지)\s*"
        r"(?:하세요|하십시오|하라|해\s*주세요|해야\s*합니다|하시기\s*바랍니다)"
        r"|(?:늘리|줄이|높이|낮추)\s*"
        r"(?:세요|십시오|라|시기\s*바랍니다)"
        r")"
    ),
)
_RAW_GAP_PATTERNS = (
    re.compile(r"확인 필요"),
    re.compile(r"데이터 없음"),
    re.compile(
        r"(?<![A-Za-z0-9_])(?:needs_confirmation|source_gap)"
        r"(?![A-Za-z0-9_])",
        re.IGNORECASE,
    ),
)
_SECRET_PATTERNS = (
    re.compile(r"authorization\s*:", re.IGNORECASE),
    re.compile(
        r"(?:api[_-]?key|token|secret|password)\s*[=:]",
        re.IGNORECASE,
    ),
    re.compile(r"oauth_credentials[^/\\\s]*\.json", re.IGNORECASE),
    re.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])"),
    re.compile(
        r"(?<![A-Za-z0-9_-])AIza[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])"
    ),
    re.compile(
        r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{20,255}"
        r"(?![A-Za-z0-9])"
    ),
    re.compile(
        r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{20,}"
        r"(?![A-Za-z0-9_])"
    ),
    re.compile(
        r"(?<![A-Za-z0-9_-])glpat-[A-Za-z0-9_-]{20,}"
        r"(?![A-Za-z0-9_-])"
    ),
    re.compile(
        r"(?<![A-Za-z0-9-])xox[a-z]-[A-Za-z0-9-]{10,}"
        r"(?![A-Za-z0-9-])"
    ),
    re.compile(
        r"(?<![A-Za-z0-9_-])(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}"
        r"(?![A-Za-z0-9_-])"
    ),
    re.compile(
        r"(?<![A-Za-z0-9_-])sk-(?:proj-)?[A-Za-z0-9_-]{20,}"
        r"(?![A-Za-z0-9_-])"
    ),
    re.compile(
        r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{5,}\."
        r"[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}"
        r"(?![A-Za-z0-9_-])"
    ),
    re.compile(
        r"(?<!\d)\d{6,12}:[A-Za-z0-9_-]{30,}"
        r"(?![A-Za-z0-9_-])"
    ),
)
_WINDOWS_PATH = re.compile(r"[A-Za-z]:[\\/](?:[^\s]+)")
_UNIX_INTERNAL_PATH = re.compile(
    r"(?:^|\s)/(?:home|Users|workspace|app|tmp)/[^\s]+",
    re.IGNORECASE,
)
_SENSITIVE_QUERY_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "token",
        "access_token",
        "secret",
        "password",
        "credential",
        "signature",
        "key",
    }
)


class PublicationContractError(MarketBriefingError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def validate_publication_text(text: str) -> None:
    if any(pattern.search(text) for pattern in _PROHIBITED_PATTERNS):
        raise PublicationContractError("prohibited_language")
    if any(pattern.search(text) for pattern in _RAW_GAP_PATTERNS):
        raise PublicationContractError("raw_gap_label")
    if any(pattern.search(text) for pattern in _SECRET_PATTERNS):
        raise PublicationContractError("secret_like_text")
    if _WINDOWS_PATH.search(text) or _UNIX_INTERNAL_PATH.search(text):
        raise PublicationContractError("internal_path")


def safe_source_ref(source: str, title: str) -> PublicationSource:
    validate_publication_text(title)
    safe_url = _safe_https_url(source)
    if safe_url is not None:
        return PublicationSource(
            label=title,
            title=title,
            url=safe_url,
            source_tier="S",
            verification_status="confirmed",
        )
    return _internal_source(title)


def _safe_https_url(source: str) -> str | None:
    try:
        parsed = urlsplit(source)
        hostname = parsed.hostname
        query = parse_qsl(parsed.query, keep_blank_values=True)
    except ValueError:
        return None
    if (
        parsed.scheme.casefold() != "https"
        or not parsed.netloc
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None
    if any(key.casefold() in _SENSITIVE_QUERY_KEYS for key, _ in query):
        return None
    return parsed._replace(fragment="").geturl()


def _internal_source(title: str) -> PublicationSource:
    return PublicationSource(
        label="내부 검증 근거",
        title=title,
        url=None,
        source_tier="S",
        verification_status="confirmed",
    )
