"""US cash-session helpers: regular hours, NYSE holidays, workflow gating."""

from __future__ import annotations

import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
SGT = ZoneInfo("Asia/Singapore")

# Regular NYSE cash session. 16:00 is the close bell; leave official close
# to the 22:30 UTC job once Yahoo has settled the session.
OPEN = time(9, 30)
CLOSE = time(16, 0)

CLOSE_CRON = "30 22 * * 1-5"
CLOSE_RETRY_CRON = "47 22 * * 1-5"


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    lead = (weekday - d.weekday()) % 7
    return d + timedelta(days=lead + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    if month == 12:
        d = date(year, 12, 31)
    else:
        d = date(year, month + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _easter_sunday(year: int) -> date:
    # Anonymous Gregorian algorithm.
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ll) // 451
    month, day = divmod(h + ll - 7 * m + 114, 31)
    return date(year, month, day + 1)


def observed(d: date) -> date:
    if d.weekday() == 5:  # Saturday -> Friday
        return d - timedelta(days=1)
    if d.weekday() == 6:  # Sunday -> Monday
        return d + timedelta(days=1)
    return d


def nyse_holidays(year: int) -> set[date]:
    """Standard NYSE full-day holidays for a calendar year (observed)."""
    return {
        observed(date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),  # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),  # Presidents' Day
        _easter_sunday(year) - timedelta(days=2),  # Good Friday
        _last_weekday(year, 5, 0),  # Memorial Day
        observed(date(year, 6, 19)),  # Juneteenth
        observed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),  # Labor Day
        _nth_weekday(year, 11, 3, 4),  # Thanksgiving
        observed(date(year, 12, 25)),
    }


def is_nyse_holiday(d: date) -> bool:
    # Jan 1 Saturday is observed on Dec 31 of the prior year.
    return d in nyse_holidays(d.year) or d in nyse_holidays(d.year + 1)


def is_regular_hours(now: datetime | None = None) -> bool:
    """True during Mon–Fri 09:30 ≤ t < 16:00 America/New_York, not a holiday."""
    now_ny = (now or datetime.now(timezone.utc)).astimezone(NY)
    if now_ny.weekday() >= 5:
        return False
    if is_nyse_holiday(now_ny.date()):
        return False
    t = now_ny.time()
    return OPEN <= t < CLOSE


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and not is_nyse_holiday(d)


def format_quote_stamp(when: datetime) -> dict[str, str]:
    """UTC ISO plus HH:MM labels in ET and SGT."""
    utc = when.astimezone(timezone.utc).replace(microsecond=0)
    et = when.astimezone(NY)
    sgt = when.astimezone(SGT)
    return {
        "quote_time": utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "quote_time_et": et.strftime("%H:%M ET"),
        "quote_time_sgt": sgt.strftime("%H:%M SGT"),
    }


def decide_run_mode(
    event_name: str | None = None,
    cron: str | None = None,
    now: datetime | None = None,
) -> tuple[str, str]:
    """Return (mode, reason) where mode is 'close', 'intraday', or 'skip'."""
    now = now or datetime.now(timezone.utc)
    event = (event_name or "").strip() or "workflow_dispatch"
    schedule = (cron or "").strip()
    now_ny = now.astimezone(NY)

    if event == "schedule" and schedule in {CLOSE_CRON, CLOSE_RETRY_CRON}:
        if not is_trading_day(now_ny.date()):
            return "skip", f"close run on NYSE holiday or weekend ({now_ny.date().isoformat()})"
        if now_ny.time() < CLOSE:
            return "skip", "scheduled close run started before the NYSE close"
        return "close", "scheduled post-close retry" if schedule == CLOSE_RETRY_CRON else "scheduled post-close run"

    if is_regular_hours(now):
        return "intraday", f"regular hours {now_ny.strftime('%H:%M ET')}"

    if event == "workflow_dispatch":
        return "close", "manual run outside regular hours; use last official close"

    return "skip", f"outside regular hours ({now_ny.strftime('%H:%M ET')})"


def write_gate_output(mode: str, reason: str, path: str | None = None) -> None:
    dest = path or os.environ.get("GITHUB_OUTPUT")
    skip = "true" if mode == "skip" else "false"
    lines = [f"skip={skip}", f"mode={mode}", f"reason={reason}"]
    print(f"themes session gate: mode={mode} skip={skip} ({reason})")
    if dest:
        with open(dest, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if args and args[0] not in {"--session-gate", "gate"}:
        print("Usage: python -m themes.session --session-gate", file=sys.stderr)
        return 2
    event = os.environ.get("THEMES_EVENT") or os.environ.get("GITHUB_EVENT_NAME") or ""
    cron = os.environ.get("THEMES_CRON") or os.environ.get("GITHUB_EVENT_SCHEDULE") or ""
    mode, reason = decide_run_mode(event, cron)
    write_gate_output(mode, reason)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
