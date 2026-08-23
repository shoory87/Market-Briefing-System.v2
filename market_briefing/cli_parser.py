from __future__ import annotations

import argparse

from .cli_parser_core import register_core_commands
from .cli_parser_sources import register_source_collection_commands
from .cli_parser_scheduling import register_scheduling_commands
from .cli_parser_output import register_output_commands
from .cli_parser_phase10_13 import register_phase10_13_commands
from .cli_parser_phase14 import register_phase14_commands
from .cli_parser_phase15e_l import register_phase15e_l_commands
from .cli_parser_phase15aa_ad import register_phase15aa_ad_commands
from .cli_parser_phase15ae import register_phase15ae_commands
from .cli_parser_phase15ag_bc import register_phase15ag_bc_commands
from .cli_parser_phase15bd import register_phase15bd_commands
from .cli_parser_phase17 import register_phase17_commands
from .cli_parser_phase18 import register_phase18_commands
from .cli_parser_final import register_final_commands
from .cli_parser_publication import register_publication_commands
from .cli_parser_instagram import register_instagram_commands
from .cli_parser_youtube import register_youtube_commands


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="market-briefing",
        description="Investment Briefing System V2 CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    register_core_commands(subparsers)
    register_source_collection_commands(subparsers)
    register_scheduling_commands(subparsers)
    register_output_commands(subparsers)
    register_phase10_13_commands(subparsers)
    register_phase14_commands(subparsers)
    register_phase15e_l_commands(subparsers)
    register_phase15aa_ad_commands(subparsers)
    register_phase15ae_commands(subparsers)
    register_phase15ag_bc_commands(subparsers)
    register_phase15bd_commands(subparsers)
    register_phase17_commands(subparsers)
    register_phase18_commands(subparsers)
    register_final_commands(subparsers)
    register_publication_commands(subparsers)
    register_instagram_commands(subparsers)
    register_youtube_commands(subparsers)
    return parser
