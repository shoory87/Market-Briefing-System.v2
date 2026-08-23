from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from market_briefing.publication_models import PublicationPackage
from market_briefing.youtube_builder import build_youtube_package
from market_briefing.youtube_models import YouTubePackage, canonical_youtube_hash
from market_briefing.youtube_renderer import (
    YouTubeRenderError,
    render_youtube_artifacts,
    youtube_adapter_version,
)
from tests.test_youtube_models import _rich_publication_payload


class YouTubeRendererTests(unittest.TestCase):
    def test_four_review_artifacts_are_utf8_deterministic_and_lf_only(self) -> None:
        package = _package()

        left = render_youtube_artifacts(package)
        right = render_youtube_artifacts(package)

        self.assertEqual(left, right)
        self.assertEqual(
            set(left),
            {
                "youtube_package.json",
                "long_script.md",
                "shorts_script.md",
                "video_prompt.md",
            },
        )
        for filename, payload in left.items():
            with self.subTest(filename=filename):
                self.assertNotIn(b"\r", payload)
                self.assertTrue(payload.endswith(b"\n"))
                payload.decode("utf-8")

    def test_long_script_has_chapters_all_facts_sources_and_disclosure(self) -> None:
        package = _package()
        text = render_youtube_artifacts(package)["long_script.md"].decode("utf-8")

        self.assertIn("# 장문 영상 대본", text)
        self.assertIn("## 챕터", text)
        for chapter in package.editorial.chapters:
            self.assertIn(f"{chapter.timecode} {chapter.title}", text)
        for fact in package.editorial.facts:
            with self.subTest(fact_id=fact.fact_id):
                self.assertIn(fact.text, text)
        for source in package.editorial.source_labels:
            self.assertIn(source, text)
        self.assertIn(package.editorial.disclosure, text)

    def test_shorts_uses_only_declared_short_fact_ids_and_stays_bounded(self) -> None:
        package = _package()
        text = render_youtube_artifacts(package)["shorts_script.md"].decode("utf-8")
        fact_map = {fact.fact_id: fact for fact in package.editorial.facts}
        selected = {
            fact_id
            for segment in package.editorial.shorts_script.segments
            for fact_id in segment.fact_ids
        }

        self.assertIn("# Shorts 대본", text)
        self.assertLessEqual(package.editorial.shorts_script.estimated_seconds, 60)
        for fact_id in selected:
            self.assertIn(fact_map[fact_id].text, text)
        for fact_id in set(fact_map) - selected:
            self.assertNotIn(fact_map[fact_id].text, text)
        self.assertIn(package.editorial.disclosure, text)
        self.assertEqual(text.count(package.editorial.disclosure), 1)

    def test_video_prompt_locks_narration_scenes_and_chart_data_refs(self) -> None:
        package = _package()
        text = render_youtube_artifacts(package)["video_prompt.md"].decode("utf-8")

        self.assertIn("# 외부 영상 도구용 사실 잠금 프롬프트", text)
        self.assertIn("새 숫자나 판단을 만들지 마세요", text)
        self.assertIn("영상을 생성하거나 업로드하지 않습니다", text)
        for scene in package.editorial.scenes:
            with self.subTest(scene_id=scene.scene_id):
                self.assertIn(scene.scene_id, text)
                self.assertIn(scene.broll_category, text)
                for data_ref in scene.chart_data_refs:
                    self.assertIn(data_ref, text)

    def test_renderer_rejects_raw_html_script_and_network_resource_without_echo(
        self,
    ) -> None:
        for unsafe in (
            "<script>alert('private-marker')</script>",
            "![차트](https://private-marker.invalid/chart.png)",
            "[검증](//private-marker.invalid/path)",
            "[검증](//127.0.0.1/path)",
            "[검증](//8.8.8.8/path)",
            "[검증](//intranet/path)",
            "[검증](//[::1]/path)",
            "javascript:private-marker",
        ):
            with self.subTest(kind=unsafe[:10]):
                payload = _package().model_dump(mode="json")
                payload["editorial"]["facts"][0]["text"] = unsafe
                payload["package_hash"] = "0" * 64
                seed = YouTubePackage.model_validate(payload)
                package = seed.model_copy(
                    update={"package_hash": canonical_youtube_hash(seed)}
                )
                with self.assertRaises(YouTubeRenderError) as captured:
                    render_youtube_artifacts(package)
                self.assertEqual(captured.exception.code, "unsafe_youtube_markdown")
                self.assertNotIn("private-marker", str(captured.exception))

    def test_tampered_package_hash_is_rejected(self) -> None:
        package = _package().model_copy(update={"package_hash": "0" * 64})

        with self.assertRaisesRegex(
            YouTubeRenderError,
            "invalid_youtube_package_hash",
        ):
            render_youtube_artifacts(package)

    def test_adapter_version_is_bounded_content_hash(self) -> None:
        version = youtube_adapter_version()

        self.assertRegex(version, r"^youtube-adapter\.v1-[a-f0-9]{16}$")
        self.assertEqual(version, youtube_adapter_version())

    def test_adapter_version_fingerprints_renderer_and_worker_bytes(self) -> None:
        original_read_bytes = Path.read_bytes
        baseline = youtube_adapter_version()

        for changed_name in ("youtube_renderer.py", "youtube_worker.py"):
            def changed_bytes(path: Path, *, target: str = changed_name) -> bytes:
                payload = original_read_bytes(path)
                return payload + b"\nreview-change" if path.name == target else payload

            with self.subTest(changed_name=changed_name):
                with patch.object(Path, "read_bytes", changed_bytes):
                    self.assertNotEqual(youtube_adapter_version(), baseline)


def _package():
    publication = PublicationPackage.model_validate(
        deepcopy(_rich_publication_payload())
    )
    return build_youtube_package(
        publication,
        adapter_version=youtube_adapter_version(),
    )


if __name__ == "__main__":
    unittest.main()
