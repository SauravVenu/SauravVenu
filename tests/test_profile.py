#!/usr/bin/env python3
"""Comprehensive test suite for the SauravVenu animated GitHub profile generator."""

from __future__ import annotations

import json
import py_compile
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import fetch_contributions as fc
import make_ascii_svg as ascii_mod
import make_info_card as info_mod
import render_heatmap_svg as heat_mod

SAMPLE_GITHUB_HTML = """
<table>
  <tbody>
    <tr>
      <td id="day-1" data-date="2026-12-25" data-level="0" class="ContributionCalendar-day"></td>
      <td id="day-2" data-date="2026-12-26" data-level="1" class="ContributionCalendar-day"></td>
      <td id="day-3" data-date="2026-12-27" data-level="3" class="ContributionCalendar-day"></td>
      <td id="day-4" data-date="2026-12-28" data-level="2" class="ContributionCalendar-day"></td>
      <td id="day-5" data-date="2026-12-29" data-level="0" class="ContributionCalendar-day"></td>
    </tr>
  </tbody>
</table>
<tool-tip for="day-1">No contributions on December 25th.</tool-tip>
<tool-tip for="day-2">1 contribution on December 26th.</tool-tip>
<tool-tip for="day-3">7 contributions on December 27th.</tool-tip>
<tool-tip for="day-4">3 contributions on December 28th.</tool-tip>
<tool-tip for="day-5">No contributions on December 29th.</tool-tip>
"""


class TestProfileGenerator(unittest.TestCase):
    def test_python_scripts_syntax(self) -> None:
        scripts = list((ROOT_DIR / "scripts").glob("*.py"))
        self.assertGreaterEqual(len(scripts), 5)
        for script in scripts:
            py_compile.compile(str(script), doraise=True)

    def test_parse_contributions_html_and_streaks(self) -> None:
        parsed = fc.parse_contributions_html(SAMPLE_GITHUB_HTML, username="SauravVenu")
        self.assertEqual(parsed["status"], "ok")
        self.assertEqual(len(parsed["days"]), 5)
        self.assertEqual(parsed["total_contributions"], 11)
        # Today (Dec 29) has 0, yesterday (Dec 28) has 3 -> streak is 3 (Dec 26, 27, 28)
        self.assertEqual(parsed["current_streak"], 3)
        self.assertEqual(parsed["longest_streak"], 3)
        self.assertEqual(parsed["best_day"], {"date": "2026-12-27", "count": 7})
        self.assertEqual(parsed["monthly_totals"], {"2026-12": 11})

    def test_zero_contribution_days_and_gaps(self) -> None:
        days = [
            {"date": "2026-12-20", "count": 2, "level": 1},
            {"date": "2026-12-21", "count": 0, "level": 0},
            {"date": "2026-12-22", "count": 0, "level": 0},
            {"date": "2026-12-25", "count": 4, "level": 2},
        ]
        metrics = fc.compute_metrics(days, reference_date=date(2026, 12, 25))
        self.assertEqual(metrics["total_contributions"], 6)
        self.assertEqual(metrics["longest_streak"], 1)
        self.assertEqual(metrics["current_streak"], 1)

    def test_missing_and_malformed_html_returns_unavailable(self) -> None:
        empty = fc.parse_contributions_html("", username="SauravVenu")
        self.assertEqual(empty["status"], "unavailable")
        self.assertEqual(empty["days"], [])
        self.assertIsNone(empty["total_contributions"])

        malformed = fc.parse_contributions_html("<html><body><div>Oops</div></body></html>", username="SauravVenu")
        self.assertEqual(malformed["status"], "unavailable")
        self.assertEqual(malformed["days"], [])

    def test_info_card_svg_animated_and_static(self) -> None:
        anim = info_mod.render_info_card_svg(static=False)
        stat = info_mod.render_info_card_svg(static=True)
        ET.fromstring(anim)
        ET.fromstring(stat)
        self.assertIn("@keyframes fadeInLine", anim)
        self.assertIn("prefers-reduced-motion: reduce", anim)
        self.assertNotIn("@keyframes", stat)

    def test_heatmap_svg_valid_and_unavailable_fallback(self) -> None:
        parsed = fc.parse_contributions_html(SAMPLE_GITHUB_HTML, username="SauravVenu")
        anim = heat_mod.render_heatmap_svg(parsed, static=False)
        stat = heat_mod.render_heatmap_svg(parsed, static=True)
        ET.fromstring(anim)
        ET.fromstring(stat)
        self.assertIn("@keyframes popCell", anim)
        self.assertNotIn("@keyframes", stat)

        unavail = heat_mod.render_heatmap_svg(fc.make_unavailable_payload("SauravVenu", "HTTP 503"), static=False)
        ET.fromstring(unavail)
        self.assertIn("GitHub Contribution Data Unavailable", unavail)

    def test_generated_assets_and_readme(self) -> None:
        expected_svgs = [
            "ascii_portrait.svg",
            "ascii_portrait_static.svg",
            "info_card.svg",
            "info_card_static.svg",
            "contributions.svg",
            "contributions_static.svg",
        ]
        for name in expected_svgs:
            p = ROOT_DIR / "assets" / name
            self.assertTrue(p.exists(), f"Missing generated SVG: {p}")
            content = p.read_text(encoding="utf-8")
            ET.fromstring(content)
            self.assertNotIn("<script", content.lower())
            if name.endswith("_static.svg"):
                self.assertNotIn("@keyframes", content)
            else:
                self.assertIn("prefers-reduced-motion: reduce", content)

        readme = (ROOT_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn('src="assets/contributions.svg"', readme)
        self.assertIn('width="860"', readme)
        self.assertIn('src="assets/ascii_portrait.svg"', readme)
        self.assertIn('width="370"', readme)
        self.assertIn('src="assets/info_card.svg"', readme)
        self.assertIn('width="490"', readme)
        self.assertIn("[GitHub](https://github.com/SauravVenu)", readme)
        self.assertIn("[LinkedIn](https://www.linkedin.com/in/saurav-venu-146b68337/)", readme)
        self.assertIn("[HackerRank](https://www.hackerrank.com/profile/souravv2006)", readme)
        self.assertIn("[LeetCode](https://leetcode.com/u/Saurav_Venu15/)", readme)
        self.assertIn("[RetinaGuard](https://github.com/SauravVenu/RetinaGuard)", readme)
        self.assertIn("[CareerLens](https://github.com/SauravVenu/CareerLens)", readme)
        self.assertIn("[NeuroAssist](https://github.com/SauravVenu/NeuroAssist)", readme)
        self.assertIn(
            "[KRISHISEV — Crop Disease Detection](https://github.com/SauravVenu/Crop-Disease-Detection-System)",
            readme,
        )
        self.assertIn("[AgendaCraft](https://github.com/SauravVenu/AgendaCraft)", readme)
        self.assertNotIn("Property Business AI", readme)

        info_svg = (ROOT_DIR / "assets" / "info_card.svg").read_text(encoding="utf-8")
        self.assertIn('width="490" height="450"', info_svg)
        for proj in ("RetinaGuard", "CareerLens", "NeuroAssist", "KRISHISEV", "AgendaCraft"):
            self.assertIn(proj, info_svg)
        self.assertNotIn("Property Business AI", info_svg)
        self.assertNotIn("Property AI", info_svg)

        ascii_svg = (ROOT_DIR / "assets" / "ascii_portrait.svg").read_text(encoding="utf-8")
        self.assertIn('width="370" height="450"', ascii_svg)

        contrib_svg = (ROOT_DIR / "assets" / "contributions.svg").read_text(encoding="utf-8")
        self.assertIn('width="860" height="210"', contrib_svg)

        preview_html = (ROOT_DIR / "preview" / "index.html").read_text(encoding="utf-8")
        for url in (
            "https://github.com/SauravVenu",
            "https://www.linkedin.com/in/saurav-venu-146b68337/",
            "https://www.hackerrank.com/profile/souravv2006",
            "https://leetcode.com/u/Saurav_Venu15/",
            "https://github.com/SauravVenu/RetinaGuard",
            "https://github.com/SauravVenu/CareerLens",
            "https://github.com/SauravVenu/NeuroAssist",
            "https://github.com/SauravVenu/Crop-Disease-Detection-System",
            "https://github.com/SauravVenu/AgendaCraft",
        ):
            self.assertIn(url, preview_html)
        self.assertNotIn("Property Business AI", preview_html)

    def test_daily_workflow_exists_and_uses_python_311(self) -> None:
        wf = (ROOT_DIR / ".github" / "workflows" / "update-profile.yml").read_text(encoding="utf-8")
        self.assertIn("python-version: '3.11'", wf)
        self.assertIn("requirements-ci.txt", wf)
        self.assertIn("contents: write", wf)
        self.assertIn("cron: '17 2 * * *'", wf)
        self.assertIn("cron: '43 14 * * *'", wf)
        self.assertIn("GITHUB_TZ: Asia/Kolkata", wf)
        self.assertIn("cancel-in-progress: false", wf)
        self.assertIn("FAIL_ON_ERROR: '1'", wf)
        self.assertNotIn("GITHUB_TOKEN", wf)

    def test_timezone_cookie_and_date_validation(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = SAMPLE_GITHUB_HTML

        with patch("fetch_contributions.requests.get", return_value=mock_resp) as mock_get:
            result = fc.fetch_contributions(
                username="SauravVenu",
                tz="Asia/Kolkata",
                max_retries=1,
                retry_delay=0,
                expected_date=date(2026, 12, 29),
            )
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["timezone"], "Asia/Kolkata")
            _, kwargs = mock_get.call_args
            self.assertEqual(kwargs["cookies"], {"tz": "Asia/Kolkata"})

    def test_incomplete_date_fails_validation_and_retries(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = SAMPLE_GITHUB_HTML  # ends on 2026-12-29

        with patch("fetch_contributions.requests.get", return_value=mock_resp) as mock_get:
            result = fc.fetch_contributions(
                username="SauravVenu",
                tz="Asia/Kolkata",
                max_retries=2,
                retry_delay=0,
                expected_date=date(2026, 12, 31),
            )
            self.assertEqual(result["status"], "unavailable")
            self.assertIn("2026-12-31", result["error"])
            self.assertEqual(mock_get.call_count, 2)

    def test_transient_failure_recovers_on_retry(self) -> None:
        fail_resp = MagicMock(status_code=503, text="")
        ok_resp = MagicMock(status_code=200, text=SAMPLE_GITHUB_HTML)

        with patch("fetch_contributions.requests.get", side_effect=[fail_resp, ok_resp]) as mock_get:
            result = fc.fetch_contributions(
                username="SauravVenu",
                tz="Asia/Kolkata",
                max_retries=3,
                retry_delay=0,
                expected_date=date(2026, 12, 29),
            )
            self.assertEqual(result["status"], "ok")
            self.assertEqual(mock_get.call_count, 2)

    def test_save_preserves_valid_data_and_skips_unchanged_writes(self) -> None:
        valid = fc.parse_contributions_html(SAMPLE_GITHUB_HTML, username="SauravVenu")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "contributions.json"

            # First write succeeds
            written, code = fc.save_contributions(valid, out, preserve_existing=True)
            self.assertTrue(written)
            self.assertEqual(code, "updated")

            # Identical data with different fetched_at skips write (prevents redundant commits)
            same_data = dict(valid, fetched_at="2099-01-01T00:00:00+00:00")
            written2, code2 = fc.save_contributions(same_data, out, preserve_existing=True)
            self.assertFalse(written2)
            self.assertEqual(code2, "unchanged")

            # Failed fetch preserves existing valid data
            failed = fc.make_unavailable_payload("SauravVenu", "HTTP 503")
            written3, code3 = fc.save_contributions(failed, out, preserve_existing=True)
            self.assertFalse(written3)
            self.assertEqual(code3, "preserved_existing")
            persisted = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(persisted["status"], "ok")
            self.assertEqual(len(persisted["days"]), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
