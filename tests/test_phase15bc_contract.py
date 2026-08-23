from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

from market_briefing.phase10_sample_dry_run import PHASE10_BRIEFING_TYPES
from market_briefing.phase15bc_campaign import PHASE15BC_DEFAULT_INPUT_DIR
from market_briefing.phase15bc_contract import (
    PHASE15BC_BATCHES,
    Phase15BCCampaignError,
    selected_batch_ids,
)


class Phase15BCContractTests(unittest.TestCase):
    def test_campaign_module_is_available(self) -> None:
        spec = importlib.util.find_spec("market_briefing.phase15bc_campaign")

        self.assertIsNotNone(spec)

    def test_three_batches_cover_all_operating_types_once(self) -> None:
        batch_ids = tuple(batch_id for batch_id, _ in PHASE15BC_BATCHES)
        briefing_types = tuple(
            briefing_type
            for _, batch in PHASE15BC_BATCHES
            for briefing_type in batch
        )

        self.assertEqual(batch_ids, ("batch-1", "batch-2", "batch-3"))
        self.assertEqual(len(briefing_types), 9)
        self.assertEqual(set(briefing_types), set(PHASE10_BRIEFING_TYPES))

    def test_default_input_uses_the_validated_nine_type_live_source_set(self) -> None:
        self.assertEqual(
            PHASE15BC_DEFAULT_INPUT_DIR,
            Path("outputs") / "phase15bc_live_inputs" / "2026-07-20",
        )

    def test_batch_selection_supports_all_and_one_named_batch(self) -> None:
        self.assertEqual(selected_batch_ids("all"), ("batch-1", "batch-2", "batch-3"))
        self.assertEqual(selected_batch_ids("batch-2"), ("batch-2",))

    def test_unknown_batch_is_rejected(self) -> None:
        with self.assertRaises(Phase15BCCampaignError):
            selected_batch_ids("batch-4")


if __name__ == "__main__":
    unittest.main()
