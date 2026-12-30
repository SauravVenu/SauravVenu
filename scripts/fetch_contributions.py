#!/usr/bin/env python3
"""Fetch public GitHub contribution calendar WITHOUT a token.

Features:
- Configures GitHub's timezone cookie (`tz=Asia/Kolkata` by default).
- Validates that the fetched calendar includes the current date in the configured timezone.
- Controlled automatic retries with exponential backoff for transient errors / incomplete responses.
- Preserves existing valid contribution data on failure (never overwrites with unavailable/incomplete data).
- Skips rewriting `data/contributions.json` when meaningful contribution data has not changed,
  preventing redundant commits.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore
    ZoneInfoNotFoundError = Exception  # type: ignore

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_USERNAME = "SauravVenu"
DEFAULT_TZ = "Asia/Kolkata"
DEFAULT_OUTPUT = ROOT_DIR / "data" / "contributions.json"
CONTRIB_URL_TEMPLATE = "https://github.com/users/{username}/contributions"

COUNT_RE = re.compile(r"(\d[\d,]*)\s+contribution", re.IGNORECASE)
IST_FALLBACK = timezone(timedelta(hours=5, minutes=30))


def get_today_in_tz(tz_name: str = DEFAULT_TZ) -> date:
    """Return today's calendar date in the given IANA timezone (with safe IST fallback)."""
    if ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo(tz_name)).date()
        except ZoneInfoNotFoundError:
            pass
    if tz_name == "Asia/Kolkata":
        return datetime.now(IST_FALLBACK).date()
    return datetime.now(timezone.utc).date()


def has_expected_date(days: list[dict[str, Any]], expected: date) -> bool:
    """Return True if the parsed days list includes the expected calendar date."""
    target = expected.isoformat()
    return any(str(item.get("date")) == target for item in days)


def has_meaningful_change(existing: dict[str, Any], new_data: dict[str, Any]) -> bool:
    """Compare meaningful contribution fields (ignoring `fetched_at`) to avoid redundant commits."""
    if existing.get("status") != new_data.get("status"):
        return True
    for key in ("days", "total_contributions", "current_streak", "longest_streak", "best_day", "monthly_totals"):
        if existing.get(key) != new_data.get(key):
            return True
    return False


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


def fetch_contributions(
    username: str = DEFAULT_USERNAME,
    timeout: int = 20,
    tz: str = DEFAULT_TZ,
    max_retries: int = 3,
    retry_delay: float = 2.0,
    expected_date: date | None = None,
    require_expected_date: bool = True,
) -> dict[str, Any]:
    """Fetch public GitHub contributions with timezone cookie, date validation, and retries."""
    url = CONTRIB_URL_TEMPLATE.format(username=username)
    headers = {
        "User-Agent": f"{username}-profile-readme-bot/1.0 (+https://github.com/{username})",
        "Accept": "text/html,application/xhtml+xml",
    }
    cookies = {"tz": tz}
    target_date = expected_date if expected_date is not None else get_today_in_tz(tz)

    last_payload = make_unavailable_payload(username, "No fetch attempts executed")

    for attempt in range(1, max(1, max_retries) + 1):
        try:
            resp = requests.get(url, headers=headers, cookies=cookies, timeout=timeout)
        except requests.RequestException as exc:
            last_payload = make_unavailable_payload(username, f"Network error (attempt {attempt}/{max_retries}): {exc}")
        else:
            if resp.status_code == 429:
                last_payload = make_unavailable_payload(username, f"GitHub rate limit HTTP 429 (attempt {attempt}/{max_retries})")
            elif resp.status_code != 200:
                last_payload = make_unavailable_payload(
                    username, f"GitHub returned HTTP {resp.status_code} (attempt {attempt}/{max_retries})"
                )
            else:
                parsed = parse_contributions_html(resp.text, username=username)
                if parsed["status"] == "ok":
                    if not require_expected_date or has_expected_date(parsed["days"], target_date):
                        parsed["timezone"] = tz
                        return parsed
                    last_payload = make_unavailable_payload(
                        username,
                        f"Incomplete calendar: expected date {target_date.isoformat()} ({tz}) not present "
                        f"(latest: {parsed['days'][-1]['date']})",
                    )
                else:
                    last_payload = parsed

        if attempt < max_retries and retry_delay > 0:
            time.sleep(retry_delay * (2 ** (attempt - 1)))

    return last_payload


def save_contributions(
    data: dict[str, Any],
    output_path: Path,
    preserve_existing: bool = True,
) -> tuple[bool, str]:
    """Write contribution JSON safely.

    Returns (written: bool, reason: str).
    - Never overwrites valid existing data with an unavailable/incomplete payload when preserve_existing=True.
    - Skips writing when meaningful contribution data is unchanged.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] | None = None
    if output_path.exists():
        try:
            existing = json.loads(output_path.read_text(encoding="utf-8"))
        except Exception:
            existing = None

    if data.get("status") != "ok":
        if preserve_existing and existing and existing.get("status") == "ok" and existing.get("days"):
            return False, "preserved_existing"
        output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return True, "wrote_unavailable"

    if existing and existing.get("status") == "ok" and not has_meaningful_change(existing, data):
        return False, "unchanged"

    output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return True, "updated"


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", DEFAULT_USERNAME)
    tz = os.environ.get("GITHUB_TZ", DEFAULT_TZ)
    output_path = Path(os.environ.get("CONTRIBUTIONS_OUT", str(DEFAULT_OUTPUT)))
    preserve_existing = os.environ.get("PRESERVE_EXISTING", "1") == "1"
    fail_on_error = os.environ.get("FAIL_ON_ERROR", "0") == "1"
    max_retries = int(os.environ.get("MAX_RETRIES", "3"))

    data = fetch_contributions(username=username, tz=tz, max_retries=max_retries)
    written, status_code = save_contributions(data, output_path, preserve_existing=preserve_existing)

    if data["status"] != "ok":
        print(f"::error::[fetch_contributions] {data['error']}", file=sys.stderr)
        if status_code == "preserved_existing":
            print("::warning::[fetch_contributions] Preserved existing valid contribution data.")
        return 1 if fail_on_error else 0

    if not written and status_code == "unchanged":
        print(f"[fetch_contributions] No meaningful contribution changes for {username} ({tz}); skipping write.")
        return 0

    print(
        f"[fetch_contributions] Updated {len(data['days'])} days ({tz}) — "
        f"{data['total_contributions']} total, streak {data['current_streak']}d, "
        f"longest {data['longest_streak']}d -> {output_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
