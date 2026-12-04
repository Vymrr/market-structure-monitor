const SUMMARY_URL = "themes/latest/summary.json";
const MANIFEST_URL = "themes/latest/manifest.json";
const ROTATION_URL = "themes/latest/rotation.json";
const SNAPSHOTS_URL = "themes/latest/snapshots.json";
const IMAGE_DIR = "themes/latest/";
const WEEKLY_URL = "themes/latest/weekly.json";

const STAGE_LABELS = {
  "Stage 2": "Stage 2",
  "Stage 2 attempt (unconfirmed)": "Stage 2 attempt",
  "Stage 3": "Stage 3",
  "Stage 1": "Stage 1",
  "Stage 4 (early)": "Early Stage 4",
  "Stage 4": "Stage 4",
};

const STAGE_TAGS = {
  "Stage 2": "S2",
  "Stage 2 attempt (unconfirmed)": "S2?",
  "Stage 3": "S3",
  "Stage 1": "S1",
  "Stage 4 (early)": "S4e",
  "Stage 4": "S4",
};

const STAGE_PILL_CLASS = {
  "Stage 2": "s2",
  "Stage 2 attempt (unconfirmed)": "s2a",
  "Stage 3": "s3",
  "Stage 1": "s1",
  "Stage 4 (early)": "s4e",
  "Stage 4": "s4",
};

const STAGE_SORT = {
  "Stage 2": 0,
  "Stage 2 attempt (unconfirmed)": 1,
  "Stage 3": 2,
  "Stage 1": 3,
  "Stage 4 (early)": 4,
  "Stage 4": 5,
};

const ROTATION_METRICS = [
  { key: "ret_1m", label: "1m" },
  { key: "ret_1d", label: "1d" },
  { key: "rs_spy_1d", label: "RS" },
];

const ROTATION_CAPTIONS = {
  ret_1m: "Ranked by 1-month return; arrows = rank change vs previous close",
  ret_1d: "Bars show 1-day return; rows stay ranked by 1-month return",
  rs_spy_1d: "Bars show 1-day return vs SPY; rows stay ranked by 1-month return",
};

const RETURN_WINDOWS = [
  { key: "ret_1d", label: "1d" },
  { key: "ret_5d", label: "5d" },
  { key: "ret_1m", label: "1m" },
];

const state = {
  rotation: null,
  snapshots: null,
  rotationMetric: "ret_1m",
  returnsWindow: "ret_1d",
};

function formatCloseDate(iso) {
  if (!iso) return "Close date unavailable";
  const [year, month, day] = iso.split("-").map(Number);
  const d = new Date(Date.UTC(year, month - 1, day));
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(d) + " close";
}

function formatHm(iso, timeZone) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).formatToParts(d);
  const hour = parts.find((p) => p.type === "hour")?.value;
  const minute = parts.find((p) => p.type === "minute")?.value;
  return hour && minute ? `${hour}:${minute}` : "";
}

function asOfParts(summary, rotation, manifest) {
  const src = [rotation, summary, manifest].find((obj) => obj && obj.as_of) || {};
  const iso = src.as_of;
  const quote = src.quote_time;
  const intraday = Boolean(src.intraday);
  if (!intraday || !quote) return { title: formatCloseDate(iso), sub: "" };
  const datePart = formatCloseDate(iso).replace(/ close$/, "");
  const et = src.quote_time_et || `${formatHm(quote, "America/New_York")} ET`;
  const sgt = src.quote_time_sgt || `${formatHm(quote, "Asia/Singapore")} SGT`;
  return { title: datePart, sub: `As of ${et} / ${sgt}` };
}

function paintAsOf(summary, rotation, manifest) {
  const el = document.getElementById("as-of");
  const { title, sub } = asOfParts(summary, rotation, manifest);
  el.textContent = title;
  let extra = document.getElementById("as-of-time");
  if (sub) {
    if (!extra) {
      extra = document.createElement("span");
      extra.id = "as-of-time";
      extra.className = "as-of-time";
      el.append(document.createElement("br"), extra);
    }
    extra.textContent = sub;
  } else if (extra) {
    extra.remove();
    const br = el.querySelector("br");
    if (br) br.remove();
  }
}

function formatShortDate(iso) {
  if (!iso) return "";
  const [year, month, day] = iso.split("-").map(Number);
  const d = new Date(Date.UTC(year, month - 1, day));
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(d);
}

function signed(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const n = Number(value);
  return `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;
}

function toneClass(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return "flat";
  const n = Math.round(Number(value) * 10) / 10;
  if (n === 0) return "flat";
  return n > 0 ? "up" : "down";
}

function names(symbols) {
  return symbols.map((row) => row.symbol).join(", ");
}

function stageTag(stage) {
  return STAGE_TAGS[stage] || stage || "—";
}

function stageClass(stage) {
  return STAGE_PILL_CLASS[stage] || "";
}

function maxAbs(values) {
  const nums = values.filter((v) => v != null && !Number.isNaN(Number(v))).map((v) => Math.abs(Number(v)));
  return Math.max(0.1, ...nums);
}

function metricValue(row, key) {
  if (row[key] != null) return row[key];
  return null;
}

function divergingBar(value, max, opts = {}) {
  const wrap = document.createElement("div");
  wrap.className = "div-bar" + (opts.small ? " div-bar-sm" : "") + (opts.muted ? " muted" : "");
  const track = document.createElement("div");
  track.className = "div-bar-track";
  const zero = document.createElement("div");
  zero.className = "div-bar-zero";
  track.append(zero);
  if (opts.ref != null && max > 0) {
    const ref = document.createElement("div");
    ref.className = "div-bar-ref";
    ref.style.left = `${50 + (Number(opts.ref) / max) * 50}%`;
    ref.title = "SPY " + signed(opts.ref);
    track.append(ref);
  }
  const fill = document.createElement("div");
  const tone = toneClass(value);
  fill.className = "div-bar-fill " + tone;
  const pct = max > 0 && value != null ? Math.min(50, (Math.abs(Number(value)) / max) * 50) : 0;
  if (tone !== "flat" && pct > 0) {
    if (Number(value) > 0) {
      fill.style.left = "50%";
      fill.style.width = pct + "%";
    } else {
      fill.style.left = 50 - pct + "%";
      fill.style.width = pct + "%";
    }
    track.append(fill);
  }
  wrap.append(track);
  return wrap;
}

function stageDot(stage) {
  const dot = document.createElement("span");
  const klass = stageClass(stage);
  dot.className = "stage-dot" + (klass ? ` ${klass}` : "");
  dot.title = STAGE_LABELS[stage] || stage || "";
  return dot;
}

function enrichBenches(rotation, snapshots) {
  const fromRot = (rotation && rotation.benchmarks) || [];
  const fromSnap = (snapshots && snapshots.benchmarks) || [];
  const bySym = Object.fromEntries(fromSnap.map((row) => [row.symbol, row]));
  const spy = bySym.SPY || fromRot.find((row) => row.symbol === "SPY");
  const source = fromRot.length ? fromRot : fromSnap;
  return source.map((row) => {
    const snap = bySym[row.symbol] || {};
    const ret_1d = row.ret_1d != null ? row.ret_1d : snap.ret_1d;
    const ret_5d = row.ret_5d != null ? row.ret_5d : snap.ret_5d;
    const ret_1m = row.ret_1m != null ? row.ret_1m : snap.ret_1m;
    const spy1d = spy && (spy.ret_1d != null ? spy.ret_1d : spy.ret_1d);
    const spySrc = spy || {};
    return {
      symbol: row.symbol,
      theme: row.theme || snap.theme,
      stage: row.stage || snap.stage,
      ret_1d,
      ret_5d,
      ret_1m,
      rs_spy_1d:
        row.rs_spy_1d != null
          ? row.rs_spy_1d
          : ret_1d != null && spySrc.ret_1d != null
            ? ret_1d - spySrc.ret_1d
            : null,
      is_benchmark: true,
    };
  });
}

function renderSummary(summary) {
  const root = document.getElementById("summary");
  root.innerHTML = "";
  const groups = summary.groups || [];
  if (!groups.length) {
    root.innerHTML = "<p class=\"muted\">No theme stage summary yet.</p>";
    return;
  }
  for (const group of groups) {
    const block = document.createElement("div");
    block.className = "stage-block";
    const h = document.createElement("h2");
    h.textContent = STAGE_LABELS[group.stage] || group.stage;
    const list = document.createElement("div");
    list.className = "stage-items";
    for (const row of group.symbols || []) {
      const item = document.createElement("div");
      item.className = "stage-item";
      const sym = document.createElement("div");
      sym.className = "stage-sym";
      sym.textContent = row.symbol;
      item.append(sym);
      if (row.theme) {
        const theme = document.createElement("div");
        theme.className = "stage-theme";
        theme.textContent = row.theme;
        item.append(theme);
      }
      list.append(item);
    }
    block.append(h, list);
    root.append(block);
  }
}

function rankCell(row, rankMax) {
  const cell = document.createElement("div");
  cell.className = "rank-cell";
  if (row.is_benchmark) {
    const flat = document.createElement("span");
    flat.className = "rank-move flat";
    flat.textContent = "—";
    cell.append(flat, divergingBar(0, rankMax, { small: true, muted: true }));
    return cell;
  }
  const top = document.createElement("div");
  top.className = "rank-line";
  const rank = document.createElement("span");
  rank.textContent = row.rank != null ? `#${row.rank}` : "#—";
  const move = document.createElement("span");
  const change = row.rank_change;
  if (change == null && row.rank_prev == null) {
    move.className = "rank-move flat";
    move.textContent = "new";
  } else if (!change) {
    move.className = "rank-move flat";
    move.textContent = "—";
  } else if (change > 0) {
    move.className = "rank-move up";
    move.textContent = `▲${change}`;
  } else {
    move.className = "rank-move down";
    move.textContent = `▼${Math.abs(change)}`;
  }
  top.append(rank, move);
  cell.append(top, divergingBar(change || 0, rankMax, { small: true }));
  return cell;
}

function themeCell(row) {
  const name = document.createElement("div");
  name.className = "rotation-name";
  name.title = row.theme ? `${row.symbol} · ${row.theme}` : row.symbol;
  const text = document.createElement("div");
  text.className = "rotation-text";
  const sym = document.createElement("span");
  sym.className = "rotation-sym";
  sym.textContent = row.symbol;
  text.append(sym);
  if (row.theme) {
    const theme = document.createElement("span");
    theme.className = "rotation-theme";
    theme.textContent = row.theme;
    text.append(theme);
  }
  name.append(stageDot(row.stage), text);
  return name;
}

function appendVisualRows(table, rows, extraClass, metricKey, valueMax, rankMax) {
  for (const row of rows) {
    const item = document.createElement("div");
    item.className = "rotation-row" + (row.highlight ? " highlight" : "") + (extraClass ? ` ${extraClass}` : "");
    const value = metricValue(row, metricKey);
    const muted = Boolean(row.is_benchmark);
    const bar = divergingBar(value, valueMax, { muted });
    const num = document.createElement("div");
    num.className = "num " + toneClass(value);
    num.textContent = signed(value);
    item.append(rankCell(row, rankMax), themeCell(row), bar, num);
    table.append(item);
  }
}

function headerRow() {
  const head = document.createElement("div");
  head.className = "rotation-head";
  const rank = document.createElement("div");
  rank.className = "rank-head";
  rank.textContent = "Rank";
  const rankHint = document.createElement("span");
  rankHint.textContent = "(1-month)";
  rank.append(document.createElement("br"), rankHint);
  const theme = document.createElement("div");
  theme.textContent = "Theme";
  const metric = document.createElement("div");
  metric.className = "mini-tabs";
  metric.setAttribute("role", "tablist");
  metric.setAttribute("aria-label", "Rotation bar");
  for (const item of ROTATION_METRICS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = item.label;
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", item.key === state.rotationMetric ? "true" : "false");
    btn.addEventListener("click", () => {
      if (state.rotationMetric === item.key) return;
      state.rotationMetric = item.key;
      paintRotation();
    });
    metric.append(btn);
  }
  const val = document.createElement("div");
  val.className = "num";
  val.textContent = "";
  head.append(rank, theme, metric, val);
  return head;
}

function paintRotation() {
  const root = document.getElementById("rotation");
  const sub = document.getElementById("rotation-sub");
  const rotation = state.rotation;
  root.innerHTML = "";
  if (!rotation) {
    sub.textContent = "";
    const cap = document.getElementById("rotation-caption");
    if (cap) cap.textContent = "";
    root.innerHTML = "<p class=\"muted\">Rotation data has not been published yet.</p>";
    return;
  }
  const versus = rotation.versus ? formatShortDate(rotation.versus) : null;
  sub.textContent = versus ? `vs ${versus}` : "";
  const caption = document.getElementById("rotation-caption");
  if (caption) {
    caption.textContent = ROTATION_CAPTIONS[state.rotationMetric] || ROTATION_CAPTIONS.ret_1m;
  }

  const banners = document.createElement("div");
  banners.className = "rotation-banners";
  for (const change of rotation.stage_changes || []) {
    const el = document.createElement("p");
    el.className = `rotation-banner ${change.direction || "change"}`;
    el.textContent = `${change.symbol}: ${STAGE_LABELS[change.from] || change.from} → ${STAGE_LABELS[change.to] || change.to}`;
    banners.append(el);
  }
  if (banners.childElementCount) root.append(banners);

  const rows = rotation.rows || [];
  const benches = enrichBenches(rotation, state.snapshots);
  const metricKey = state.rotationMetric;
  const all = rows.concat(benches);
  const valueMax = maxAbs(all.map((row) => metricValue(row, metricKey)));
  const rankMax = maxAbs(rows.map((row) => row.rank_change || 0));

  const table = document.createElement("div");
  table.className = "rotation-table";
  table.append(headerRow());
  appendVisualRows(table, rows, "", metricKey, valueMax, rankMax);
  if (benches.length) {
    const divider = document.createElement("div");
    divider.className = "rotation-group-label";
    divider.textContent = "Benchmarks";
    table.append(divider);
    appendVisualRows(table, benches, "benchmark", metricKey, valueMax, rankMax);
  }
  root.append(table);
}

function chartUniverse() {
  const rotation = state.rotation || {};
  const snapshots = state.snapshots || {};
  const themes = (rotation.rows && rotation.rows.length
    ? rotation.rows
    : snapshots.themes || []
  ).map((row) => ({ ...row, is_benchmark: false }));
  const benches = enrichBenches(rotation, snapshots);
  return themes.concat(benches);
}

function paintReturnsChart() {
  const root = document.getElementById("returns-chart");
  const tabs = document.getElementById("returns-tabs");
  root.innerHTML = "";
  tabs.innerHTML = "";
  const rows = chartUniverse();
  if (!rows.length) {
    root.innerHTML = "<p class=\"muted\">Returns are not available yet.</p>";
    return;
  }
  for (const item of RETURN_WINDOWS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = item.label;
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", item.key === state.returnsWindow ? "true" : "false");
    btn.addEventListener("click", () => {
      if (state.returnsWindow === item.key) return;
      state.returnsWindow = item.key;
      paintReturnsChart();
    });
    tabs.append(btn);
  }

  const key = state.returnsWindow;
  const spy = rows.find((row) => row.symbol === "SPY");
  const spyVal = spy ? metricValue(spy, key) : null;
  const sorted = rows
    .filter((row) => metricValue(row, key) != null)
    .sort((a, b) => metricValue(b, key) - metricValue(a, key));
  const max = maxAbs(sorted.map((row) => metricValue(row, key)));

  const list = document.createElement("div");
  list.className = "ret-list";
  for (const row of sorted) {
    const value = metricValue(row, key);
    const item = document.createElement("div");
    item.className = "ret-row" + (row.is_benchmark ? " muted" : "");
    const label = document.createElement("div");
    label.className = "ret-label";
    label.title = [row.theme, STAGE_LABELS[row.stage] || row.stage].filter(Boolean).join(" · ");
    label.append(stageDot(row.stage));
    const text = document.createElement("div");
    text.className = "ret-text";
    const sym = document.createElement("span");
    sym.className = "ret-sym";
    sym.textContent = row.symbol;
    text.append(sym);
    if (row.theme) {
      const theme = document.createElement("span");
      theme.className = "ret-theme";
      theme.textContent = row.theme;
      text.append(theme);
    }
    label.append(text);
    const bar = divergingBar(value, max, { muted: Boolean(row.is_benchmark), ref: spyVal });
    const num = document.createElement("div");
    num.className = "num " + toneClass(value);
    num.textContent = signed(value);
    item.append(label, bar, num);
    list.append(item);
  }
  root.append(list);
}

function fmtPx(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(2);
}

function shortMonthYear(iso) {
  if (!iso) return "";
  const [year, month] = iso.split("-").map(Number);
  const d = new Date(Date.UTC(year, month - 1, 1));
  return new Intl.DateTimeFormat("en-GB", { month: "short", year: "numeric", timeZone: "UTC" }).format(d);
}

function weeklyLineChart(row) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 300 100");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "wk-svg");
  svg.setAttribute("role", "img");
  const label = `${row.symbol} weekly close and 30-week average`;
  svg.setAttribute("aria-label", label);
  const title = document.createElementNS(ns, "title");
  title.textContent = label;
  svg.append(title);

  const closes = row.closes || [];
  const smas = row.sma || [];
  const vals = [];
  for (const v of closes) if (v != null) vals.push(Number(v));
  for (const v of smas) if (v != null) vals.push(Number(v));
  if (vals.length < 2) return svg;
  let min = Math.min(...vals);
  let max = Math.max(...vals);
  if (!(max > min)) max = min + 1;
  const w = 300, h = 100, padT = 8, padB = 8, padL = 4, padR = 4;
  const xAt = (i, n) => padL + (i / Math.max(1, n - 1)) * (w - padL - padR);
  const yAt = (v) => padT + (1 - (Number(v) - min) / (max - min)) * (h - padT - padB);

  const poly = (values, className) => {
    const pts = [];
    values.forEach((v, i) => {
      if (v == null) return;
      pts.push(`${xAt(i, values.length).toFixed(2)},${yAt(v).toFixed(2)}`);
    });
    if (pts.length < 2) return;
    const el = document.createElementNS(ns, "polyline");
    el.setAttribute("points", pts.join(" "));
    el.setAttribute("class", className);
    el.setAttribute("fill", "none");
    svg.append(el);
  };
  poly(smas, "wk-sma");
  poly(closes, "wk-price");

  const lastClose = closes.filter((v) => v != null).at(-1);
  if (lastClose != null) {
    const i = closes.length - 1;
    const dot = document.createElementNS(ns, "circle");
    dot.setAttribute("cx", xAt(i, closes.length).toFixed(2));
    dot.setAttribute("cy", yAt(lastClose).toFixed(2));
    dot.setAttribute("r", "2.4");
    dot.setAttribute("class", "wk-dot");
    svg.append(dot);
  }
  return svg;
}

function renderWeeklyCharts(weekly) {
  const root = document.getElementById("charts");
  root.innerHTML = "";
  const rows = (weekly && weekly.series ? weekly.series : []).filter((row) => !row.is_benchmark);
  if (!rows.length) {
    root.innerHTML = "<p class=\"muted\">Weekly stage charts have not been published yet.</p>";
    return;
  }
  const sorted = rows.slice().sort((a, b) => {
    const sa = STAGE_SORT[a.stage] ?? 9;
    const sb = STAGE_SORT[b.stage] ?? 9;
    if (sa !== sb) return sa - sb;
    const ra = a.ret_1m == null ? -Infinity : a.ret_1m;
    const rb = b.ret_1m == null ? -Infinity : b.ret_1m;
    if (rb !== ra) return rb - ra;
    return a.symbol.localeCompare(b.symbol);
  });
  for (const row of sorted) {
    const card = document.createElement("article");
    card.className = "wk-card";
    const head = document.createElement("div");
    head.className = "wk-head";
    const id = document.createElement("div");
    id.className = "wk-id";
    const sym = document.createElement("div");
    sym.className = "wk-sym";
    sym.textContent = row.symbol;
    id.append(sym);
    if (row.theme) {
      const theme = document.createElement("div");
      theme.className = "wk-theme";
      theme.textContent = row.theme;
      id.append(theme);
    }
    const pill = document.createElement("span");
    const klass = stageClass(row.stage);
    pill.className = "pill" + (klass ? ` ${klass}` : "");
    pill.textContent = stageTag(row.stage);
    head.append(id, pill);
    const cap = document.createElement("p");
    cap.className = "wk-cap";
    cap.textContent = `Close ${fmtPx(row.close)} vs 30-wk avg ${fmtPx(row.sma_30w)}`;
    const dates = row.dates || [];
    const axis = document.createElement("div");
    axis.className = "wk-axis";
    const start = document.createElement("span");
    start.textContent = shortMonthYear(dates[0]);
    const end = document.createElement("span");
    end.textContent = shortMonthYear(dates.at(-1));
    axis.append(start, end);
    card.append(head, cap, weeklyLineChart(row), axis);
    root.append(card);
  }
}

async function load() {
  const asOf = document.getElementById("as-of");
  try {
    const [summaryRes, manifestRes, rotationRes, snapshotsRes, weeklyRes] = await Promise.all([
      fetch(SUMMARY_URL, { cache: "no-store" }),
      fetch(MANIFEST_URL, { cache: "no-store" }),
      fetch(ROTATION_URL, { cache: "no-store" }),
      fetch(SNAPSHOTS_URL, { cache: "no-store" }),
      fetch(WEEKLY_URL, { cache: "no-store" }),
    ]);
    if (!summaryRes.ok || !manifestRes.ok) {
      throw new Error(`Missing theme files (${summaryRes.status}, ${manifestRes.status})`);
    }
    const summary = await summaryRes.json();
    const manifest = await manifestRes.json();
    state.rotation = rotationRes.ok ? await rotationRes.json() : null;
    state.snapshots = snapshotsRes.ok ? await snapshotsRes.json() : null;
    state.weekly = weeklyRes.ok ? await weeklyRes.json() : null;
    paintAsOf(summary, state.rotation, manifest);
    paintRotation();
    paintReturnsChart();
    renderSummary(summary);
    renderWeeklyCharts(state.weekly);
  } catch (err) {
    asOf.textContent = "Charts have not been published yet.";
    document.getElementById("summary").innerHTML =
      "<p class=\"muted\">They appear after the first daily run following the US close.</p>";
    document.getElementById("charts").innerHTML = "";
    document.getElementById("returns-chart").innerHTML = "";
    document.getElementById("rotation-sub").textContent = "";
    console.warn(err);
  }
}

load();
