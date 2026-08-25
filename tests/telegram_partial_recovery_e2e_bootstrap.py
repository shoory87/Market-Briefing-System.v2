from __future__ import annotations

import json
import sys
from typing import Final, Literal, TypedDict

_NEGATIVE_CONTROL: Final = "--negative-control"


class BootstrapRecord(TypedDict):
    schema_version: str
    bootstrap_order: Literal[
        "sentinel_before_fixtures",
        "aliases_before_sentinel",
    ]
    accepted: bool


def _emit(record: BootstrapRecord) -> None:
    print(
        "TELEGRAM_RECOVERY_BOOTSTRAP "
        + json.dumps(record, sort_keys=True, separators=(",", ":"))
    )


def main() -> int:
    if _NEGATIVE_CONTROL in sys.argv[1:]:
        from tests.telegram_partial_recovery_prebootstrap_alias import (
            BOOTSTRAP_ORDER as PREBOOTSTRAP_ORDER,
        )

        _emit(
            {
                "schema_version": "telegram_recovery_bootstrap.v1",
                "bootstrap_order": PREBOOTSTRAP_ORDER,
                "accepted": False,
            }
        )
        return 3

    from tests.telegram_partial_recovery_interception import (
        BOOTSTRAP_ORDER as CANONICAL_ORDER,
    )
    from tests.telegram_partial_recovery_interception import (
        bootstrap_installed,
    )

    accepted = bootstrap_installed()
    _emit(
        {
            "schema_version": "telegram_recovery_bootstrap.v1",
            "bootstrap_order": CANONICAL_ORDER,
            "accepted": accepted,
        }
    )
    if not accepted:
        return 3
    from tests.telegram_partial_recovery_unittest_runner import (
        run_recovery_suite,
    )

    return 0 if run_recovery_suite() else 1


if __name__ == "__main__":
    raise SystemExit(main())
