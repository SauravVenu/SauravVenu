#!/usr/bin/env python3
"""Render a 53-week x 7-day animated GitHub contribution heatmap SVG.

Reads data/contributions.json and produces:
- assets/contributions.svg (diagonal reveal animation, animates once and freezes)
- assets/contributions_static.svg (static fallback; or STATIC=1)

Never fabricates contribution data if status != "ok".
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT_DIR / "data" / "contributions.json"
OUTPUT_SVG = ROOT_DIR / "assets" / "contributions.svg"
OUTPUT_STATIC_SVG = ROOT_DIR / "assets" / "contributions_static.svg"

# GitHub-inspired green palette on dark terminal surface
LEVEL_COLORS = [
    "#161b22",  # level 0
    "#0e4429",  # level 1
    "#006d32",  # level 2
    "#26a641",  # level 3
    "#39d353",  # level 4
]

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _group_into_weeks(days: list[dict[str, Any]]) -> list[list[dict[str, Any] | None]]:
    """Group sorted daily records into Sunday-first 7-day columns (up to 53 weeks)."""
    if not days:
        return []

    weeks: list[list[dict[str, Any] | None]] = []
    current_week: list[dict[str, Any] | None] = [None] * 7

    for item in days:
        d = date.fromisoformat(item["date"])
        # Python weekday(): Mon=0..Sun=6 -> GitHub Sunday-first: Sun=0, Mon=1..Sat=6
        dow = (d.weekday() + 1) % 7
        if dow == 0 and any(x is not None for x in current_week):
            weeks.append(current_week)
            current_week = [None] * 7
        current_week[dow] = item

    if any(x is not None for x in current_week):
        weeks.append(current_week)

    return weeks[-53:]


def render_heatmap_svg(data: dict[str, Any], static: bool = False) -> str:
    width = 860
    height = 210
    grid_x = 46
    grid_y = 60
    cell = 12
    gap = 3
    step = cell + gap  # 15px * 53 = 795px -> ends at 841px

    is_ok = data.get("status") == "ok" and bool(data.get("days"))

    weekday_labels = "\n".join(
        f'  <text x="{grid_x - 8}" y="{grid_y + row * step + 10}" text-anchor="end" class="axis">{lbl}</text>'
        for row, lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]
    )

    if not is_ok:
        reason = escape(str(data.get("error") or "Contribution data unavailable"))
        grid_body = f"""  <rect x="{grid_x}" y="{grid_y}" width="{53 * step - gap}" height="{7 * step - gap}" rx="8" fill="#161b22" stroke="#30363d" stroke-dasharray="5 5"/>
  <text x="{grid_x + (53 * step - gap) / 2:.1f}" y="{grid_y + 48}" text-anchor="middle" class="title-main">GitHub Contribution Data Unavailable</text>
  <text x="{grid_x + (53 * step - gap) / 2:.1f}" y="{grid_y + 70}" text-anchor="middle" class="axis">{reason}</text>"""
        month_labels_xml = ""
        footer_left = "Contributions: unavailable"
        footer_mid = "Streak: — · Longest: —"
    else:
        weeks = _group_into_weeks(data["days"])
        month_els: list[str] = []
        cell_els: list[str] = []
        last_month = -1

        for w_idx, week in enumerate(weeks):
            first_real = next((d for d in week if d is not None), None)
            if first_real is not None:
                m = date.fromisoformat(first_real["date"]).month - 1
                if m != last_month:
                    last_month = m
                    mx = grid_x + w_idx * step
                    month_els.append(f'  <text x="{mx}" y="{grid_y - 10}" class="axis">{MONTH_NAMES[m]}</text>')

            for d_idx, day in enumerate(week):
                if day is None:
                    continue
                x = grid_x + w_idx * step
                y = grid_y + d_idx * step
                level = max(0, min(4, int(day.get("level", 0))))
                color = LEVEL_COLORS[level]
                count = int(day.get("count", 0))
                tip = escape(f"{day['date']}: {count} contribution{'s' if count != 1 else ''}")

                if static:
                    cell_els.append(
                        f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{color}"><title>{tip}</title></rect>'
                    )
                else:
                    delay = (w_idx * 0.025) + (d_idx * 0.045)
                    cell_els.append(
                        f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{color}" class="cell-anim" style="animation-delay:{delay:.3f}s"><title>{tip}</title></rect>'
                    )

        month_labels_xml = "\n".join(month_els)
        grid_body = "\n".join(cell_els)

        total = data.get("total_contributions")
        cur = data.get("current_streak")
        lng = data.get("longest_streak")
        best = data.get("best_day") or {}
        best_str = f" · Best: {best.get('count', 0)} ({best.get('date', '—')})" if best.get("date") else ""
        footer_left = f"{total:,} contributions in the last year" if isinstance(total, int) else "Contributions: —"
        footer_mid = f"Current streak: {cur}d · Longest: {lng}d{best_str}"

    # Legend (Less -> More)
    legend_y = height - 22
    legend_x = width - 168
    legend_rects = "\n".join(
        f'  <rect x="{legend_x + 34 + i * 16}" y="{legend_y - 10}" width="12" height="12" rx="2.5" fill="{c}"/>'
        for i, c in enumerate(LEVEL_COLORS)
    )

    anim_css = ""
    if not static:
        anim_css = """
    @keyframes popCell {
      0% { opacity: 0; }
      100% { opacity: 1; }
    }
    .cell-anim {
      opacity: 0;
      animation: popCell 0.25s ease-out forwards;
    }
    @media (prefers-reduced-motion: reduce) {
      .cell-anim { opacity: 1 !important; animation: none !important; }
    }"""

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">SauravVenu GitHub Contribution Heatmap</title>
  <desc id="desc">53-week GitHub contribution calendar heatmap for SauravVenu with diagonal reveal animation and streak summary.</desc>
  <style>
    .chrome-title {{
      font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 10.5px;
      fill: #8b949e;
    }}
    .title-main {{
      font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 13px;
      font-weight: 700;
      fill: #e6edf3;
    }}
    .axis {{
      font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 10px;
      fill: #8b949e;
    }}
    .footer-total {{
      font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 11px;
      font-weight: 700;
      fill: #39d353;
    }}
    .footer-meta {{
      font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 10.5px;
      fill: #8b949e;
    }}{anim_css}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" stroke-width="1"/>
  <circle cx="16" cy="14" r="4" fill="#ff5f56"/>
  <circle cx="30" cy="14" r="4" fill="#ffbd2e"/>
  <circle cx="44" cy="14" r="4" fill="#27c93f"/>
  <text x="{width / 2:.1f}" y="17" text-anchor="middle" class="chrome-title">gh contributions --user SauravVenu --weeks 53</text>
  <line x1="1" y1="24" x2="{width - 1}" y2="24" stroke="#21262d" stroke-width="1"/>
{month_labels_xml}
{weekday_labels}
{grid_body}
  <text x="{grid_x}" y="{legend_y}" class="footer-total">{escape(footer_left)}</text>
  <text x="{grid_x + 250}" y="{legend_y}" class="footer-meta">{escape(footer_mid)}</text>
  <text x="{legend_x}" y="{legend_y}" class="axis">Less</text>
{legend_rects}
  <text x="{legend_x + 118}" y="{legend_y}" class="axis">More</text>
</svg>
"""
    return svg


def main() -> None:
    if DATA_PATH.exists():
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    else:
        data = {"status": "unavailable", "error": "data/contributions.json not found", "days": []}

    static_only = os.environ.get("STATIC", "0") == "1"
    OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)

    if static_only:
        OUTPUT_STATIC_SVG.write_text(render_heatmap_svg(data, static=True), encoding="utf-8")
        print(f"[render_heatmap_svg] Wrote static heatmap -> {OUTPUT_STATIC_SVG}")
    else:
        OUTPUT_SVG.write_text(render_heatmap_svg(data, static=False), encoding="utf-8")
        OUTPUT_STATIC_SVG.write_text(render_heatmap_svg(data, static=True), encoding="utf-8")
        print(f"[render_heatmap_svg] Wrote animated & static heatmaps -> {OUTPUT_SVG.parent}")


if __name__ == "__main__":
    main()
