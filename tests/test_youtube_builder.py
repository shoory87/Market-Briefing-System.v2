from __future__ import annotations

from copy import deepcopy
import json
import re
import unittest

from market_briefing.publication_models import PublicationPackage
from market_briefing.publication_safety import PublicationContractError
from market_briefing.youtube_builder import build_youtube_package
from market_briefing.youtube_models import (
    YouTubeContractError,
    canonical_youtube_hash,
    iter_youtube_fact_values,
)
from tests.test_youtube_models import _rich_publication_payload
from tests.test_publication_models import _publication_payload


class YouTubeBuilderTests(unittest.TestCase):
    def test_weekly_builder_is_deterministic_source_exact_and_duration_bounded(
        self,
    ) -> None:
        publication = _rich_publication()

        left = build_youtube_package(publication)
        right = build_youtube_package(publication)

        self.assertEqual(left, right)
        self.assertEqual(left.package_hash, canonical_youtube_hash(left))
        self.assertGreaterEqual(left.editorial.long_script.estimated_seconds, 300)
        self.assertLessEqual(left.editorial.long_script.estimated_seconds, 480)
        self.assertLessEqual(left.editorial.shorts_script.estimated_seconds, 60)
        source_values = dict(iter_youtube_fact_values(publication))
        fact_texts = []
        for fact in left.editorial.facts:
            with self.subTest(fact_id=fact.fact_id):
                self.assertEqual(fact.text, source_values[fact.source_path])
                fact_texts.append(fact.text)
        self.assertEqual(len(fact_texts), len(set(fact_texts)))

        source_text = json.dumps(
            publication.editorial.model_dump(mode="json"),
            ensure_ascii=False,
        )
        package_text = " ".join(
            (
                *(fact.text for fact in left.editorial.facts),
                *left.editorial.title_candidates,
                *left.editorial.thumbnail_candidates,
                left.editorial.description,
                left.editorial.pinned_comment,
                left.editorial.disclosure,
            )
        )
        self.assertLessEqual(
            set(re.findall(r"\d+(?:[.,]\d+)?", package_text)),
            set(re.findall(r"\d+(?:[.,]\d+)?", source_text)),
        )

    def test_titles_thumbnails_chapters_and_scene_refs_are_grounded(self) -> None:
        publication = _rich_publication()
        package = build_youtube_package(publication)

        self.assertEqual(len(package.editorial.title_candidates), 3)
        self.assertIn(publication.editorial.title, package.editorial.title_candidates[0])
        self.assertEqual(len(package.editorial.thumbnail_candidates), 3)
        source_fragments = {
            text for _, text in iter_youtube_fact_values(publication)
        }
        for candidate in package.editorial.thumbnail_candidates:
            self.assertIn(candidate, source_fragments)
        starts = [chapter.start_seconds for chapter in package.editorial.chapters]
        self.assertEqual(starts[0], 0)
        self.assertEqual(starts, sorted(starts))

        fact_map = {fact.fact_id: fact for fact in package.editorial.facts}
        segment_map = {
            segment.segment_id: segment
            for segment in (
                *package.editorial.long_script.segments,
                *package.editorial.shorts_script.segments,
            )
        }
        for scene in package.editorial.scenes:
            allowed = {
                ref
                for fact_id in segment_map[scene.segment_id].fact_ids
                for ref in fact_map[fact_id].data_refs
            }
            self.assertLessEqual(set(scene.chart_data_refs), allowed)

    def test_long_role_order_and_shorts_consistency(self) -> None:
        package = build_youtube_package(_rich_publication())
        role_order = [
            "opening",
            "market_character",
            "judgment",
            "liquidity",
            "context",
            "base_case",
            "risk_case",
            "checkpoints",
            "disclosure",
        ]
        ranks = {role: index for index, role in enumerate(role_order)}
        long_roles = [segment.role for segment in package.editorial.long_script.segments]
        self.assertEqual(long_roles, sorted(long_roles, key=ranks.__getitem__))
        self.assertIn("opening", long_roles)
        self.assertIn("judgment", long_roles)
        self.assertIn("context", long_roles)
        self.assertIn("disclosure", long_roles)

        long_fact_ids = {
            fact_id
            for segment in package.editorial.long_script.segments
            for fact_id in segment.fact_ids
        }
        shorts_fact_ids = {
            fact_id
            for segment in package.editorial.shorts_script.segments
            for fact_id in segment.fact_ids
        }
        self.assertLessEqual(shorts_fact_ids, long_fact_ids)
        self.assertIn("투자 권유가 아닙니다", package.editorial.disclosure)

    def test_monthly_and_adapter_version_produce_distinct_packages(self) -> None:
        weekly = build_youtube_package(_rich_publication())
        monthly_payload = _rich_publication_payload()
        monthly_payload["identity"]["briefing_type"] = "monthly_strategy_report"
        monthly_payload["editorial"]["title"] = "월간 전략 리포트"
        monthly = build_youtube_package(PublicationPackage.model_validate(monthly_payload))
        alternate = build_youtube_package(
            _rich_publication(),
            adapter_version="youtube-adapter.v1-alternate",
        )

        self.assertNotEqual(weekly.package_hash, monthly.package_hash)
        self.assertNotEqual(weekly.package_hash, alternate.package_hash)
        self.assertIn("월간", monthly.editorial.title_candidates[0])

    def test_source_less_package_uses_internal_evidence_label(self) -> None:
        payload = _rich_publication_payload()
        payload["editorial"]["sources"] = []
        package = build_youtube_package(PublicationPackage.model_validate(payload))

        self.assertEqual(package.editorial.source_labels, ("내부 검증 근거",))
        self.assertIn("내부 검증 근거", package.editorial.description)

    def test_insufficient_material_is_not_padded_or_repeated(self) -> None:
        publication = PublicationPackage.model_validate(_publication_payload())

        with self.assertRaises(YouTubeContractError) as captured:
            build_youtube_package(publication)

        self.assertEqual(captured.exception.code, "insufficient_youtube_facts")

    def test_publication_safety_rejects_instruction_secret_and_path_without_echo(
        self,
    ) -> None:
        for unsafe in (
            "Rating: BUY Samsung Electronics",
            "Target price is 100000 KRW",
            "123456789:AA" + "a" * 33,
            "C:/Users/person/private/youtube.txt",
        ):
            payload = _rich_publication_payload()
            payload["editorial"]["summary"] = unsafe
            publication = PublicationPackage.model_validate(payload)
            with self.subTest(kind=unsafe[:12]):
                with self.assertRaises(PublicationContractError) as captured:
                    build_youtube_package(publication)
                self.assertNotIn(unsafe, str(captured.exception))

    def test_data_refs_reject_secret_and_internal_path_without_echo(self) -> None:
        for unsafe in (
            "C:/Users/person/private/token.txt",
            "api_key=PRIVATEVALUE123456789",
        ):
            payload = _rich_publication_payload()
            payload["editorial"]["sections"][0]["data_refs"] = [unsafe]
            publication = PublicationPackage.model_validate(payload)
            with self.subTest(kind=unsafe[:12]):
                with self.assertRaises(PublicationContractError) as captured:
                    build_youtube_package(publication)
                self.assertNotIn(unsafe, str(captured.exception))

    def test_duplicate_data_refs_are_normalized_without_raw_validation_echo(self) -> None:
        payload = _rich_publication_payload()
        payload["editorial"]["sections"][0]["data_refs"] = [
            "private-marker",
            "private-marker",
        ]

        package = build_youtube_package(PublicationPackage.model_validate(payload))

        facts_with_marker = [
            fact for fact in package.editorial.facts if "private-marker" in fact.data_refs
        ]
        self.assertTrue(facts_with_marker)
        self.assertTrue(
            all(len(fact.data_refs) == len(set(fact.data_refs)) for fact in facts_with_marker)
        )

    def test_oversized_required_claim_fails_without_truncation(self) -> None:
        payload = _rich_publication_payload()
        marker = "검증사실" * 1001
        payload["editorial"]["core_judgment"] = marker
        publication = PublicationPackage.model_validate(payload)

        with self.assertRaises(YouTubeContractError) as captured:
            build_youtube_package(publication)

        self.assertEqual(captured.exception.code, "youtube_content_out_of_bounds")
        self.assertNotIn(marker, str(captured.exception))


def _rich_publication() -> PublicationPackage:
    return PublicationPackage.model_validate(deepcopy(_rich_publication_payload()))


if __name__ == "__main__":
    unittest.main()
