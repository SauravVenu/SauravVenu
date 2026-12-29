#!/usr/bin/env python3
"""Fetch public GitHub contribution calendar WITHOUT a token.

Fetches https://github.com/users/<username>/contributions using requests + BeautifulSoup,
parses daily counts, intensity levels, streaks, best day, and monthly totals.
Never fabricates data when unavailable.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_USERNAME = "SauravVenu"
DEFAULT_OUTPUT = ROOT_DIR / "data" / "contributions.json"
CONTRIB_URL_TEMPLATE = "https://github.com/users/{username}/contributions"

COUNT_RE = re.compile(r"(\d[\d,]*)\s+contribution", re.IGNORECASE)


def _parse_tooltip_count(text: str) -> int:
    cleaned = " ".join(text.split())
    if cleaned.lower().startswith("no contributions"):
        return 0
    match = COUNT_RE.search(cleaned)
    if match:
        return int(match.group(1).replace(",", ""))
    return 0


def compute_metrics(days: list[dict[str, Any]], reference_date: date | None = None) -> dict[str, Any]:
    """Compute streaks, best day, monthly totals, and total contributions from real dated records."""
    if not days:
        return {
            "total_contributions": None,
            "current_streak": None,
            "longest_streak": None,
            "best_day": None,
            "monthly_totals": {},
        }

    # Sort chronologically and deduplicate by date
    by_date: dict[date, dict[str, Any]] = {}
    for entry in days:
        try:
            d = date.fromisoformat(str(entry["date"]))
        except (KeyError, ValueError, TypeError):
            continue
        by_date[d] = {
            "date": d.isoformat(),
            "count": max(0, int(entry.get("count", 0))),
            "level": max(0, min(4, int(entry.get("level", 0)))),
        }

    if not by_date:
        return {
            "total_contributions": None,
            "current_streak": None,
            "longest_streak": None,
            "best_day": None,
            "monthly_totals": {},
        }

    sorted_dates = sorted(by_date.keys())
    total_contributions = 0
    longest_streak = 0
    running_streak = 0
    prev_date: date | None = None
    best_day: dict[str, Any] | None = None
    monthly_totals: dict[str, int] = defaultdict(int)

    for d in sorted_dates:
        rec = by_date[d]
        count = rec["count"]
        total_contributions += count
        monthly_totals[d.strftime("%Y-%m")] += count

        if best_day is None or count > best_day["count"]:
            best_day = {"date": rec["date"], "count": count}

        if count > 0:
            if prev_date is not None and (d - prev_date) == timedelta(days=1):
                running_streak += 1
            else:
                running_streak = 1
            if running_streak > longest_streak:
                longest_streak = running_streak
        else:
            running_streak = 0
        prev_date = d

    # Current streak: walk backwards from reference_date (or latest date in calendar).
    # Allow today to have 0 contributions if yesterday had > 0 (timezone/date boundary safe).
    latest = reference_date if reference_date is not None else sorted_dates[-1]
    if latest not in by_date:
        latest = sorted_dates[-1]

    cursor = latest
    if by_date.get(cursor, {}).get("count", 0) == 0:
        yesterday = cursor - timedelta(days=1)
        if by_date.get(yesterday, {}).get("count", 0) > 0:
            cursor = yesterday

    current_streak = 0
    while cursor in by_date and by_date[cursor]["count"] > 0:
        current_streak += 1
        cursor -= timedelta(days=1)

    return {
        "total_contributions": total_contributions,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "best_day": best_day,
        "monthly_totals": dict(sorted(monthly_totals.items())),
    }


def parse_contributions_html(html: str, username: str = DEFAULT_USERNAME) -> dict[str, Any]:
    """Parse GitHub's public contributions HTML fragment into structured data."""
    if not html or not html.strip():
        return make_unavailable_payload(username, "Empty HTML response")

    soup = BeautifulSoup(html, "html.parser")
    cells = soup.select("td.ContributionCalendar-day[data-date]")
    if not cells:
        cells = soup.select("td[data-date][data-level]")

    if not cells:
        return make_unavailable_payload(username, "No contribution calendar cells found in HTML")

    # Map tooltip `for` attribute -> tooltip text
    tooltips: dict[str, str] = {}
    for tip in soup.find_all("tool-tip"):
        target_id = tip.get("for")
        if target_id:
            tooltips[target_id] = tip.get_text(" ", strip=True)

    days: list[dict[str, Any]] = []
    for cell in cells:
        raw_date = cell.get("data-date")
        if not raw_date:
            continue
        try:
            date.fromisoformat(raw_date)
        except ValueError:
            continue

        raw_level = cell.get("data-level", "0")
        try:
            level = max(0, min(4, int(raw_level)))
        except ValueError:
            level = 0

        cell_id = cell.get("id", "")
        if cell.get("data-count") is not None:
            try:
                count = max(0, int(cell["data-count"]))
            except ValueError:
                count = 0
        elif cell_id and cell_id in tooltips:
            count = _parse_tooltip_count(tooltips[cell_id])
        else:
            # Fallback to sr-only text inside cell if present
            sr_text = cell.get_text(" ", strip=True)
            count = _parse_tooltip_count(sr_text)

        days.append({"date": raw_date, "count": count, "level": level})

    if not days:
        return make_unavailable_payload(username, "Parsed zero valid contribution days")

    days.sort(key=lambda item: item["date"])
    metrics = compute_metrics(days)

    return {
        "username": username,
        "status": "ok",
        "source": CONTRIB_URL_TEMPLATE.format(username=username),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "error": None,
        "days": days,
        **metrics,
    }


def make_unavailable_payload(username: str, reason: str) -> dict[str, Any]:
    return {
        "username": username,
        "status": "unavailable",
        "source": CONTRIB_URL_TEMPLATE.format(username=username),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "error": reason,
        "days": [],
        "total_contributions": None,
        "current_streak": None,
        "longest_streak": None,
        "best_day": None,
        "monthly_totals": {},
    }


def fetch_contributions(username: str = DEFAULT_USERNAME, timeout: int = 20) -> dict[str, Any]:
    url = CONTRIB_URL_TEMPLATE.format(username=username)
    headers = {
        "User-Agent": f"{username}-profile-readme-bot/1.0 (+https://github.com/{username})",
        "Accept": "text/html,application/xhtml+xml",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        return make_unavailable_payload(username, f"Network error: {exc}")

    if resp.status_code == 429:
        return make_unavailable_payload(username, "GitHub rate limit (HTTP 429)")
    if resp.status_code != 200:
        return make_unavailable_payload(username, f"GitHub returned HTTP {resp.status_code}")

    return parse_contributions_html(resp.text, username=username)


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", DEFAULT_USERNAME)
    output_path = Path(os.environ.get("CONTRIBUTIONS_OUT", str(DEFAULT_OUTPUT)))
    preserve_existing = os.environ.get("PRESERVE_EXISTING", "0") == "1"

    data = fetch_contributions(username=username)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if data["status"] != "ok":
        print(f"[fetch_contributions] WARNING: {data['error']}", file=sys.stderr)
        if preserve_existing and output_path.exists():
            try:
                existing = json.loads(output_path.read_text(encoding="utf-8"))
                if existing.get("status") == "ok" and existing.get("days"):
                    print("[fetch_contributions] Preserving existing valid contribution data.")
                    return 0
            except Exception:
                pass
        output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return 0

    output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(
        f"[fetch_contributions] Fetched {len(data['days'])} days "
        f"({data['total_contributions']} total contributions, "
        f"current streak {data['current_streak']}d, longest {data['longest_streak']}d) -> {output_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
