from __future__ import annotations

import sys

from .cli_parser import build_parser
from .errors import MarketBriefingError


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except MarketBriefingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
