"""Checks scheduled close publications without changing the manual workflow."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from .config import BENCHMARKS, THEMES
from .session import CLOSE, NY, is_trading_day

BASE = "https://vymrr.github.io/market-structure-monitor/"
BUNDLE = ("themes/latest/manifest.json", "themes/latest/summary.json")


def vcp_embedded(html):
    marker = "const D="
    if marker not in html:
        raise ValueError("VCP HTML lacks embedded data")
    return json.JSONDecoder().raw_decode(html.split(marker, 1)[1].lstrip())[0]


def inputs(read, day):
    radar = json.loads(read("radar.json"))
    vcp = json.loads(read("vcp.json"))
    html = vcp_embedded(read("vcp.html"))
    if radar.get("as_of") != day or not isinstance(radar.get("groups"), list):
        raise ValueError(f"Radar JSON is missing valid data for {day}")
    if vcp.get("meta", {}).get("as_of") != day or not isinstance(vcp.get("setups"), list):
        raise ValueError(f"VCP JSON is missing valid data for {day}")
    if html != vcp:
        raise ValueError("VCP HTML data does not match VCP JSON")
    return radar, vcp


def check_output(read, day):
    docs = [json.loads(read(f)) for f in BUNDLE]
    stamps = set()
    for f, d in zip(BUNDLE, docs):
        if d.get("as_of") != day or d.get("intraday") is not False:
            raise ValueError(f"{f} is not marked as the {day} close")
        quote = datetime.fromisoformat(d["quote_time"].replace("Z", "+00:00"))
        if quote.tzinfo is None or quote.astimezone(NY).date().isoformat() != day:
            raise ValueError(f"{f} has the wrong quote date")
        stamps.add(quote)
    if len(stamps) != 1:
        raise ValueError("Themes manifest and summary have different quote times")


def check_render(read, day):
    check_output(read, day)
    snapshots = json.loads(read("themes/latest/snapshots.json"))
    themes, benchmarks = snapshots["themes"], snapshots["benchmarks"]
    if (snapshots.get("errors")
            or sorted(x["symbol"] for x in themes) != sorted(x["symbol"] for x in THEMES)
            or sorted(x["symbol"] for x in benchmarks) != sorted(x["symbol"] for x in BENCHMARKS)
            or any(x.get("as_of") != day for x in themes + benchmarks)):
        raise ValueError(f"Theme or benchmark bars are missing or stale for {day}")


def expected_latest_close(now):
    ny = now.astimezone(NY)
    d = ny.date()
    if ny.time() < CLOSE:
        d -= timedelta(days=1)
    while not is_trading_day(d):
        d -= timedelta(days=1)
    return d.isoformat()


def live_read(path):
    req = Request(f"{BASE}{path}?close_check={time.time_ns()}", headers={"Cache-Control": "no-cache"})
    with urlopen(req, timeout=6) as response:
        return response.read().decode("utf-8")


def already_live(read, day, expected_inputs):
    try:
        check_output(read, day)
        return inputs(read, day) == expected_inputs
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return False


def main():
    day = datetime.now(timezone.utc).astimezone(NY).date().isoformat()
    read = lambda name: (Path("web") / name).read_text(encoding="utf-8")
    try:
        if sys.argv[1:] == ["--check-render"]:
            check_render(read, expected_latest_close(datetime.now(timezone.utc)))
            return 0
        expected = inputs(read, day)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        print(f"Scheduled close publish blocked: {exc}", file=sys.stderr)
        return 1
    current = already_live(live_read, day, expected)
    print(f"Scheduled close preflight: as_of={day}, already_live={str(current).lower()}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write(f"already_live={str(current).lower()}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
