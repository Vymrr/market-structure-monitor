const SUMMARY_URL = "themes/latest/summary.json";
const MANIFEST_URL = "themes/latest/manifest.json";
const ROTATION_URL = "themes/latest/rotation.json";
const SNAPSHOTS_URL = "themes/latest/snapshots.json";
const IMAGE_DIR = "themes/latest/";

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

const ROTATION_METRICS = [
  { key: "ret_1d", label: "1d" },
  { key: "rs_spy_1d", label: "RS" },
];

const RETURN_WINDOWS = [
  { key: "ret_1d", label: "1d" },
  { key: "ret_5d", label: "5d" },
  { key: "ret_1m", label: "1m" },
];

const state = {
  rotation: null,
  snapshots: null,
  rotationMetric: "ret_1d",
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
    const p = document.createElement("p");
    p.textContent = names(group.symbols || []);
    block.append(h, p);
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
  name.append(stageDot(row.stage));
  const sym = document.createElement("span");
  sym.className = "rotation-sym";
  sym.textContent = row.symbol;
  name.append(sym);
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
  rank.textContent = "Rank";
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
    root.innerHTML = "<p class=\"muted\">Rotation data has not been published yet.</p>";
    return;
  }
  const versus = rotation.versus ? formatShortDate(rotation.versus) : null;
  sub.textContent = versus ? `vs ${versus}` : "";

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
    label.title = STAGE_LABELS[row.stage] || row.stage || "";
    label.append(stageDot(row.stage));
    const sym = document.createElement("span");
    sym.className = "ret-sym";
    sym.textContent = row.symbol;
    label.append(sym);
    const bar = divergingBar(value, max, { muted: Boolean(row.is_benchmark), ref: spyVal });
    const num = document.createElement("div");
    num.className = "num " + toneClass(value);
    num.textContent = signed(value);
    item.append(label, bar, num);
    list.append(item);
  }
  root.append(list);
}

function renderCharts(manifest) {
  const root = document.getElementById("charts");
  root.innerHTML = "";
  const images = (manifest.images || []).filter(
    (item) => item.kind === "stages" || item.kind === "leaders"
  );
  if (!images.length) {
    root.innerHTML = "<p class=\"muted\">Weekly stage charts have not been published yet.</p>";
    return;
  }
  const bust = encodeURIComponent(manifest.generated_at || manifest.as_of || "");
  for (const item of images) {
    const figure = document.createElement("figure");
    const img = document.createElement("img");
    img.src = `${IMAGE_DIR}${item.file}?v=${bust}`;
    img.alt = item.title || item.file;
    img.loading = "lazy";
    img.width = 1080;
    img.height = 1350;
    const cap = document.createElement("figcaption");
    cap.textContent = item.title || "";
    figure.append(img);
    if (item.title) figure.append(cap);
    root.append(figure);
  }
}

async function load() {
  const asOf = document.getElementById("as-of");
  try {
    const [summaryRes, manifestRes, rotationRes, snapshotsRes] = await Promise.all([
      fetch(SUMMARY_URL, { cache: "no-store" }),
      fetch(MANIFEST_URL, { cache: "no-store" }),
      fetch(ROTATION_URL, { cache: "no-store" }),
      fetch(SNAPSHOTS_URL, { cache: "no-store" }),
    ]);
    if (!summaryRes.ok || !manifestRes.ok) {
      throw new Error(`Missing theme files (${summaryRes.status}, ${manifestRes.status})`);
    }
    const summary = await summaryRes.json();
    const manifest = await manifestRes.json();
    state.rotation = rotationRes.ok ? await rotationRes.json() : null;
    state.snapshots = snapshotsRes.ok ? await snapshotsRes.json() : null;
    asOf.textContent = formatCloseDate(summary.as_of || manifest.as_of);
    paintRotation();
    paintReturnsChart();
    renderSummary(summary);
    renderCharts(manifest);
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
