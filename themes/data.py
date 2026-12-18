"""Fetch Yahoo Finance daily and weekly bars; build weekly closes from daily."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from math import isfinite
from typing import Any
from zoneinfo import ZoneInfo

import requests

from .config import USER_AGENT, YAHOO_CHART_URL, YAHOO_RANGE

NY = ZoneInfo("America/New_York")


class FetchError(RuntimeError):
    pass


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "en-US,en;q=0.9",
        }
    )
    return s


def fetch_chart(symbol: str, interval: str, range_: str = YAHOO_RANGE,
                session: requests.Session | None = None, *, day: date | None = None) -> dict[str, Any]:
    """Return the raw Yahoo chart JSON for one symbol and interval."""
    own = session is None
    s = session or _session()
    url = YAHOO_CHART_URL.format(symbol=symbol)
    params = {"interval": interval, "range": range_}
    if day is not None:
        start = datetime.combine(day, time.min, timezone.utc)
        params = {"period1": int(start.timestamp()), "period2": int((start + timedelta(days=1)).timestamp()),
                  "interval": "1d", "includeAdjustedClose": "true"}
    last_err: Exception | None = None
    try:
        for attempt in range(3):
            try:
                r = s.get(url, params=params, timeout=25)
                r.raise_for_status()
                payload = r.json()
                break
            except (requests.RequestException, ValueError) as exc:
                last_err = exc
                if attempt == 2:
                    raise FetchError(f"{symbol} {interval}: {exc}") from exc
        else:
            raise FetchError(f"{symbol} {interval}: {last_err}")
    finally:
        if own:
            s.close()

    err = payload.get("chart", {}).get("error")
    results = payload.get("chart", {}).get("result") or []
    if err or not results:
        raise FetchError(f"{symbol} {interval}: Yahoo error {err!r}")
    return results[0]


def parse_bars(chart: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse timestamped raw closes (not adjusted) from a Yahoo chart result."""
    meta = chart.get("meta") or {}
    timestamps = chart.get("timestamp") or []
    indicators = chart.get("indicators") or {}
    quotes = (indicators.get("quote") or [{}])[0]
    closes = quotes.get("close") or []
    bars: list[dict[str, Any]] = []
    for ts, close in zip(timestamps, closes):
        if ts is None or close is None:
            continue
        dt = datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone(NY)
        bars.append({"dt": dt, "close": float(close)})
    return bars, meta


def drop_in_progress_daily(bars: list[dict[str, Any]], meta: dict[str, Any], now: datetime | None = None) -> list[dict[str, Any]]:
    """Drop the last daily bar if the New York regular session is still open."""
    if not bars:
        return bars
    now_ny = (now or datetime.now(timezone.utc)).astimezone(NY)
    last = bars[-1]
    if last["dt"].date() != now_ny.date():
        return bars
    regular = ((meta.get("currentTradingPeriod") or {}).get("regular") or {})
    end_ts = regular.get("end")
    if end_ts is None:
        # Fallback: official cash close is 16:00 America/New_York.
        if now_ny.hour < 16 or (now_ny.hour == 16 and now_ny.minute == 0):
            return bars[:-1]
        return bars
    if now_ny.timestamp() < float(end_ts):
        return bars[:-1]
    return bars


def weekly_from_daily(daily: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One bar per ISO week: the last raw daily close in that week (NY date).

    Yahoo's own 1wk series often appends a second in-progress bar for the
    current week (same close, later timestamp). Building weeks from daily
    closes avoids double-counting that bar in the 30-week average.
    """
    weeks: dict[tuple[int, int], dict[str, Any]] = {}
    for bar in daily:
        key = bar["dt"].date().isocalendar()[:2]
        weeks[key] = {"dt": bar["dt"], "close": bar["close"], "iso_week": key}
    return list(weeks.values())


def apply_live_quote(daily: list[dict[str, Any]], meta: dict[str, Any], now: datetime | None = None) -> list[dict[str, Any]]:
    """If Yahoo has a live regular-session price for today, use it as the last close."""
    if not daily:
        return daily
    price = meta.get("regularMarketPrice")
    if price is None:
        return daily
    now_ny = (now or datetime.now(timezone.utc)).astimezone(NY)
    last = daily[-1]
    if last["dt"].date() != now_ny.date():
        return daily
    last = dict(last)
    last["close"] = float(price)
    return daily[:-1] + [last]


def quote_datetime(meta: dict[str, Any]) -> datetime | None:
    ts = meta.get("regularMarketTime")
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def missing_final_close_day(chart: dict[str, Any], now: datetime) -> date | None:
    """Return the exact session only for a dated null final close after its bell."""
    try:
        meta = chart["meta"]
        regular = meta["currentTradingPeriod"]["regular"]
        start, end = regular["start"], regular["end"]
        stamp = chart["timestamp"][-1]
        day = datetime.fromtimestamp(stamp, NY).date()
        row = chart["indicators"]["quote"][0]
        if (meta["dataGranularity"] == "1d" and meta["exchangeTimezoneName"] == "America/New_York"
                and stamp == start and 0 < end - start <= 7 * 3600 and now.timestamp() >= end
                and datetime.fromtimestamp(end, NY).date() == day
                and row["close"][-1] is None):
            return day
    except (AttributeError, IndexError, KeyError, OSError, OverflowError, TypeError, ValueError):
        pass
    return None


def restore_verified_close(chart: dict[str, Any], exact: dict[str, Any], day: date) -> bool:
    """Fill only the missing close from a complete, matching exact-session bar."""
    try:
        hm, dm = chart["meta"], exact["meta"]
        old_ts = chart["timestamp"][-1]
        ts, = exact["timestamp"]
        regular = dm["currentTradingPeriod"]["regular"]
        end = regular["end"]
        if (hm["symbol"] != dm["symbol"] or dm["exchangeTimezoneName"] != hm["exchangeTimezoneName"]
                or dm["dataGranularity"] != "1d" or regular["start"] != old_ts
                or end != hm["currentTradingPeriod"]["regular"]["end"]
                or not (ts == old_ts or end <= ts <= end + 300)
                or any(datetime.fromtimestamp(t, NY).date() != day for t in (old_ts, ts, end))):
            return False
        old, new = chart["indicators"]["quote"][0], exact["indicators"]["quote"][0]
        values = [new[k][0] for k in ("open", "high", "low", "close", "volume")]
        if not all(isinstance(v, (int, float)) and isfinite(v) and v > 0 for v in values):
            return False
        o, h, lo, c, _ = values
        if not (lo <= o <= h and lo <= c <= h) or old["close"][-1] is not None:
            return False
        if any(old[k][-1] != new[k][0] for k in ("open", "high", "low", "volume")):
            return False
        old["close"][-1] = c
        return True
    except (AttributeError, IndexError, KeyError, OSError, OverflowError, TypeError, ValueError):
        return False


def fetch_symbol(
    symbol: str,
    session: requests.Session,
    include_in_progress: bool = False,
) -> dict[str, Any]:
    chart = fetch_chart(symbol, "1d", session=session)
    now = datetime.now(timezone.utc)
    if not include_in_progress and (day := missing_final_close_day(chart, now)) is not None:
        try:
            exact = fetch_chart(symbol, "1d", session=session, day=day)
        except FetchError as exc:
            print(f"WARN {symbol}: exact-date Yahoo close unavailable: {exc}")
        else:
            if restore_verified_close(chart, exact, day):
                print(f"{symbol}: restored verified Yahoo daily close for {day}")
    daily_raw, daily_meta = parse_bars(chart)
    weekly_raw, weekly_meta = parse_bars(fetch_chart(symbol, "1wk", session=session))
    if include_in_progress:
        daily = apply_live_quote(daily_raw, daily_meta)
    else:
        daily = drop_in_progress_daily(daily_raw, daily_meta, now)
    weekly = weekly_from_daily(daily)
    name = daily_meta.get("shortName") or daily_meta.get("longName") or symbol
    return {
        "symbol": symbol,
        "name": name,
        "daily": daily,
        "weekly": weekly,
        "weekly_yahoo": weekly_raw,
        "meta": daily_meta,
        "weekly_meta": weekly_meta,
        "quote_time": quote_datetime(daily_meta),
    }
