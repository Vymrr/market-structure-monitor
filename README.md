# Market Structure Monitor

A free US-market structure detector. It watches the major indexes, sector breadth, VIX term structure, credit, and swing highs/lows, then **alerts you only when the structure actually changes**.

You can run it three ways:

1. **Cloud dashboard** — [https://vymrr.github.io/market-structure-monitor/](https://vymrr.github.io/market-structure-monitor/) (GitHub Pages, PC can be off)
2. **Phone push** — free [ntfy](https://ntfy.sh) from GitHub Actions
3. **Windows dashboard** — `run.bat` on this PC if you want Scan now / Tailscale

No paid data feed. Prices come from Yahoo Finance.

This is a monitoring tool, not trading advice.

## What it detects

| Signal | Why it matters |
| --- | --- |
| **Regime** on SPY / QQQ / IWM / DIA | Price vs 50- and 200-day averages (bull, correction, recovery, bear) |
| **Daily & weekly swing structure** | Higher-highs / higher-lows vs lower-highs / lower-lows |
| **CHoCH** | Close through the last swing against the prevailing trend (change of character) |
| **50 / 200 DMA breaks, golden & death crosses** | Classic trend-structure events |
| **VIX level + VIX/VIX3M term structure** | Contango vs backwardation (stress) |
| **Sector breadth** | How many of the 11 S&P sector ETFs sit above their 50 DMA |
| **RSP vs SPY, IWM vs SPY** | Equal-weight and small-cap confirmation or divergence |
| **HYG 50 DMA** | High-yield credit as a risk-appetite proxy |
| **Opening-range break + VWAP** | Intraday structure during the cash session |

The first scan **seeds a baseline and stays quiet**. After that you only get a ping when something flips, plus one daily briefing.

## Cloud dashboard (no PC required)

The live page is **https://vymrr.github.io/market-structure-monitor/**

A second page, **[Theme stages](https://vymrr.github.io/market-structure-monitor/themes.html)**, shows Weinstein-style stages for a fixed list of theme ETFs (plus SPY and QQQ as unranked context) and a **Rotation** section that groups themes into *rotating in* and *rotating out* versus SPY (see below). Stages use the weekly 30-week simple moving average on raw closes. They are research context only, not a buy gate. Stage 2 and Stage 4 also show an early / mid / late label, and Stage 1 and Stage 3 show early or late only, as a rule-of-thumb guide for how far the stage has run — not a tested signal. Late Stage 1 can precede a breakout into Stage 2; late Stage 3 can warn of Stage 4. Stage 2 attempt has no sub-stage. Each official close is saved under `web/themes/history/YYYY-MM-DD.json`. If yesterday's file is missing, it is backfilled from price history so the first view already has a comparison.

GitHub Actions is asked to refresh the scanner every 5 minutes on weekday US hours. Theme stages are rebuilt after the US close (22:30 UTC, Monday–Friday; 6:30am SGT Tuesday–Saturday) and every 30 minutes during the US cash session (the mid-session job skips NYSE holidays and hours outside 9:30–16:00 ET, and it does not write that day's history file). Generated charts and history files are committed under `web/themes/latest/` and `web/themes/history/` after the post-close run so the existing scan deploy still publishes them. Mid-session deploys update Pages without a new commit. The themes job first restores the live `snapshot.json`, so it does not wipe the scanner snapshot. GitHub’s own scheduler is **best-effort** (often 20–60 minutes, sometimes longer). Use **Refresh** to reload the latest snapshot, or **New scan** → **Run workflow** for an on-demand update. The ntfy topic is not published. Anyone with the link can see the tape; that is the cost of a free host.

### Theme rotation score

Each theme's **strength** is its *5-day relative strength versus SPY*: the theme's 5-day return minus SPY's 5-day return, in percentage points. Mid-session runs recompute this from the latest live prices.

- **Rotating in** — 5-day RS is above +0.5 percentage points (the theme beat SPY over the last five sessions), strongest first.
- **Rotating out** — 5-day RS is below −0.5 percentage points (it lagged SPY), weakest first.
- **Neutral** — 5-day RS is inside ±0.5 percentage points; this group is collapsed.

A tag on each row compares that week with the past month: **Leading** beat SPY over both windows; **Improving** lagged over the month but is beating SPY this week; **Weakening** still leads the month but lagged this week; **Lagging** trailed SPY over both. A compact scatter under the lists plots 1-month RS (x) against 5-day RS (y), both versus SPY.

## Quick start (Windows)

```powershell
cd $env:USERPROFILE\market-structure-monitor
python -m msm serve
```

Or double-click `run.bat`.

Then open:

- Desktop: [http://127.0.0.1:8765](http://127.0.0.1:8765)
- Phone on the same Wi-Fi: `http://YOUR-PC-LAN-IP:8765` (printed in the terminal)

If the phone page does not load, allow TCP port **8765** inbound in Windows Firewall for private networks.

### Push alerts to your phone

1. Install [ntfy](https://ntfy.sh) (Android / iOS / Windows).
2. Start the dashboard once. The terminal and the web page show a topic like `msm-a1b2c3d4e5f6`.
3. In ntfy, subscribe to that topic.

Public ntfy topics are not secret. The random name is enough for personal use. For anything sensitive, run your own ntfy server or set Telegram / Discord in `config.json`.

### Keep scanning while the dashboard is closed

```powershell
powershell -ExecutionPolicy Bypass -File .\install-windows-task.ps1
```

That registers a per-user task named `MarketStructureMonitor` every 15 minutes.

One-shot scan:

```powershell
python -m msm scan
python -m msm scan --briefing
```

## Optional channels

Edit `config.json` or set environment variables:

| Config / env | Purpose |
| --- | --- |
| `alerts.telegram_bot_token` + `alerts.telegram_chat_id` | Telegram bot |
| `alerts.discord_webhook` | Discord channel |
| `alerts.min_severity` | `info`, `medium`, `high`, or `critical` (default `medium`) |
| `MSM_NTFY_TOPIC` | Override the local random topic |
| `MSM_PORT` / `MSM_BIND` | Dashboard bind address |

## Free cloud (GitHub Actions)

1. Create a GitHub repo and push this folder.
2. Settings → Secrets and variables → Actions, add `MSM_NTFY_TOPIC` (use the same topic you subscribed to).
3. Optional secrets: `MSM_TELEGRAM_BOT_TOKEN`, `MSM_TELEGRAM_CHAT_ID`, `MSM_DISCORD_WEBHOOK`.
4. The workflow `.github/workflows/scan.yml` is scheduled every 5 minutes on weekday US hours, but GitHub may delay it. You can also hit **Run workflow**.

GitHub’s cache holds the last snapshot so the cloud job still alerts on *changes*, not every tick.

## How to read the score

The 0–100 **structure score** is a weighted blend of SPY trend alignment, daily/weekly swing bias, sector breadth, small-cap and equal-weight confirmation, HYG, and VIX. It is a dashboard gauge, not a trade signal.

- **Constructive** (~70+): trend and internals mostly agree
- **Neutral** (~45–70): mixed or transitioning
- **Defensive** (<45): broken trend, weak breadth, or stress vol

## Project layout

```
msm/            detector, alerts, local web server
themes/         theme-ETF stage charts (python -m themes --out DIR)
web/            dashboard and Theme stages page
web/themes/     generated theme charts (latest) and per-day history
data/           local state (not for git)
config.json     symbols, scan interval, alert channels
run.bat         start dashboard
scan.bat        one scan
```

To rebuild the Theme stages charts locally:

```powershell
pip install matplotlib fonttools
python -m themes --out web/themes/latest --history-dir web/themes/history
```

## Future: Options page (not built yet)

A later Options page can sit on this site behind a **client-side password-encrypted page** (StatiCrypt-style): the published files stay scrambled until the password is entered in the browser. Do not publish options data, or add a login that leaves the data files readable, until that encryption is in place. This placeholder is documentation only.
