const SUMMARY_URL = "themes/latest/summary.json";
const MANIFEST_URL = "themes/latest/manifest.json";
const ROTATION_URL = "themes/latest/rotation.json";
const IMAGE_DIR = "themes/latest/";

const STAGE_LABELS = {
  "Stage 2": "Stage 2",
  "Stage 2 attempt (unconfirmed)": "Stage 2 attempt",
  "Stage 3": "Stage 3",
  "Stage 1": "Stage 1",
  "Stage 4 (early)": "Early Stage 4",
  "Stage 4": "Stage 4",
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
  if (value === null || value === undefined || Number(value) === 0) return "flat";
  return Number(value) > 0 ? "up" : "down";
}

function names(symbols) {
  return symbols
    .map((row) => (row.theme ? `${row.symbol} (${row.theme})` : row.symbol))
    .join(", ");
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
    const block = document.createElement("article");
    block.className = "stage-block";
    const h = document.createElement("h2");
    h.textContent = STAGE_LABELS[group.stage] || group.stage;
    const p = document.createElement("p");
    p.textContent = names(group.symbols || []);
    block.append(h, p);
    root.append(block);
  }
  const benches = summary.benchmarks || [];
  if (benches.length) {
    const block = document.createElement("article");
    block.className = "stage-block";
    const h = document.createElement("h2");
    h.textContent = "Benchmarks";
    const p = document.createElement("p");
    p.textContent = benches
      .map((row) => `${row.symbol} ${STAGE_LABELS[row.stage] || row.stage}`)
      .join("; ");
    block.append(h, p);
    root.append(block);
  }
}

function renderRotation(rotation) {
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
    ? `Versus ${versus} (${label}), ranked by 1-month return. Green is up or an inflow versus SPY; red is down.`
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

  const list = document.createElement("div");
  list.className = "rotation-list";
  for (const row of rotation.rows || []) {
    const item = document.createElement("article");
    item.className = "rotation-row" + (row.highlight ? " highlight" : "");

    const top = document.createElement("div");
    top.className = "rotation-top";
    const name = document.createElement("div");
    const sym = document.createElement("span");
    sym.className = "rotation-sym";
    sym.textContent = row.symbol;
    const theme = document.createElement("span");
    theme.className = "rotation-theme";
    theme.textContent = row.theme || "";
    name.append(sym, theme);
    const badge = document.createElement("span");
    badge.className = "pill";
    badge.textContent = STAGE_LABELS[row.stage] || row.stage || "";
    top.append(name, badge);

    const mid = document.createElement("div");
    mid.className = "rotation-rank";
    const rank = document.createElement("span");
    rank.className = "rank-now";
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
      move.className = "rank-move up" + (row.highlight ? " jump" : "");
      move.textContent = `▲ ${change}` + (row.rank_prev != null ? `  (was #${row.rank_prev})` : "");
    } else {
      move.className = "rank-move down" + (row.highlight ? " jump" : "");
      move.textContent = `▼ ${Math.abs(change)}` + (row.rank_prev != null ? `  (was #${row.rank_prev})` : "");
    }
    mid.append(rank, move);

    const stats = document.createElement("div");
    stats.className = "rotation-stats";
    const ret = document.createElement("span");
    ret.className = "stat " + toneClass(row.ret_1d);
    ret.textContent = `1d ${signed(row.ret_1d)}`;
    const rs = document.createElement("span");
    rs.className = "stat " + toneClass(row.rs_spy_1d);
    rs.textContent = `RS vs SPY ${signed(row.rs_spy_1d)}`;
    stats.append(ret, rs);

    item.append(top, mid, stats);
    list.append(item);
  }
  root.append(list);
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
    const [summaryRes, manifestRes, rotationRes] = await Promise.all([
      fetch(SUMMARY_URL, { cache: "no-store" }),
      fetch(MANIFEST_URL, { cache: "no-store" }),
      fetch(ROTATION_URL, { cache: "no-store" }),
    ]);
    if (!summaryRes.ok || !manifestRes.ok) {
      throw new Error(`Missing theme files (${summaryRes.status}, ${manifestRes.status})`);
    }
    const summary = await summaryRes.json();
    const manifest = await manifestRes.json();
    const rotation = rotationRes.ok ? await rotationRes.json() : null;
    asOf.textContent = formatCloseDate(summary.as_of || manifest.as_of);
    renderRotation(rotation);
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
