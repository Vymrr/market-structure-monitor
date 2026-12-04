"""Mobile charts for Grok Bot Android chat (~400 px bubble width, 4:5)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.font_manager import FontProperties, fontManager

from .stages import format_stage_phrase, format_stage_pill
from .config import (
    CHART_DPI,
    CHART_H_IN,
    CHART_W_IN,
    RETURNS_PER_PAGE,
    STAGE_PANELS_PER_PAGE,
)
from .stages import ThemeSnapshot, weekly_plot_series

BG = "#0B0D11"
PANEL = "#14181F"
INK = "#FFFFFF"
MUTED = "#D0D5DC"
DIM = "#C8CED6"
ZERO = "#E8EDF2"
GREEN = "#3DD68C"
RED = "#FF5D6C"
GOLD = "#FFD24A"
AMBER = "#F0B429"
BLUE = "#6CB6FF"
GREY = "#D5DBE2"
PRICE = "#FFFFFF"
SMA = "#FFD24A"
BAR_POS = GREEN
BAR_NEG = RED

STAGE_STYLE = {
    "Stage 2": {"fg": "#083322", "bg": GREEN, "edge": GREEN, "tag": "S2", "label": "Stage 2"},
    "Stage 2 attempt (unconfirmed)": {
        "fg": "#062636",
        "bg": BLUE,
        "edge": BLUE,
        "tag": "S2?",
        "label": "Stage 2 attempt",
    },
    "Stage 3": {"fg": "#2A2100", "bg": AMBER, "edge": AMBER, "tag": "S3", "label": "Stage 3"},
    "Stage 4": {"fg": "#3A0B0B", "bg": RED, "edge": RED, "tag": "S4", "label": "Stage 4"},
    "Stage 4 (early)": {"fg": "#3A0B0B", "bg": RED, "edge": RED, "tag": "S4", "label": "Stage 4"},
    "Stage 1": {"fg": "#101318", "bg": GREY, "edge": GREY, "tag": "S1", "label": "Stage 1"},
    "Unclassified": {"fg": "#101318", "bg": GREY, "edge": GREY, "tag": "?", "label": "Unclassified"},
}

STAGE_BANDS: list[tuple[str, ...]] = [
    ("Stage 2", "Stage 2 attempt (unconfirmed)"),
    ("Stage 3", "Stage 1"),
    ("Stage 4 (early)",),
    ("Stage 4",),
]
STAGE_SORT = {
    "Stage 2": 0,
    "Stage 2 attempt (unconfirmed)": 1,
    "Stage 3": 2,
    "Stage 1": 3,
    "Stage 4 (early)": 4,
    "Stage 4": 5,
}

# Point sizes on a 5.4 in, 200 dpi canvas (1080 px wide).
# px = pt * 200 / 72.  18 pt = 50 px (1/22 of width).  33 pt = 92 px (~1/12).
PT_TITLE = 33
PT_MIN = 18
PT_LABEL = 18
PT_VALUE = 20

_FONT_DIR = Path("/tmp/theme-stages-fonts")
_PKG_FONTS = Path(__file__).resolve().parent / "fonts"
_INTER_CANDIDATES = [
    _PKG_FONTS / "Inter-VariableFont_opsz,wght.ttf",
    Path("/usr/share/fonts/truetype/sand-box/google/Inter/Inter-VariableFont_opsz,wght.ttf"),
    Path("/usr/share/fonts/truetype/inter/Inter-VariableFont_opsz,wght.ttf"),
]
_MONO_CANDIDATES = [
    _PKG_FONTS / "IBMPlexMono-Bold.ttf",
    Path("/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-Bold.ttf"),
    Path("/usr/share/fonts/truetype/ibm-plex/IBMPlexMono-Bold.ttf"),
]
_FP: dict[str, FontProperties] = {}
_MONO: FontProperties | None = None


def _first_existing(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def _ensure_fonts() -> None:
    global _MONO
    if _FP:
        return
    inter_src = _first_existing(_INTER_CANDIDATES)
    if inter_src is not None:
        from fontTools.ttLib import TTFont
        from fontTools.varLib.instancer import instantiateVariableFont

        _FONT_DIR.mkdir(parents=True, exist_ok=True)
        weights = {"regular": 400, "medium": 500, "semibold": 600, "bold": 700}
        for name, wght in weights.items():
            dest = _FONT_DIR / f"Inter-{name}.ttf"
            if not dest.exists() or dest.stat().st_size < 1000:
                inst = instantiateVariableFont(
                    TTFont(str(inter_src)), {"wght": wght, "opsz": 18}, updateFontNames=True
                )
                inst.save(str(dest))
            fontManager.addfont(str(dest))
            _FP[name] = FontProperties(fname=str(dest))
    else:
        # Last-resort fallback so a missing font never crashes a publish job.
        for name, weight in {
            "regular": "normal",
            "medium": "medium",
            "semibold": "semibold",
            "bold": "bold",
        }.items():
            _FP[name] = FontProperties(family="DejaVu Sans", weight=weight)

    mono = _first_existing(_MONO_CANDIDATES)
    _MONO = FontProperties(fname=str(mono)) if mono is not None else _FP["bold"]


def _fp(weight: str = "bold", size: float | None = None) -> FontProperties:
    _ensure_fonts()
    base = _FP[weight]
    return FontProperties(fname=base.get_file(), size=size or PT_MIN)


def _mono(size: float) -> FontProperties:
    _ensure_fonts()
    assert _MONO is not None
    return FontProperties(fname=_MONO.get_file(), size=size)


def _setup_style() -> None:
    _ensure_fonts()
    plt.rcParams.update(
        {
            "font.family": "Inter",
            "font.size": PT_MIN,
            "text.color": INK,
            "axes.facecolor": PANEL,
            "axes.edgecolor": "#2A313C",
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "figure.facecolor": BG,
            "savefig.facecolor": BG,
            "savefig.edgecolor": BG,
            "axes.unicode_minus": False,
        }
    )


def _new_fig():
    _setup_style()
    return plt.figure(figsize=(CHART_W_IN, CHART_H_IN), dpi=CHART_DPI)


def _stage_style(stage: str) -> dict:
    return STAGE_STYLE.get(stage, STAGE_STYLE["Unclassified"])


def _fmt_date(d: date) -> str:
    return d.strftime("%-d %b %Y")


def _signed(value: float, digits: int = 1) -> str:
    return f"{value:+.{digits}f}%"


def _header(fig, title: str, subtitle: str) -> None:
    fig.text(0.06, 0.96, title, fontproperties=_fp("bold", PT_TITLE), color=INK, va="top", ha="left")
    fig.text(0.06, 0.875, subtitle, fontproperties=_fp("bold", PT_MIN), color=MUTED, va="top", ha="left")


def _footer(fig) -> None:
    fig.text(
        0.06,
        0.035,
        "Research only. Not advice.",
        fontproperties=_fp("bold", PT_MIN),
        color=MUTED,
        va="bottom",
        ha="left",
    )




def _stage_badge_text(snap) -> str:
    sub = getattr(snap, "sub_stage", None)
    if sub:
        return format_stage_pill(snap.stage, sub)
    st = STAGE_STYLE.get(snap.stage)
    return st["tag"] if st else (snap.stage_short or "?")


def _stage_caption_prefix(snap) -> str:
    sub = getattr(snap, "sub_stage", None)
    weeks = getattr(snap, "stage_weeks", None)
    if sub:
        return format_stage_phrase(snap.stage, sub, weeks) + ". "
    return ""

def _badge(fig, x, y, text, fg, bg, fontsize=PT_MIN, ha="center") -> None:
    fig.text(
        x,
        y,
        f"  {text}  ",
        fontproperties=_fp("bold", fontsize),
        color=fg,
        va="center",
        ha=ha,
        bbox=dict(
            boxstyle="round,pad=0.18,rounding_size=0.4",
            facecolor=bg,
            edgecolor=bg,
            linewidth=0,
        ),
        zorder=5,
    )


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=CHART_DPI, pad_inches=0)
    plt.close(fig)


def sort_themes_for_pages(themes: list[ThemeSnapshot]) -> list[ThemeSnapshot]:
    return sorted(themes, key=lambda t: (STAGE_SORT.get(t.stage, 9), -t.ret_1m, t.symbol))


def sort_by_return(themes: list[ThemeSnapshot]) -> list[ThemeSnapshot]:
    return sorted(themes, key=lambda t: (-t.ret_1m, t.symbol))


def _chunks(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def stage_pages(themes: list[ThemeSnapshot]) -> list[tuple[str, list[ThemeSnapshot]]]:
    band_titles = {
        ("Stage 2", "Stage 2 attempt (unconfirmed)"): "Stage 2 and attempts",
        ("Stage 3", "Stage 1"): "Stage 3 and Stage 1",
        ("Stage 4 (early)",): "Stage 4",
        ("Stage 4",): "Stage 4",
    }
    pages: list[tuple[str, list[ThemeSnapshot]]] = []
    remaining = list(themes)
    for band in STAGE_BANDS:
        members = [t for t in sort_themes_for_pages(remaining) if t.stage in band]
        title = band_titles.get(band, "Themes")
        parts = _chunks(members, STAGE_PANELS_PER_PAGE)
        for i, chunk in enumerate(parts, start=1):
            label = title
            if len(parts) > 1:
                label = f"{title}  ·  {i} of {len(parts)}"
            pages.append((label, chunk))
        remaining = [t for t in remaining if t.stage not in band]
    if remaining:
        for chunk in _chunks(sort_themes_for_pages(remaining), STAGE_PANELS_PER_PAGE):
            pages.append(("Other", chunk))
    return pages


def _clear_numbered(out_dir: Path, prefix: str) -> None:
    for stale in out_dir.glob(f"{prefix}_*.png"):
        stale.unlink()
    # Legacy single-file names from earlier versions.
    for name in ("returns.png", "stages_grid.png"):
        old = out_dir / name
        if old.exists():
            old.unlink()


def draw_return_pages(
    themes: list[ThemeSnapshot], benchmarks: list[ThemeSnapshot], as_of: date, out_dir: Path
) -> list[Path]:
    _clear_numbered(out_dir, "returns")
    ranked = sort_by_return(themes)
    chunks = _chunks(ranked, RETURNS_PER_PAGE)
    paths: list[Path] = []
    n_pages = len(chunks)
    for i, chunk in enumerate(chunks, start=1):
        path = out_dir / f"returns_{i}.png"
        _draw_returns_page(chunk, as_of, path, page=i, pages=n_pages, last=(i == n_pages), benchmarks=benchmarks)
        paths.append(path)
    return paths


def _draw_returns_page(
    chunk: list[ThemeSnapshot],
    as_of: date,
    path: Path,
    page: int,
    pages: int,
    last: bool,
    benchmarks: list[ThemeSnapshot],
) -> None:
    fig = _new_fig()
    n = len(chunk)
    # Each theme is a block: name + badge above, bar + values below.
    top = 0.82
    bottom = 0.15 if last and benchmarks else 0.12
    slot = (top - bottom) / n
    title_h = 0.055
    for i, snap in enumerate(chunk):  # i=0 at the top (best of this page)
        y_top = top - i * slot
        y_bar = y_top - slot + 0.012
        bar_h = slot - title_h - 0.018
        ax = fig.add_axes([0.08, y_bar, 0.54, bar_h])
        ax.set_facecolor(BG)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)
        ax.grid(False)
        ax.axvline(0, color=ZERO, lw=3.0, zorder=1)
        color = BAR_POS if snap.ret_1m >= 0 else BAR_NEG
        ax.barh(0, snap.ret_1m, height=0.72, color=color, linewidth=0, zorder=2)
        xs = [s.ret_1m for s in chunk]
        lo, hi = min(xs + [0]), max(xs + [0])
        span = max(hi - lo, 1)
        ax.set_xlim(lo - 0.06 * span, hi + 0.06 * span)
        ax.set_ylim(-0.6, 0.6)

        st = _stage_style(snap.stage)
        name_y = y_top - 0.012
        fig.text(
            0.06,
            name_y,
            f"{snap.theme}  {snap.symbol}",
            fontproperties=_fp("bold", PT_LABEL),
            color=INK,
            va="top",
            ha="left",
            zorder=4,
        )
        # Badge at the right of the name row, clear of the value column.
        _badge(fig, 0.94, name_y - 0.016, _stage_badge_text(snap), st["fg"], st["bg"], fontsize=PT_MIN, ha="right")
        val_color = BAR_POS if snap.ret_1m >= 0 else BAR_NEG
        val_y = y_bar + bar_h * 0.55
        fig.text(
            0.66,
            val_y + 0.018,
            _signed(snap.ret_1m),
            fontproperties=_fp("bold", PT_VALUE),
            color=val_color,
            va="center",
            ha="left",
            zorder=4,
        )
        fig.text(
            0.66,
            val_y - 0.022,
            f"5d {_signed(snap.ret_5d)}",
            fontproperties=_fp("bold", PT_MIN),
            color=MUTED,
            va="center",
            ha="left",
            zorder=4,
        )

    sub = f"{_fmt_date(as_of)} close  ·  1-month  ·  {page} of {pages}"
    _header(fig, "Theme returns", sub)
    if last and benchmarks:
        bits = "   ".join(f"{b.symbol} {_signed(b.ret_1m)}" for b in benchmarks)
        fig.text(
            0.06,
            0.095,
            f"Benchmarks  {bits}",
            fontproperties=_fp("bold", PT_MIN),
            color=MUTED,
            va="center",
            ha="left",
        )
    _footer(fig)
    _save(fig, path)


def draw_stage_pages(
    themes: list[ThemeSnapshot], series_map: dict, as_of: date, out_dir: Path
) -> list[Path]:
    pages = stage_pages(themes)
    n_pages = len(pages)
    paths: list[Path] = []
    _clear_numbered(out_dir, "stages")
    for i, (band_title, chunk) in enumerate(pages, start=1):
        path = out_dir / f"stages_{i}.png"
        _draw_stage_page(chunk, series_map, as_of, path, page=i, pages=n_pages, band_title=band_title)
        paths.append(path)
    return paths


def _date_label(dt) -> str:
    return dt.strftime("%b %Y")


def _column_slots(n: int, top: float = 0.80, bottom: float = 0.11, title_h: float = 0.175, gap: float = 0.04):
    usable = top - bottom
    panel_h = (usable - n * title_h - max(0, n - 1) * gap) / n
    slots = []
    y = top
    for _ in range(n):
        title_top = y
        title_bottom = y - title_h
        panel_bottom = title_bottom - panel_h
        slots.append((title_top, title_bottom, panel_bottom, panel_h))
        y = panel_bottom - gap
    return slots


def _draw_stage_page(
    chunk: list[ThemeSnapshot],
    series_map: dict,
    as_of: date,
    path: Path,
    page: int,
    pages: int,
    band_title: str,
) -> None:
    fig = _new_fig()
    n = len(chunk)
    left, width = 0.10, 0.84
    slots = _column_slots(n)
    for snap, (title_top, title_bottom, panel_bottom, panel_h) in zip(chunk, slots):
        ax = fig.add_axes([left, panel_bottom, width, panel_h])
        st = _stage_style(snap.stage)
        ax.set_facecolor(st["bg"] if False else PANEL)
        # Tint the panel lightly with the stage colour, keep the line high-contrast.
        ax.set_facecolor("#14181F")
        for name, spine in ax.spines.items():
            if name == "left":
                spine.set_color(st["bg"])
                spine.set_linewidth(6.0)
            else:
                spine.set_visible(False)
        dates, closes, smas = weekly_plot_series(series_map[snap.symbol], 52)
        ax.plot(dates, closes, color=PRICE, lw=4.5, solid_capstyle="round", zorder=3)
        sma_x = [d for d, s in zip(dates, smas) if s is not None]
        sma_y = [s for s in smas if s is not None]
        ax.plot(sma_x, sma_y, color=SMA, lw=4.0, solid_capstyle="round", zorder=2)
        ax.grid(False)
        ax.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)

        # PT_TITLE is 33pt (0.46in); the old 0.058 fig-frac offset was only
        # 0.39in, so the theme name sat on top of the ticker.
        title_h = (PT_TITLE / 72.0) / CHART_H_IN
        theme_y = title_top - title_h - 0.012
        fig.text(
            0.06,
            title_top - 0.002,
            snap.symbol,
            fontproperties=_fp("bold", PT_TITLE),
            color=INK,
            ha="left",
            va="top",
            clip_on=False,
        )
        _badge(
            fig,
            0.94,
            title_top - 0.028,
            _stage_badge_text(snap),
            st["fg"],
            st["bg"],
            fontsize=PT_MIN,
            ha="right",
        )
        fig.text(
            0.06,
            theme_y,
            snap.theme,
            fontproperties=_fp("bold", PT_MIN),
            color=INK,
            ha="left",
            va="top",
            clip_on=False,
        )
        cap = f"{_stage_caption_prefix(snap)}Close {snap.weekly_close:.2f} vs 30-week avg {snap.sma_30w:.2f}"
        fig.text(
            0.06,
            title_bottom + 0.004,
            cap,
            fontproperties=_fp("bold", PT_MIN),
            color=st["bg"],
            ha="left",
            va="bottom",
            clip_on=False,
        )

    _header(fig, f"Weekly  ·  {page} of {pages}", f"{_fmt_date(as_of)} close  ·  {band_title}")
    _footer(fig)
    _save(fig, path)


def draw_leaders(themes: list[ThemeSnapshot], series_map: dict, as_of: date, path: Path) -> None:
    leaders = [
        t
        for t in sort_themes_for_pages(themes)
        if t.stage in {"Stage 2", "Stage 2 attempt (unconfirmed)"}
    ]
    if not leaders:
        if path.exists():
            path.unlink()
        return
    fig = _new_fig()
    ax = fig.add_axes([0.10, 0.16, 0.72, 0.56])
    ax.set_facecolor(PANEL)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.grid(False)
    ax.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)
    ax.axhline(100, color=ZERO, lw=2.2, zorder=1)

    palette = {
        "Stage 2": [GREEN, BLUE, INK],
        "Stage 2 attempt (unconfirmed)": [BLUE],
    }
    used = {"Stage 2": 0, "Stage 2 attempt (unconfirmed)": 0}
    first_dates = []
    last_dates = []
    for snap in leaders:
        dates, closes, _smas = weekly_plot_series(series_map[snap.symbol], 52)
        if not closes:
            continue
        indexed = [c / closes[0] * 100.0 for c in closes]
        bucket = palette.get(snap.stage, [INK])
        idx = used.get(snap.stage, 0)
        color = bucket[idx % len(bucket)]
        used[snap.stage] = idx + 1
        ls = "-" if snap.stage == "Stage 2" else (0, (6, 4))
        ax.plot(dates, indexed, color=color, lw=4.5, ls=ls, solid_capstyle="round", label=f"{snap.symbol}  {snap.stage_short}")
        ax.annotate(
            snap.symbol,
            xy=(dates[-1], indexed[-1]),
            xytext=(10, 0),
            textcoords="offset points",
            color=color,
            fontproperties=_fp("bold", PT_LABEL),
            va="center",
            ha="left",
        )
        first_dates.append(dates[0])
        last_dates.append(dates[-1])

    if first_dates:
        last_num = max(mdates.date2num(d) for d in last_dates)
        ax.set_xlim(ax.get_xlim()[0], last_num + 18)
        window = f"{_date_label(min(first_dates))}–{_date_label(max(last_dates))}"
    else:
        window = "weekly, indexed to 100"

    names = ", ".join(s.symbol for s in leaders)
    _header(fig, "Stage 2 leaders", f"{_fmt_date(as_of)} close  ·  {names}")
    fig.text(
        0.06,
        0.80,
        "Weekly closes indexed to 100",
        fontproperties=_fp("bold", PT_MIN),
        color=MUTED,
        ha="left",
        va="top",
    )
    _footer(fig)
    _save(fig, path)


def _tone(value: float | None) -> str:
    if value is None or value == 0:
        return MUTED
    return GREEN if value > 0 else RED


def _signed_or_dash(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return _signed(value, digits)


def _short_date(iso: str | None) -> str:
    if not iso:
        return "—"
    year, month, day = (int(p) for p in iso.split("-"))
    return date(year, month, day).strftime("%-d %b")


def draw_rotation(comparison: dict, path: Path, title: str = "Rotation") -> None:
    """Large-text mobile rotation list vs a prior session (or last week).

    Positions are in inches from the top so a tall canvas does not collide
    with the usual 4:5 header/footer fractions.
    """
    try:
        from .rotation import short_stage
    except ImportError:
        from rotation import short_stage

    rows = list(comparison.get("rows") or [])
    changes = list(comparison.get("stage_changes") or [])
    top_pad = 0.22
    header_in = 1.20
    banner_in = 0.70
    row_in = 1.62
    footer_in = 0.58
    height_in = top_pad + header_in + banner_in * len(changes) + row_in * max(len(rows), 1) + footer_in

    _setup_style()
    fig = plt.figure(figsize=(CHART_W_IN, height_in), dpi=CHART_DPI)
    fig.patch.set_facecolor(BG)

    def y_of(offset_in: float) -> float:
        return 1.0 - offset_in / height_in

    def h_frac(inches: float) -> float:
        return inches / height_in

    as_of = comparison.get("as_of")
    versus = comparison.get("versus")
    versus_label = comparison.get("versus_label") or "previous session"
    try:
        as_of_date = date.fromisoformat(as_of) if as_of else date.today()
        as_of_text = _fmt_date(as_of_date)
    except ValueError:
        as_of_text = as_of or ""
    if versus:
        subtitle = f"{as_of_text} close  ·  vs {_short_date(versus)}"
    else:
        subtitle = f"{as_of_text} close  ·  no prior session to compare"

    fig.text(0.06, y_of(top_pad + 0.08), title, fontproperties=_fp("bold", PT_TITLE), color=INK, va="top", ha="left")
    fig.text(0.06, y_of(top_pad + 0.62), subtitle, fontproperties=_fp("bold", PT_MIN), color=MUTED, va="top", ha="left")

    cursor = top_pad + header_in
    for change in changes:
        box_top = cursor + 0.08
        box_h = 0.54
        direction = change.get("direction")
        if direction == "up":
            fg, bg = "#083322", GREEN
        elif direction == "down":
            fg, bg = "#3A0B0B", RED
        else:
            fg, bg = "#2A2100", GOLD
        fig.patches.append(
            Rectangle(
                (0.05, y_of(box_top + box_h)),
                0.90,
                h_frac(box_h),
                transform=fig.transFigure,
                facecolor=bg,
                edgecolor="none",
                linewidth=0,
                zorder=1,
                clip_on=False,
            )
        )
        label = f"{change['symbol']}: {short_stage(change.get('from'))} → {short_stage(change.get('to'))}"
        fig.text(
            0.07,
            y_of(box_top + box_h / 2),
            label,
            fontproperties=_fp("bold", PT_MIN),
            color=fg,
            ha="left",
            va="center",
            zorder=2,
        )
        cursor += banner_in

    for rec in rows:
        top = cursor
        highlight = bool(rec.get("highlight"))
        if highlight:
            fig.patches.append(
                Rectangle(
                    (0.04, y_of(top + row_in - 0.08)),
                    0.92,
                    h_frac(row_in - 0.16),
                    transform=fig.transFigure,
                    facecolor="#2A2408",
                    edgecolor=GOLD,
                    linewidth=2.5,
                    zorder=0,
                    clip_on=False,
                )
            )

        # Theme sits on its own line under the ticker so long names
        # never collide with the stage badge.
        fig.text(
            0.06,
            y_of(top + 0.10),
            rec["symbol"],
            fontproperties=_fp("bold", PT_TITLE),
            color=INK,
            ha="left",
            va="top",
            zorder=2,
        )
        st = STAGE_STYLE.get(rec.get("stage") or "", STAGE_STYLE["Unclassified"])
        _badge(
            fig,
            0.94,
            y_of(top + 0.33),
            format_stage_pill(rec.get("stage") or "", rec.get("sub_stage")),
            st["fg"],
            st["bg"],
            fontsize=PT_MIN,
            ha="right",
        )
        fig.text(
            0.06,
            y_of(top + 0.68),
            rec.get("theme") or "",
            fontproperties=_fp("bold", PT_MIN),
            color=MUTED,
            ha="left",
            va="top",
            zorder=2,
        )

        rank = rec.get("rank")
        rank_prev = rec.get("rank_prev")
        change_n = rec.get("rank_change")
        rank_text = f"#{rank}" if rank is not None else "#—"
        if change_n is None:
            move_text = "new" if rank_prev is None else "—"
            move_color = MUTED
        elif change_n > 0:
            move_text = f"▲ {change_n}"
            move_color = GREEN
        elif change_n < 0:
            move_text = f"▼ {abs(change_n)}"
            move_color = RED
        else:
            move_text = "—"
            move_color = MUTED
        if rank_prev is not None and change_n not in (None, 0):
            move_text = f"{move_text}  (was #{rank_prev})"

        fig.text(
            0.06,
            y_of(top + 1.22),
            rank_text,
            fontproperties=_fp("bold", PT_VALUE + 6),
            color=INK,
            ha="left",
            va="center",
            zorder=2,
        )
        fig.text(
            0.20,
            y_of(top + 1.22),
            move_text,
            fontproperties=_fp("bold", PT_VALUE + (4 if highlight else 2)),
            color=move_color,
            ha="left",
            va="center",
            zorder=2,
        )

        ret = rec.get("ret_1d")
        rs = rec.get("rs_spy_1d")
        fig.text(
            0.06,
            y_of(top + 1.48),
            f"1d  {_signed_or_dash(ret)}",
            fontproperties=_fp("bold", PT_MIN),
            color=_tone(ret),
            ha="left",
            va="center",
            zorder=2,
        )
        fig.text(
            0.48,
            y_of(top + 1.48),
            f"RS vs SPY  {_signed_or_dash(rs)}",
            fontproperties=_fp("bold", PT_MIN),
            color=_tone(rs),
            ha="left",
            va="center",
            zorder=2,
        )
        cursor += row_in

    fig.text(
        0.06,
        y_of(height_in - 0.28),
        "Research only. Not advice.",
        fontproperties=_fp("bold", PT_MIN),
        color=MUTED,
        va="center",
        ha="left",
    )
    _save(fig, path)
