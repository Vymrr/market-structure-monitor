"""Rank, relative strength vs SPY, history, and day-to-day rotation."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

try:
    from .data import weekly_from_daily
    from .stages import ThemeSnapshot, canonical_stage, snapshot_for
except ImportError:
    from data import weekly_from_daily
    from stages import ThemeSnapshot, snapshot_for

STAGE_QUALITY = {
    "Stage 2": 5,
    "Stage 2 attempt (unconfirmed)": 4,
    "Stage 1": 3,
    "Stage 3": 2,
    "Stage 4 (early)": 1,
    "Stage 4": 0,
}

STAGE_SHORT = {
    "Stage 2": "Stage 2",
    "Stage 2 attempt (unconfirmed)": "Stage 2 attempt",
    "Stage 3": "Stage 3",
    "Stage 1": "Stage 1",
    "Stage 4 (early)": "Stage 4",
    "Stage 4": "Stage 4",
}

RANK_BY = "1-month return"


def session_dates(series_map: dict) -> list[date]:
    """Daily session dates, preferring SPY when it is available."""
    series = series_map.get("SPY") or next(iter(series_map.values()))
    return [b["dt"].date() for b in series["daily"]]


def previous_session(as_of: date, series_map: dict) -> date | None:
    earlier = [d for d in session_dates(series_map) if d < as_of]
    return earlier[-1] if earlier else None


def week_ago_session(as_of: date, series_map: dict) -> date | None:
    """The close five sessions before as_of (the prior week's same weekday)."""
    earlier = [d for d in session_dates(series_map) if d <= as_of]
    if len(earlier) < 6:
        return None
    return earlier[-6]


def truncate_series(series: dict[str, Any], as_of: date) -> dict[str, Any]:
    daily = [b for b in series["daily"] if b["dt"].date() <= as_of]
    if not daily:
        raise ValueError(f"no daily bars on or before {as_of.isoformat()}")
    out = dict(series)
    out["daily"] = daily
    out["weekly"] = weekly_from_daily(daily)
    return out


def snapshots_as_of(
    universe: list[tuple[dict, bool]],
    series_map: dict,
    as_of: date,
) -> list[ThemeSnapshot]:
    snaps: list[ThemeSnapshot] = []
    for row, is_bench in universe:
        symbol = row["symbol"]
        if symbol not in series_map:
            continue
        series = truncate_series(series_map[symbol], as_of)
        snaps.append(snapshot_for(symbol, row["theme"], is_bench, series))
    return snaps


def _spy_returns(snaps: list[ThemeSnapshot]) -> tuple[float | None, float | None, float | None]:
    for s in snaps:
        if s.symbol == "SPY":
            return s.ret_1d, s.ret_5d, s.ret_1m
    return None, None, None


def _rs(value: float, bench: float | None) -> float | None:
    if bench is None:
        return None
    return value - bench


def rank_themes(themes: list[ThemeSnapshot]) -> dict[str, int]:
    """Rank 1 is the best 1-month return among theme funds (not benchmarks)."""
    ordered = sorted(themes, key=lambda t: (-t.ret_1m, -t.ret_5d, t.symbol))
    return {t.symbol: i + 1 for i, t in enumerate(ordered)}


def history_record(
    as_of: date,
    snaps: list[ThemeSnapshot],
    backfill: bool = False,
) -> dict[str, Any]:
    themes = [s for s in snaps if not s.is_benchmark]
    benches = [s for s in snaps if s.is_benchmark]
    ranks = rank_themes(themes)
    spy_1d, spy_5d, spy_1m = _spy_returns(snaps)

    def row(s: ThemeSnapshot, ranked: bool) -> dict[str, Any]:
        return {
            "symbol": s.symbol,
            "theme": s.theme,
            "stage": s.stage,
            "stage_short": s.stage_short,
            "sub_stage": s.sub_stage,
            "stage_weeks": s.stage_weeks,
            "sub_stage": s.sub_stage,
            "stage_weeks": s.stage_weeks,
            "ret_1d": s.ret_1d,
            "ret_5d": s.ret_5d,
            "ret_1m": s.ret_1m,
            "rank": ranks.get(s.symbol) if ranked else None,
            "rs_spy_1d": _rs(s.ret_1d, spy_1d),
            "rs_spy_5d": _rs(s.ret_5d, spy_5d),
            "rs_spy_1m": _rs(s.ret_1m, spy_1m),
            "close": s.close,
            "weekly_close": s.weekly_close,
            "sma_30w": s.sma_30w,
            "slope_label": s.slope_label,
        }

    return {
        "as_of": as_of.isoformat(),
        "source": "Yahoo Finance chart API, raw closes",
        "rank_by": RANK_BY,
        "backfill": backfill,
        "themes": [row(s, True) for s in sorted(themes, key=lambda t: ranks[t.symbol])],
        "benchmarks": [row(s, False) for s in benches],
    }


def load_history(history_dir: Path, as_of: date) -> dict[str, Any] | None:
    path = history_dir / f"{as_of.isoformat()}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_history(history_dir: Path, record: dict[str, Any]) -> Path:
    history_dir.mkdir(parents=True, exist_ok=True)
    path = history_dir / f"{record['as_of']}.json"
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return path


def resolve_prior_record(
    prior_date: date | None,
    history_dir: Path | None,
    universe: list[tuple[dict, bool]],
    series_map: dict,
) -> tuple[dict[str, Any] | None, bool]:
    """Return (record, was_backfilled).

    Prefer a persisted history file. If none exists yet, rebuild the
    prior close from the already-fetched price history so the first
    view still has a comparison.
    """
    if prior_date is None:
        return None, False
    if history_dir is not None:
        existing = load_history(history_dir, prior_date)
        if existing is not None:
            return existing, False
    try:
        snaps = snapshots_as_of(universe, series_map, prior_date)
    except (ValueError, KeyError):
        return None, False
    if not snaps:
        return None, False
    record = history_record(prior_date, snaps, backfill=True)
    if history_dir is not None:
        save_history(history_dir, record)
    return record, True


def short_stage(stage: str | None) -> str:
    if not stage:
        return "—"
    return STAGE_SHORT.get(stage, stage)


def _index_by_symbol(record: dict[str, Any] | None) -> dict[str, dict]:
    if not record:
        return {}
    return {row["symbol"]: row for row in (record.get("themes") or [])}


def _stage_direction(prev: str | None, now: str) -> str | None:
    prev = canonical_stage(prev) if prev else prev
    now = canonical_stage(now)
    if not prev or prev == now:
        return None
    a = STAGE_QUALITY.get(prev)
    b = STAGE_QUALITY.get(now)
    if a is None or b is None:
        return "change"
    if b > a:
        return "up"
    if b < a:
        return "down"
    return "change"


def compare_rotation(
    as_of: date,
    today: dict[str, Any],
    prior: dict[str, Any] | None,
    versus_date: date | None,
    versus_label: str,
) -> dict[str, Any]:
    prev_map = _index_by_symbol(prior)
    rows: list[dict[str, Any]] = []
    stage_changes: list[dict[str, Any]] = []
    for row in today.get("themes") or []:
        prev = prev_map.get(row["symbol"])
        rank = row.get("rank")
        rank_prev = prev.get("rank") if prev else None
        rank_change = None
        if rank is not None and rank_prev is not None:
            rank_change = rank_prev - rank  # positive = moved toward rank 1
        stage_prev = prev.get("stage") if prev else None
        direction = _stage_direction(stage_prev, row["stage"])
        rs_1m = row.get("rs_spy_1m")
        rs_1m_prev = prev.get("rs_spy_1m") if prev else None
        rec = {
            "symbol": row["symbol"],
            "theme": row["theme"],
            "stage": row["stage"],
            "sub_stage": row.get("sub_stage"),
            "stage_weeks": row.get("stage_weeks"),
            "stage_prev": stage_prev,
            "rank": rank,
            "rank_prev": rank_prev,
            "rank_change": rank_change,
            "ret_1d": row.get("ret_1d"),
            "ret_5d": row.get("ret_5d"),
            "ret_1m": row.get("ret_1m"),
            "rs_spy_1d": row.get("rs_spy_1d"),
            "rs_spy_5d": row.get("rs_spy_5d"),
            "rs_spy_1m": rs_1m,
            "rs_spy_1m_prev": rs_1m_prev,
            "rs_spy_1m_change": (
                rs_1m - rs_1m_prev if rs_1m is not None and rs_1m_prev is not None else None
            ),
            "highlight": rank_change is not None and abs(rank_change) >= 3,
        }
        rows.append(rec)
        if direction:
            stage_changes.append(
                {
                    "symbol": row["symbol"],
                    "theme": row["theme"],
                    "from": stage_prev,
                    "to": row["stage"],
                    "direction": direction,
                }
            )
    spy_1d = None
    spy_5d = None
    for row in today.get("benchmarks") or []:
        if row.get("symbol") == "SPY":
            spy_1d = row.get("ret_1d")
            spy_5d = row.get("ret_5d")
            break
    benchmarks: list[dict[str, Any]] = []
    for row in today.get("benchmarks") or []:
        ret = row.get("ret_1d")
        rs = None
        if ret is not None and spy_1d is not None:
            rs = ret - spy_1d
        benches_rs5 = None
        if row.get("ret_5d") is not None and spy_5d is not None:
            benches_rs5 = row.get("ret_5d") - spy_5d
        elif row.get("rs_spy_5d") is not None:
            benches_rs5 = row.get("rs_spy_5d")
        benchmarks.append(
            {
                "symbol": row["symbol"],
                "theme": row.get("theme"),
                "stage": row.get("stage"),
                "sub_stage": row.get("sub_stage"),
                "stage_weeks": row.get("stage_weeks"),
                "ret_1d": ret,
                "ret_5d": row.get("ret_5d"),
                "ret_1m": row.get("ret_1m"),
                "rs_spy_1d": rs,
                "rs_spy_5d": benches_rs5,
                "is_benchmark": True,
            }
        )

    return {
        "as_of": as_of.isoformat(),
        "versus": versus_date.isoformat() if versus_date else None,
        "versus_label": versus_label,
        "rank_by": RANK_BY,
        "prior_backfill": bool(prior and prior.get("backfill")),
        "stage_changes": stage_changes,
        "rows": rows,
        "benchmarks": benchmarks,
    }
