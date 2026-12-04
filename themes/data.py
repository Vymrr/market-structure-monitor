"""Fetch Yahoo Finance daily and weekly bars; build weekly closes from daily."""

from __future__ import annotations

from datetime import datetime, timezone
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


def fetch_chart(symbol: str, interval: str, range_: str = YAHOO_RANGE, session: requests.Session | None = None) -> dict[str, Any]:
    """Return the raw Yahoo chart JSON for one symbol and interval."""
    own = session is None
    s = session or _session()
    url = YAHOO_CHART_URL.format(symbol=symbol)
    last_err: Exception | None = None
    try:
        for attempt in range(3):
            try:
                r = s.get(url, params={"interval": interval, "range": range_}, timeout=25)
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


def fetch_symbol(
    symbol: str,
    session: requests.Session,
    include_in_progress: bool = False,
) -> dict[str, Any]:
    daily_raw, daily_meta = parse_bars(fetch_chart(symbol, "1d", session=session))
    weekly_raw, weekly_meta = parse_bars(fetch_chart(symbol, "1wk", session=session))
    if include_in_progress:
        daily = apply_live_quote(daily_raw, daily_meta)
    else:
        daily = drop_in_progress_daily(daily_raw, daily_meta)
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
