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

function formatCloseDate(iso) {
  if (!iso) return "Close date unavailable";
  const [year, month, day] = iso.split("-").map(Number);
  const d = new Date(Date.UTC(year, month - 1, day));
  const text = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(d);
  return `${text} close`;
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

function benchmarksFrom(rotation, snapshots) {
  if (rotation && Array.isArray(rotation.benchmarks) && rotation.benchmarks.length) {
    return rotation.benchmarks;
  }
  const benches = (snapshots && snapshots.benchmarks) || [];
  const spy = benches.find((row) => row.symbol === "SPY");
  const spy1d = spy ? spy.ret_1d : null;
  return benches.map((row) => ({
    symbol: row.symbol,
    theme: row.theme,
    stage: row.stage,
    ret_1d: row.ret_1d,
    rs_spy_1d:
      row.ret_1d != null && spy1d != null ? row.ret_1d - spy1d : null,
    is_benchmark: true,
  }));
}

function rankCell(row) {
  const cell = document.createElement("div");
  cell.className = "rank-cell";
  if (row.is_benchmark) {
    const flat = document.createElement("span");
    flat.className = "rank-move flat";
    flat.textContent = "—";
    cell.append(flat);
    return cell;
  }
  const rank = document.createElement("span");
  rank.textContent = row.rank != null ? `#${row.rank}` : "#—";
  cell.append(rank, document.createTextNode(" "));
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
  cell.append(move);
  return cell;
}

function themeCell(row) {
  const name = document.createElement("div");
  name.className = "rotation-name";
  const sym = document.createElement("span");
  sym.className = "rotation-sym";
  sym.textContent = row.symbol;
  const theme = document.createElement("span");
  theme.className = "rotation-theme";
  theme.textContent = row.theme || "";
  name.append(sym, theme);
  return name;
}

const STAGE_PILL_CLASS = {
  "Stage 2": "s2",
  "Stage 2 attempt (unconfirmed)": "s2a",
  "Stage 3": "s3",
  "Stage 1": "s1",
  "Stage 4 (early)": "s4e",
  "Stage 4": "s4",
};

function stageCell(row) {
  const badge = document.createElement("span");
  const klass = STAGE_PILL_CLASS[row.stage] || "";
  badge.className = "pill" + (klass ? ` ${klass}` : "");
  badge.textContent = stageTag(row.stage);
  badge.title = STAGE_LABELS[row.stage] || row.stage || "";
  return badge;
}

function numCell(value) {
  const el = document.createElement("div");
  el.className = "num " + toneClass(value);
  el.textContent = signed(value);
  return el;
}

function appendRows(table, rows, extraClass) {
  for (const row of rows) {
    const item = document.createElement("div");
    item.className = "rotation-row" + (row.highlight ? " highlight" : "") + (extraClass ? ` ${extraClass}` : "");
    item.append(rankCell(row), themeCell(row), stageCell(row), numCell(row.ret_1d), numCell(row.rs_spy_1d));
    table.append(item);
  }
}

function headerRow() {
  const head = document.createElement("div");
  head.className = "rotation-head";
  head.setAttribute("aria-hidden", "true");
  const labels = ["Rank", "Theme", "St", "1d", "RS"];
  for (const label of labels) {
    const el = document.createElement("div");
    if (label === "1d" || label === "RS") el.className = "num";
    el.textContent = label;
    head.append(el);
  }
  return head;
}

function renderRotation(rotation, snapshots) {
  const root = document.getElementById("rotation");
  const sub = document.getElementById("rotation-sub");
  root.innerHTML = "";
  if (!rotation) {
    sub.textContent = "Rotation data has not been published yet.";
    return;
  }
  const versus = rotation.versus ? formatShortDate(rotation.versus) : null;
  const label = rotation.versus_label || "previous session";
  sub.textContent = versus
    ? `Versus ${versus} (${label}), ranked by 1-month return. RS is the 1-day return versus SPY.`
    : "No prior session to compare yet.";

  const banners = document.createElement("div");
  banners.className = "rotation-banners";
  for (const change of rotation.stage_changes || []) {
    const el = document.createElement("p");
    el.className = `rotation-banner ${change.direction || "change"}`;
    const from = STAGE_LABELS[change.from] || change.from;
    const to = STAGE_LABELS[change.to] || change.to;
    el.textContent = `${change.symbol}: ${from} → ${to}`;
    banners.append(el);
  }
  if (banners.childElementCount) root.append(banners);

  const table = document.createElement("div");
  table.className = "rotation-table";
  table.append(headerRow());
  appendRows(table, rotation.rows || []);
  const benches = benchmarksFrom(rotation, snapshots);
  if (benches.length) {
    const divider = document.createElement("div");
    divider.className = "rotation-group-label";
    divider.textContent = "Benchmarks";
    table.append(divider);
    appendRows(table, benches, "benchmark");
  }
  root.append(table);
}

function renderCharts(manifest) {
  const root = document.getElementById("charts");
  root.innerHTML = "";
  const images = (manifest.images || []).filter((item) => item.kind !== "rotation");
  if (!images.length) {
    root.innerHTML = "<p class=\"muted\">Charts have not been published yet.</p>";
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
    const rotation = rotationRes.ok ? await rotationRes.json() : null;
    const snapshots = snapshotsRes.ok ? await snapshotsRes.json() : null;
    asOf.textContent = formatCloseDate(summary.as_of || manifest.as_of);
    renderRotation(rotation, snapshots);
    renderSummary(summary);
    renderCharts(manifest);
  } catch (err) {
    asOf.textContent = "Charts have not been published yet.";
    document.getElementById("summary").innerHTML =
      "<p class=\"muted\">They appear after the first daily run following the US close.</p>";
    document.getElementById("charts").innerHTML = "";
    document.getElementById("rotation-sub").textContent = "";
    console.warn(err);
  }
}

load();
