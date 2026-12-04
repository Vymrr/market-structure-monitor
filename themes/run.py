#!/usr/bin/env python3
"""Theme-ETF stage tracker — one CLI entrypoint.

Usage:
    python -m themes --out web/themes/latest

Writes large-text PNGs (including rotation.png), summary.md, summary.json,
snapshots.json, weekly.json, rotation.json, manifest.json, and a history file for the close date.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import requests

from .charts import draw_leaders, draw_return_pages, draw_rotation, draw_stage_pages
from .config import BENCHMARKS, THEMES, USER_AGENT
from .data import FetchError, fetch_symbol
from .session import decide_run_mode, format_quote_stamp, write_gate_output
from .rotation import (
    compare_rotation,
    history_record,
    previous_session,
    resolve_prior_record,
    save_history,
)
from .stages import ThemeSnapshot, format_stage_phrase, snapshot_for, weekly_plot_series

STAGE_ORDER = [
    "Stage 2",
    "Stage 2 attempt (unconfirmed)",
    "Stage 3",
    "Stage 1",
    "Stage 4 (early)",
    "Stage 4",
]


def _fmt_px(value: float) -> str:
    return f"{value:.2f}"


def _signed(value: float) -> str:
    return f"{value:+.1f}%"


def write_summary(
    path: Path,
    as_of: date,
    themes: list[ThemeSnapshot],
    benchmarks: list[ThemeSnapshot],
) -> None:
    lines: list[str] = []
    lines.append("# Theme ETF stages")
    lines.append("")
    lines.append(
        f"As of {as_of.strftime('%-d %B %Y')} close (US session). "
        "Source: Yahoo Finance, raw (unadjusted) closes. "
        "30-week simple moving average; slope compared with four weeks earlier "
        "(flat = within ±0.5%). Research context only — not a buy gate."
    )
    lines.append("")

    ranked = sorted(themes, key=lambda t: (STAGE_ORDER.index(t.stage) if t.stage in STAGE_ORDER else 9, -t.ret_1m))
    roll = ", ".join(f"{t.symbol} {t.stage}" for t in ranked)
    lines.append(f"Themes: {roll}.")
    if benchmarks:
        lines.append(
            "Benchmarks (not ranked): "
            + "; ".join(f"{b.symbol} {b.stage}" for b in benchmarks)
            + "."
        )
    lines.append("")

    def block(snap: ThemeSnapshot) -> None:
        lines.append(f"**{snap.symbol} ({snap.theme}):** {format_stage_phrase(snap.stage, snap.sub_stage, snap.stage_weeks)}.")
        lines.append(
            f"Close {_fmt_px(snap.weekly_close)} vs 30-week average "
            f"{_fmt_px(snap.sma_30w)}, {snap.slope_label}. "
            f"1-day {_signed(snap.ret_1d)}, 5-day {_signed(snap.ret_5d)}, "
            f"1-month {_signed(snap.ret_1m)}."
        )
        if snap.note:
            lines.append(snap.note)
        lines.append("")

    lines.append("## Themes")
    lines.append("")
    for snap in ranked:
        block(snap)

    if benchmarks:
        lines.append("## Benchmarks")
        lines.append("")
        for snap in benchmarks:
            block(snap)

    lines.append("Research only. Not advice.")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _group_rows(snaps: list[ThemeSnapshot]) -> list[dict]:
    groups: list[dict] = []
    for label in STAGE_ORDER:
        members = [t for t in snaps if t.stage == label]
        members.sort(key=lambda t: -t.ret_1m)
        if not members:
            continue
        groups.append(
            {
                "stage": label,
                "symbols": [
                    {
                        "symbol": t.symbol,
                        "theme": t.theme,
                        "sub_stage": t.sub_stage,
                        "stage_weeks": t.stage_weeks,
                        "ret_5d": t.ret_5d,
                        "ret_1m": t.ret_1m,
                    }
                    for t in members
                ],
            }
        )
    leftover = [t for t in snaps if t.stage not in STAGE_ORDER]
    if leftover:
        groups.append(
            {
                "stage": "Other",
                "symbols": [
                    {
                        "symbol": t.symbol,
                        "theme": t.theme,
                        "sub_stage": t.sub_stage,
                        "stage_weeks": t.stage_weeks,
                        "ret_5d": t.ret_5d,
                        "ret_1m": t.ret_1m,
                    }
                    for t in leftover
                ],
            }
        )
    return groups


def write_summary_json(
    path: Path,
    as_of: date,
    themes: list[ThemeSnapshot],
    benchmarks: list[ThemeSnapshot],
    stamp: dict | None = None,
) -> dict:
    payload = {
        "as_of": as_of.isoformat(),
        "source": "Yahoo Finance chart API, raw closes",
        "groups": _group_rows(themes),
        "benchmarks": [
            {"symbol": b.symbol, "theme": b.theme, "stage": b.stage, "ret_5d": b.ret_5d, "ret_1m": b.ret_1m}
            for b in benchmarks
        ],
        "disclaimer": "Research only. Not advice.",
    }
    if stamp:
        payload.update(stamp)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload



def write_weekly_series(
    path: Path,
    as_of: date,
    snaps: list[ThemeSnapshot],
    series_map: dict,
    lookback_weeks: int = 52,
    stamp: dict | None = None,
) -> None:
    """Last year of weekly closes and 30-week SMAs, for the native page charts."""
    series = []
    for snap in snaps:
        raw = series_map.get(snap.symbol)
        if raw is None:
            continue
        dates, closes, smas = weekly_plot_series(raw, lookback_weeks)
        series.append(
            {
                "symbol": snap.symbol,
                "theme": snap.theme,
                "stage": snap.stage,
                "sub_stage": snap.sub_stage,
                "stage_weeks": snap.stage_weeks,
                "close": snap.weekly_close,
                "sma_30w": snap.sma_30w,
                "ret_1m": snap.ret_1m,
                "is_benchmark": bool(snap.is_benchmark),
                "dates": [d.isoformat()[:10] if hasattr(d, "isoformat") else str(d) for d in dates],
                "closes": [round(float(c), 4) for c in closes],
                "sma": [None if s is None else round(float(s), 4) for s in smas],
            }
        )
    payload = {
        "as_of": as_of.isoformat(),
        "source": "Yahoo Finance chart API, raw closes",
        "lookback_weeks": lookback_weeks,
        "series": series,
    }
    if stamp:
        payload.update(stamp)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_manifest(
    path: Path,
    as_of: date,
    return_paths: list[Path],
    stage_paths: list[Path],
    leaders_path: Path,
    rotation_path: Path | None = None,
    stamp: dict | None = None,
) -> dict:
    images: list[dict] = []
    if rotation_path is not None and rotation_path.exists():
        images.append({"file": rotation_path.name, "kind": "rotation", "title": "Rotation vs previous session"})
    for i, p in enumerate(return_paths, start=1):
        images.append({"file": p.name, "kind": "returns", "title": f"Returns {i}"})
    for i, p in enumerate(stage_paths, start=1):
        images.append({"file": p.name, "kind": "stages", "title": f"Weekly stages {i}"})
    if leaders_path.exists():
        images.append({"file": leaders_path.name, "kind": "leaders", "title": "Stage 2 leaders"})
    payload = {
        "as_of": as_of.isoformat(),
        "source": "Yahoo Finance chart API, raw closes",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "images": images,
    }
    if stamp:
        payload.update(stamp)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload



def attach_stamp(payload: dict, *, intraday: bool, quote_time) -> dict:
    payload["intraday"] = bool(intraday)
    if quote_time is not None:
        payload.update(format_quote_stamp(quote_time))
    return payload


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Theme-ETF Weinstein stage tracker")
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output directory (for example web/themes/latest)",
    )
    p.add_argument(
        "--history-dir",
        type=Path,
        default=None,
        help="Directory for per-day history JSON (default: <out>/../history if out ends in latest, else <out>/history)",
    )
    p.add_argument(
        "--intraday",
        action="store_true",
        help="Use the latest live price for 1d/rank/RS and do not write a history file",
    )
    p.add_argument(
        "--session-gate",
        action="store_true",
        help="Print GitHub Actions outputs for skip/mode and exit (no fetch)",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.session_gate:
        import os
        event = os.environ.get("THEMES_EVENT") or os.environ.get("GITHUB_EVENT_NAME") or ""
        cron = os.environ.get("THEMES_CRON") or ""
        mode, reason = decide_run_mode(event, cron)
        write_gate_output(mode, reason)
        return 0
    if args.out is None:
        print("error: --out is required unless --session-gate is set", file=sys.stderr)
        return 2
    t0 = time.time()
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "en-US,en;q=0.9",
        }
    )

    universe = [(row, False) for row in THEMES] + [(row, True) for row in BENCHMARKS]
    series_map: dict = {}
    snaps: list[ThemeSnapshot] = []
    errors: list[str] = []

    for row, is_bench in universe:
        symbol = row["symbol"]
        try:
            series = fetch_symbol(symbol, session, include_in_progress=args.intraday)
            series_map[symbol] = series
            snaps.append(snapshot_for(symbol, row["theme"], is_bench, series))
        except (FetchError, ValueError, KeyError) as exc:
            errors.append(f"{symbol}: {exc}")
            print(f"WARN {symbol}: {exc}", file=sys.stderr)

    if not snaps:
        print("No symbols succeeded.", file=sys.stderr)
        for e in errors:
            print(e, file=sys.stderr)
        return 1

    as_of_dates = {s.as_of for s in snaps}
    if len(as_of_dates) > 1:
        print(f"WARN mixed as-of dates: {sorted(as_of_dates)}", file=sys.stderr)
    as_of = max(s.as_of for s in snaps)

    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    # Drop stale charts from a previous universe or page count.
    for old in out_dir.glob("*.png"):
        old.unlink()

    themes = [s for s in snaps if not s.is_benchmark]
    benches = [s for s in snaps if s.is_benchmark]

    if args.history_dir is not None:
        history_dir = args.history_dir
    elif out_dir.name == "latest":
        history_dir = out_dir.parent / "history"
    else:
        history_dir = out_dir / "history"

    today_record = history_record(as_of, snaps, backfill=False)
    if args.intraday:
        print(f"Intraday run: not writing history for {as_of.isoformat()} (close-to-close is reserved for the post-close job)")
    else:
        save_history(history_dir, today_record)

    prev_date = previous_session(as_of, series_map)
    prev_record, prev_backfill = resolve_prior_record(prev_date, history_dir, universe, series_map)
    day_cmp = compare_rotation(as_of, today_record, prev_record, prev_date, "previous session")
    if prev_backfill:
        print(f"Backfilled history for {prev_date.isoformat()} from price history")

    quote_times = [series.get("quote_time") for series in series_map.values() if series.get("quote_time")]
    quote_time = max(quote_times) if quote_times else datetime.now(timezone.utc)
    attach_stamp(day_cmp, intraday=args.intraday, quote_time=quote_time)

    leaders_path = out_dir / "leaders.png"
    rotation_path = out_dir / "rotation.png"
    rotation_json_path = out_dir / "rotation.json"
    summary_path = out_dir / "summary.md"
    summary_json_path = out_dir / "summary.json"
    json_path = out_dir / "snapshots.json"
    manifest_path = out_dir / "manifest.json"

    draw_rotation(day_cmp, rotation_path, title="Rotation")
    rotation_json_path.write_text(json.dumps(day_cmp, indent=2), encoding="utf-8")
    return_paths = draw_return_pages(themes, benches, as_of, out_dir)
    stage_paths = draw_stage_pages(themes, series_map, as_of, out_dir)
    draw_leaders(themes, series_map, as_of, leaders_path)
    stamp = attach_stamp({}, intraday=args.intraday, quote_time=quote_time)
    write_summary(summary_path, as_of, themes, benches)
    write_summary_json(summary_json_path, as_of, themes, benches, stamp=stamp)
    weekly_path = out_dir / "weekly.json"
    write_weekly_series(weekly_path, as_of, themes + benches, series_map, stamp=stamp)

    payload = attach_stamp(
        {
            "as_of": as_of.isoformat(),
            "source": "Yahoo Finance chart API, raw closes",
            "themes": [s.as_plain() for s in themes],
            "benchmarks": [s.as_plain() for s in benches],
            "errors": errors,
        },
        intraday=args.intraday,
        quote_time=quote_time,
    )
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_manifest(manifest_path, as_of, return_paths, stage_paths, leaders_path, rotation_path, stamp=stamp)

    elapsed = time.time() - t0
    label = "intraday" if args.intraday else "close"
    print(f"As of {as_of.isoformat()} ({label}) {day_cmp.get('quote_time_et', '')} / {day_cmp.get('quote_time_sgt', '')}")
    for s in themes:
        print(
            f"  {s.symbol:5} {format_stage_phrase(s.stage, s.sub_stage, s.stage_weeks):<36} {_fmt_px(s.weekly_close):>8} vs "
            f"{_fmt_px(s.sma_30w):<8} {s.slope_label:<7}  "
            f"5d {_signed(s.ret_5d):>7}  1m {_signed(s.ret_1m):>7}"
        )
    print("Benchmarks:")
    for s in benches:
        print(
            f"  {s.symbol:5} {format_stage_phrase(s.stage, s.sub_stage, s.stage_weeks):<36} {_fmt_px(s.weekly_close):>8} vs "
            f"{_fmt_px(s.sma_30w):<8} {s.slope_label:<7}  "
            f"5d {_signed(s.ret_5d):>7}  1m {_signed(s.ret_1m):>7}"
        )
    print("Display order:")
    display = []
    if rotation_path.exists():
        display.append(rotation_path)
    display.extend(return_paths)
    display.extend(stage_paths)
    if leaders_path.exists():
        display.append(leaders_path)
    display.extend([summary_path, summary_json_path, weekly_path, rotation_json_path, manifest_path])
    for i, path in enumerate(display, start=1):
        print(f"  {i}. {path}")
    print(f"Runtime {elapsed:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
