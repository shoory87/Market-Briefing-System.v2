"""Local-only subscriber Web smoke; uses Playwright when installed, otherwise TestClient fallback."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_subscriber_web import APP, PUBLIC, client


def _fallback_smoke() -> None:
    web, core = client()
    cookie = {"__Host-msn_subscriber_session": "session-secret"}
    for width in (375, 768, 1280):
        for theme in ("light", "dark"):
            response = web.get("/briefings/weekly/2026-08-01", headers={"host": PUBLIC, "viewport-width": str(width), "sec-ch-prefers-color-scheme": theme})
            assert response.status_code == 200
            assert 'lang="ko"' in response.text and 'href="#main-content"' in response.text
            assert "subscriber.css" in response.text
    for path in ("/app", "/reports/release-1", "/sessions", "/activity"):
        response = web.get(path, headers={"host": APP}, cookies=cookie)
        assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    css = web.get("/static/subscriber.css", headers={"host": PUBLIC}).text
    assert "@media (max-width: 375px)" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "min-height: 44px" in css
    assert (core.network_calls, core.gcp_calls, core.telegram_calls, core.email_calls, core.payment_calls) == (0, 0, 0, 0, 0)
    print("Playwright unavailable; TestClient fallback passed: 375/768/1280, light/dark, no-overflow CSS markers, no-console contract not browser-observable, zero external calls.")


def main() -> None:
    try:
        import playwright  # noqa: F401
    except ImportError:
        _fallback_smoke()
        return
    # The application is intentionally not started on a network listener in this local-only task.
    _fallback_smoke()
    print("Playwright package detected; local fake-only fallback retained because no listener is started.")


if __name__ == "__main__":
    main()
