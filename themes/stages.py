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
    SUBSTAGE_BASE_EARLY_WEEKS,
    SUBSTAGE_EARLY_WEEKS,
    SUBSTAGE_EXTENDED_PCT,
    SUBSTAGE_FLAT_RATIO,
    SUBSTAGE_LATE_WEEKS,
    SUBSTAGE_NEAR_PCT,
    SUBSTAGE_SLOPE_LONG_WEEKS,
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
    sub_stage: str | None
    stage_weeks: int | None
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



def canonical_stage(stage: str) -> str:
    """Map legacy labels onto the current stage names."""
    if stage == "Stage 4 (early)":
        return "Stage 4"
    return stage


def _week_slope(smas: list[float | None], i: int, weeks: int) -> float | None:
    j = i - weeks
    if j < 0 or i >= len(smas):
        return None
    now, then = smas[i], smas[j]
    if now is None or then is None or then == 0:
        return None
    return pct_return(now, then)


def slope_run_weeks(smas: list[float | None], direction: str) -> int:
    """Trailing weeks the 30-week SMA has been rising (up) or falling (down)."""
    weeks = 0
    for i in range(len(smas) - 1, 0, -1):
        now, prev = smas[i], smas[i - 1]
        if now is None or prev is None:
            break
        if direction == "up" and now >= prev:
            weeks += 1
            continue
        if direction == "down" and now <= prev:
            weeks += 1
            continue
        break
    return weeks


def flat_run_weeks(
    smas: list[float | None],
    lookback: int = SLOPE_LOOKBACK_WEEKS,
    flat_pct: float = SLOPE_FLAT_PCT,
) -> int:
    """Trailing weeks the 4-week SMA slope has stayed inside the flat band."""
    weeks = 0
    for i in range(len(smas) - 1, lookback - 1, -1):
        slope = _week_slope(smas, i, lookback)
        if slope is None or abs(slope) > flat_pct:
            break
        weeks += 1
    return weeks


def _is_flattening(
    slope_4: float,
    slope_13: float | None,
    side: str,
    weeks: int,
) -> bool:
    """True if the 4-week SMA slope has lost pace vs the 13-week slope.

    The 13-week window is only meaningful once the current run is at least
    that long; otherwise the longer slope still contains the prior trend
    and would mark a fresh Stage 2 or Stage 4 as late.
    """
    if slope_13 is None or weeks < SUBSTAGE_SLOPE_LONG_WEEKS:
        return False
    if side == "up":
        if slope_13 <= 0:
            return False
        return slope_4 < slope_13 * SUBSTAGE_FLAT_RATIO
    if slope_13 >= 0:
        return False
    return slope_4 > slope_13 * SUBSTAGE_FLAT_RATIO


def _range_position(closes: list[float], start: int) -> float | None:
    """0 = range low, 1 = range high, over weekly closes from start to end."""
    if start < 0:
        start = 0
    window = closes[start:]
    if len(window) < 2:
        return None
    lo, hi = min(window), max(window)
    if hi <= lo:
        return None
    return (window[-1] - lo) / (hi - lo)


def classify_substage(
    stage: str,
    price: float,
    sma: float,
    smas: list[float | None],
    weekly_closes: list[float],
    slope_4w_pct: float,
) -> tuple[str | None, int | None]:
    """Return (early|mid|late or None, weeks in the current SMA run).

    Rule-of-thumb guides only, not tested signals. Late overrides early/mid.
    Stage 2 attempt has no sub-stage. Legacy "Stage 4 (early)" is treated as Stage 4.
    """
    stage = canonical_stage(stage)
    i = len(smas) - 1
    slope_13 = _week_slope(smas, i, SUBSTAGE_SLOPE_LONG_WEEKS)
    dist = pct_return(price, sma) if sma else 0.0

    if stage == "Stage 2":
        weeks = slope_run_weeks(smas, "up")
        late = (
            weeks > SUBSTAGE_LATE_WEEKS
            or dist > SUBSTAGE_EXTENDED_PCT
            or _is_flattening(slope_4w_pct, slope_13, "up", weeks)
        )
        if late:
            return "late", weeks
        if weeks < SUBSTAGE_EARLY_WEEKS and dist <= SUBSTAGE_NEAR_PCT:
            return "early", weeks
        return "mid", weeks

    if stage == "Stage 4":
        weeks = slope_run_weeks(smas, "down")
        late = weeks > SUBSTAGE_LATE_WEEKS or _is_flattening(slope_4w_pct, slope_13, "down", weeks)
        if late:
            return "late", weeks
        if weeks < SUBSTAGE_EARLY_WEEKS and dist >= -SUBSTAGE_NEAR_PCT:
            return "early", weeks
        return "mid", weeks

    if stage in {"Stage 1", "Stage 3"}:
        weeks = flat_run_weeks(smas)
        start = max(0, len(weekly_closes) - max(weeks, 1))
        pos = _range_position(weekly_closes, start)
        if stage == "Stage 1":
            late = weeks >= SUBSTAGE_BASE_EARLY_WEEKS or (
                pos is not None and pos >= 2.0 / 3.0 and slope_4w_pct > 0
            )
        else:
            late = weeks >= SUBSTAGE_BASE_EARLY_WEEKS or (
                pos is not None and pos <= 1.0 / 3.0 and slope_4w_pct < 0
            )
        return ("late" if late else "early"), weeks

    return None, None


def format_stage_pill(stage: str, sub_stage: str | None = None) -> str:
    tags = {
        "Stage 2": "S2",
        "Stage 2 attempt (unconfirmed)": "S2?",
        "Stage 3": "S3",
        "Stage 1": "S1",
        "Stage 4": "S4",
        "Stage 4 (early)": "S4",
        "Unclassified": "?",
    }
    tag = tags.get(stage, stage or "—")
    if sub_stage:
        return f"{tag} · {sub_stage.title()}"
    return tag


def format_stage_phrase(stage: str, sub_stage: str | None = None, weeks: int | None = None) -> str:
    labels = {
        "Stage 2": "Stage 2",
        "Stage 2 attempt (unconfirmed)": "Stage 2 attempt",
        "Stage 3": "Stage 3",
        "Stage 1": "Stage 1",
        "Stage 4": "Stage 4",
        "Stage 4 (early)": "Stage 4",
        "Unclassified": "Unclassified",
    }
    label = labels.get(stage, stage or "—")
    if sub_stage and weeks is not None:
        return f"{label} · {sub_stage}, {weeks} weeks"
    if sub_stage:
        return f"{label} · {sub_stage}"
    return label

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
                "Stage 4",
                "S4",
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
                "Stage 4",
                "S4",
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
    sub_stage, stage_weeks = classify_substage(
        stage, w_closes[i], sma, smas, w_closes, slope
    )
    if sub_stage:
        tag = format_stage_pill(stage, sub_stage)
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
        sub_stage=sub_stage,
        stage_weeks=stage_weeks,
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
