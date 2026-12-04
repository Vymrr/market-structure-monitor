"""Returns, 30-week SMA, slope, and Weinstein-style stage labels."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from .config import (
    NEAR_BAND_PCT,
    PRIOR_LOOKBACK_WEEKS,
    RET_1M_SESSIONS,
    SLOPE_FLAT_PCT,
    SLOPE_LOOKBACK_WEEKS,
    SMA_WEEKS,
)


@dataclass
class ThemeSnapshot:
    symbol: str
    theme: str
    is_benchmark: bool
    as_of: date
    close: float
    prev_close: float
    ret_1d: float
    ret_5d: float
    ret_1m: float
    weekly_close: float
    weekly_close_prev: float
    sma_30w: float
    sma_30w_prev: float
    sma_30w_4w: float
    sma_30w_12w: float
    slope_4w_pct: float
    prior_slope_pct: float
    slope_label: str  # rising | falling | flat
    dist_pct: float
    stage: str
    stage_short: str
    note: str

    def as_plain(self) -> dict[str, Any]:
        d = asdict(self)
        d["as_of"] = self.as_of.isoformat()
        return d


def pct_return(now: float, then: float) -> float:
    return (now / then - 1.0) * 100.0


def sma_series(values: list[float], length: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if length <= 0:
        return out
    running = 0.0
    for i, v in enumerate(values):
        running += v
        if i >= length:
            running -= values[i - length]
        if i >= length - 1:
            out[i] = running / length
    return out


def _slope_label(slope_pct: float) -> str:
    if slope_pct > SLOPE_FLAT_PCT:
        return "rising"
    if slope_pct < -SLOPE_FLAT_PCT:
        return "falling"
    return "flat"


def classify_stage(
    price: float,
    sma: float,
    price_prev: float,
    sma_prev: float,
    slope_pct: float,
    prior_slope_pct: float,
) -> tuple[str, str, str]:
    """Return (stage, short tag, note) from the documented rules.

    Priority:
      1. Stage 2 attempt (unconfirmed) — reclaimed a rising or flat SMA this week
      2. Stage 2 — price above a rising SMA
      3. Stage 4 — price below a falling SMA
         labelled "Stage 4 (early)" if the SMA was still rising in the prior window
      4. Stage 1 — SMA flat, after a decline, price near the SMA
      5. Stage 3 — SMA flat or rolling over after an advance, price near the SMA
      6. Fallback Stage 4 — price meaningfully below a flat SMA after an advance
      7. Fallback Stage 2 — price meaningfully above a flat SMA after a decline
      8. Mixed leftovers (bounce below/above the "wrong" slope) stay in the
         prior regime: below a rising SMA = Stage 2 pullback if near, else
         Stage 3; above a falling SMA = Stage 4 rally.
    """
    rising = slope_pct > SLOPE_FLAT_PCT
    falling = slope_pct < -SLOPE_FLAT_PCT
    flat = not rising and not falling
    above = price > sma
    below = price < sma
    near = abs(pct_return(price, sma)) <= NEAR_BAND_PCT
    after_advance = prior_slope_pct > SLOPE_FLAT_PCT
    after_decline = prior_slope_pct < -SLOPE_FLAT_PCT
    reclaimed = price_prev < sma_prev and above and (rising or flat)

    if reclaimed:
        return (
            "Stage 2 attempt (unconfirmed)",
            "S2?",
            "Price closed back above the 30-week average this week after sitting below it last week. Not yet a confirmed Stage 2.",
        )
    if above and rising:
        return ("Stage 2", "S2", "Price is above a rising 30-week average.")
    if below and falling:
        if after_advance:
            return (
                "Stage 4 (early)",
                "S4e",
                "Price is below a 30-week average that has only just started falling after a prior advance.",
            )
        return ("Stage 4", "S4", "Price is below a falling 30-week average.")

    # Flat SMA, or price and slope disagree.
    if flat:
        if near and after_decline:
            return (
                "Stage 1",
                "S1",
                "The 30-week average has flattened after a decline, and price is near it (a base).",
            )
        if near and after_advance:
            return (
                "Stage 3",
                "S3",
                "The 30-week average has flattened after an advance, and price is chopping around it.",
            )
        if below and after_advance:
            return (
                "Stage 4 (early)",
                "S4e",
                "Price has broken meaningfully below a flattening 30-week average after an advance.",
            )
        if above and after_decline:
            return (
                "Stage 2",
                "S2",
                "Price is holding above a flattening 30-week average after a decline.",
            )
        if above:
            return (
                "Stage 3",
                "S3",
                "Price is above a flattening 30-week average after an advance.",
            )
        if below:
            return (
                "Stage 4",
                "S4",
                "Price is below a flattening 30-week average after a decline.",
            )

    if above and falling:
        return (
            "Stage 4",
            "S4",
            "The 30-week average is still falling; this week's close above it is treated as a rally inside Stage 4.",
        )
    if below and rising:
        if near:
            return (
                "Stage 2",
                "S2",
                "Price has pulled back to, or just under, a still-rising 30-week average.",
            )
        return (
            "Stage 3",
            "S3",
            "Price has dropped more than 3% below a still-rising 30-week average.",
        )
    return ("Unclassified", "?", "The stage rules did not produce a label.")


def snapshot_for(symbol: str, theme: str, is_benchmark: bool, series: dict[str, Any]) -> ThemeSnapshot:
    daily = series["daily"]
    weekly = series["weekly"]
    if len(daily) < RET_1M_SESSIONS + 1:
        raise ValueError(f"{symbol}: need at least {RET_1M_SESSIONS + 1} daily closes, got {len(daily)}")
    if len(weekly) < SMA_WEEKS + PRIOR_LOOKBACK_WEEKS:
        raise ValueError(
            f"{symbol}: need at least {SMA_WEEKS + PRIOR_LOOKBACK_WEEKS} weekly closes, got {len(weekly)}"
        )

    close = daily[-1]["close"]
    prev_close = daily[-2]["close"]
    ret_1d = pct_return(close, prev_close)
    ret_5d = pct_return(close, daily[-6]["close"])
    ret_1m = pct_return(close, daily[-(RET_1M_SESSIONS + 1)]["close"])

    w_closes = [b["close"] for b in weekly]
    smas = sma_series(w_closes, SMA_WEEKS)
    i = len(w_closes) - 1
    i_4 = i - SLOPE_LOOKBACK_WEEKS
    i_12 = i - PRIOR_LOOKBACK_WEEKS
    sma = smas[i]
    sma_prev = smas[i - 1]
    sma_4 = smas[i_4]
    sma_12 = smas[i_12]
    if sma is None or sma_prev is None or sma_4 is None or sma_12 is None:
        raise ValueError(f"{symbol}: 30-week SMA not available far enough back")

    slope = pct_return(sma, sma_4)
    prior = pct_return(sma_4, sma_12)
    stage, tag, note = classify_stage(
        price=w_closes[i],
        sma=sma,
        price_prev=w_closes[i - 1],
        sma_prev=sma_prev,
        slope_pct=slope,
        prior_slope_pct=prior,
    )
    as_of = daily[-1]["dt"].date()
    return ThemeSnapshot(
        symbol=symbol,
        theme=theme,
        is_benchmark=is_benchmark,
        as_of=as_of,
        close=close,
        prev_close=prev_close,
        ret_1d=ret_1d,
        ret_5d=ret_5d,
        ret_1m=ret_1m,
        weekly_close=w_closes[i],
        weekly_close_prev=w_closes[i - 1],
        sma_30w=sma,
        sma_30w_prev=sma_prev,
        sma_30w_4w=sma_4,
        sma_30w_12w=sma_12,
        slope_4w_pct=slope,
        prior_slope_pct=prior,
        slope_label=_slope_label(slope),
        dist_pct=pct_return(w_closes[i], sma),
        stage=stage,
        stage_short=tag,
        note=note,
    )


def weekly_plot_series(series: dict[str, Any], lookback_weeks: int = 52) -> tuple[list, list[float], list[float | None]]:
    """Last ~lookback_weeks of weekly closes plus the 30-week SMA (which needs extra history)."""
    weekly = series["weekly"]
    closes = [b["close"] for b in weekly]
    smas = sma_series(closes, SMA_WEEKS)
    dates = [b["dt"] for b in weekly]
    start = max(0, len(weekly) - lookback_weeks)
    return dates[start:], closes[start:], smas[start:]
