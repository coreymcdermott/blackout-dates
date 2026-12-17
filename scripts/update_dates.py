#!/usr/bin/env python3
"""Build data/blackout-periods.json from the RBA's public Board meeting schedule.

Rule: a blackout runs from 2:00 pm on the Wednesday before each Monetary Policy
Board meeting to 5:00 pm on the meeting day (the Tuesday), Sydney time.

Usage:
  python3 scripts/update_dates.py                 # fetch rba.gov.au, write data/blackout-periods.json
  python3 scripts/update_dates.py --html page.html # parse a saved copy instead
  python3 scripts/update_dates.py --check          # exit 1 if the file would change

Only the standard library is used, so the GitHub Action needs no installs.
"""
import argparse
import html
import json
import re
import sys
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SOURCE = "https://www.rba.gov.au/schedules-events/board-meeting-schedules.html"
ZONE = ZoneInfo("Australia/Sydney")
START_TIME = time(14, 0)  # Wednesday before the meeting
END_TIME = time(17, 0)    # meeting Tuesday
OUT = Path(__file__).resolve().parent.parent / "data" / "blackout-periods.json"
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], start=1)}


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "blackout-dates-bot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def meeting_days(page: str) -> list[date]:
    """The last day of each Monetary Policy Board meeting, from every yearly table."""
    days = []
    tables = re.findall(r"<table.*?</table>", page, re.S | re.I)
    for table in tables:
        cap = re.search(r"<caption[^>]*>\s*Board meeting schedule\s+(\d{4})\s*</caption>", table, re.S | re.I)
        if not cap:
            continue
        year = int(cap.group(1))
        head = re.search(r"<thead.*?</thead>", table, re.S | re.I)
        cols = [re.sub(r"<[^>]+>", "", c).strip().lower()
                for c in re.findall(r"<th[^>]*>(.*?)</th>", head.group(0) if head else "", re.S | re.I)]
        try:
            mpb = cols.index("monetary policy board") - 1  # minus the Month column
        except ValueError:
            raise SystemExit(f"{year}: no 'Monetary Policy Board' column; the page layout changed")
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S | re.I):
            month_cell = re.search(r'<th[^>]*scope="row"[^>]*>(.*?)</th>', row, re.S | re.I)
            if not month_cell:
                continue
            row_month = MONTHS.get(re.sub(r"<[^>]+>", "", month_cell.group(1)).strip().lower())
            cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)
            if row_month is None or len(cells) <= mpb:
                continue
            text = html.unescape(re.sub(r"<[^>]+>", "", cells[mpb])).strip()
            if not text:
                continue
            # "8–9 February" or "31 July–1 August": the meeting ends on the last "day month".
            found = re.findall(r"(\d{1,2})\s+([A-Za-z]+)", text)
            if not found:
                found = [(re.findall(r"\d{1,2}", text)[-1], next(k for k, v in MONTHS.items() if v == row_month))]
            d, m = found[-1]
            month = MONTHS.get(m.lower())
            if month is None:
                raise SystemExit(f"{year}: cannot read '{text}'")
            y = year + 1 if month < row_month else year
            days.append(date(y, month, int(d)))
    return sorted(set(days))


def period(meeting: date) -> dict:
    if meeting.weekday() != 1:
        print(f"note: meeting {meeting} is not a Tuesday; using the Wednesday 6 days before", file=sys.stderr)
    start = datetime.combine(meeting - timedelta(days=6), START_TIME, ZONE)
    end = datetime.combine(meeting, END_TIME, ZONE)
    return {"meeting": meeting.isoformat(), "start": start.isoformat(), "end": end.isoformat()}


def validate(feed: dict, previous: dict | None) -> None:
    ps = feed["periods"]
    if len(ps) < 4:
        raise SystemExit(f"only {len(ps)} periods found; refusing to write")
    for a in ps:
        s, e = datetime.fromisoformat(a["start"]), datetime.fromisoformat(a["end"])
        if not timedelta(days=5) < e - s < timedelta(days=8):
            raise SystemExit(f"odd period length for {a['meeting']}")
    if previous:
        now = datetime.now(timezone.utc)
        old_future = {p["meeting"] for p in previous.get("periods", []) if datetime.fromisoformat(p["end"]) > now}
        new = {p["meeting"] for p in ps}
        gone = sorted(old_future - new)
        if gone:
            # A meeting can be moved; a human should look before the app drops a blackout.
            raise SystemExit(f"future meetings disappeared from the RBA page: {gone}. Review by hand.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="parse this saved page instead of fetching")
    ap.add_argument("--check", action="store_true", help="exit 1 if the output would change")
    args = ap.parse_args()

    page = Path(args.html).read_text() if args.html else fetch(SOURCE)
    meetings = meeting_days(page)
    previous = json.loads(OUT.read_text()) if OUT.exists() else None
    # Keep past periods we already know about, so history is not lost when the RBA drops old years.
    known = {p["meeting"]: p for p in (previous or {}).get("periods", [])}
    for m in meetings:
        known[m.isoformat()] = period(m)
    periods = sorted(known.values(), key=lambda p: p["start"])
    feed = {
        "schemaVersion": 1,
        "source": SOURCE,
        "timeZone": "Australia/Sydney",
        "rule": "From 2:00 pm on the Wednesday before each Monetary Policy Board meeting to 5:00 pm on the meeting day, Sydney time",
        "coversThrough": f"{max(m.year for m in meetings)}-12-31",
        "periods": periods,
    }
    validate(feed, previous)
    same = previous is not None and {k: v for k, v in previous.items() if k != "generatedAt"} == feed
    if args.check:
        sys.exit(0 if same else 1)
    if same:
        print("no change")
        return
    feed = {"schemaVersion": 1, "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"), **{k: v for k, v in feed.items() if k != "schemaVersion"}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(feed, indent=2) + "\n")
    print(f"wrote {len(periods)} periods through {feed['coversThrough']}")


if __name__ == "__main__":
    main()
