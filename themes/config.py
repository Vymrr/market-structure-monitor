"""Theme-ETF universe and stage-rule constants.

Add or remove funds by editing THEMES or BENCHMARKS. Benchmarks are
included in the summary and optional charts but are not ranked.
"""

from __future__ import annotations

# Theme funds, shown and ranked in the Saturday screen section.
THEMES: list[dict[str, str]] = [
    {"symbol": "CIBR", "theme": "Cybersecurity"},
    {"symbol": "XBI", "theme": "Biotech"},
    {"symbol": "GDX", "theme": "Gold miners"},
    {"symbol": "ITA", "theme": "Aerospace & defense"},
    {"symbol": "QTUM", "theme": "Quantum computing"},
    {"symbol": "UFO", "theme": "Space"},
    {"symbol": "URA", "theme": "Uranium"},
    {"symbol": "TAN", "theme": "Solar"},
    {"symbol": "SMH", "theme": "Semiconductors"},
    {"symbol": "GRID", "theme": "Grid infrastructure"},
    {"symbol": "LIT", "theme": "Lithium & batteries"},
    {"symbol": "AIQ", "theme": "AI & technology"},
    {"symbol": "IGV", "theme": "Software"},
    {"symbol": "BOTZ", "theme": "Robotics & automation"},
]

# Context only — not ranked with the theme list.
BENCHMARKS: list[dict[str, str]] = [
    {"symbol": "SPY", "theme": "S&P 500"},
    {"symbol": "QQQ", "theme": "Nasdaq 100"},
]

# 30-week simple moving average, standard Weinstein length.
SMA_WEEKS = 30

# Slope: compare the 30-week SMA now vs this many weeks ago.
SLOPE_LOOKBACK_WEEKS = 4

# SMA change within ± this percent is called flat.
SLOPE_FLAT_PCT = 0.5

# Prior regime (advance vs decline): SMA 4 weeks ago vs this many
# weeks before that, i.e. an 8-week window ending 4 weeks ago.
PRIOR_LOOKBACK_WEEKS = 12

# "Near the average" / "chopping around it" band, percent from SMA.
NEAR_BAND_PCT = 3.0

# Daily return windows (sessions, not calendar days).
RET_1M_SESSIONS = 21

# Sub-stage (early / mid / late) rule-of-thumb guides, not tested signals.
# Stage 2 / 4: weeks since the 30-week average turned up / down.
SUBSTAGE_EARLY_WEEKS = 10
SUBSTAGE_LATE_WEEKS = 30
SUBSTAGE_NEAR_PCT = 10.0
SUBSTAGE_EXTENDED_PCT = 25.0
# Flattening: 4-week SMA slope vs this longer window.
SUBSTAGE_SLOPE_LONG_WEEKS = 13
SUBSTAGE_FLAT_RATIO = 1.0 / 3.0
# Stage 1 / 3: weeks the average has been flat.
SUBSTAGE_BASE_EARLY_WEEKS = 8

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_RANGE = "2y"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

# Phone canvases for Grok Bot Android chat (~400 px bubble width).
# 4:5 portrait (1080 x 1350) so a tall image is not shrunk further in chat.
# 5.4 x 6.75 inches at 200 dpi = 1080 x 1350 final pixels.
# Type is sized off image width: titles ~1/12 (90 px), minimum ~1/22 (50 px).
CHART_W_IN = 5.4
CHART_H_IN = 6.75
CHART_DPI = 200
CHART_PIXEL_W = 1080
CHART_PIXEL_H = 1350
RETURNS_PER_PAGE = 5
STAGE_PANELS_PER_PAGE = 2
