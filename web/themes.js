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
  "Stage 4 (early)": "Stage 4",
  "Stage 4": "Stage 4",
};

const STAGE_TAGS = {
  "Stage 2": "S2",
  "Stage 2 attempt (unconfirmed)": "S2?",
  "Stage 3": "S3",
  "Stage 1": "S1",
  "Stage 4 (early)": "S4",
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

const ROTATION_VIEWS = [
  { key: "flow", label: "In / out" },
  { key: "ret_1d", label: "1d" },
  { key: "ret_5d", label: "5d" },
  { key: "ret_1m", label: "1m" },
];

const FLOW_CAPTION =
  "Rotating in = beating SPY over the past 5 days; rotating out = lagging. Strength is that 5-day margin. Leading already led the month; Improving is catching up.";

const RAW_CAPTIONS = {
  ret_1d: "Raw 1-day returns, strongest first. The dashed line is SPY.",
  ret_5d: "Raw 5-day returns, strongest first. The dashed line is SPY.",
  ret_1m: "Raw 1-month returns, strongest first. The dashed line is SPY.",
};

const QUAD_LABELS = {
  leading: "Leading",
  improving: "Improving",
  weakening: "Weakening",
  lagging: "Lagging",
};

// Inside ± this many percentage points of SPY over 5 days is Neutral.
const NEUTRAL_BAND = 0.5;

const state = {
  rotation: null,
  snapshots: null,
  weekly: null,
  rotationView: "flow",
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

function canonicalStage(stage) {
  return stage === "Stage 4 (early)" ? "Stage 4" : stage;
}

function titleCase(value) {
  if (!value) return "";
  return String(value).charAt(0).toUpperCase() + String(value).slice(1);
}

function stageTag(stage, sub) {
  const tag = STAGE_TAGS[stage] || STAGE_TAGS[canonicalStage(stage)] || stage || "—";
  if (sub) return `${tag} · ${titleCase(sub)}`;
  return tag;
}

function stagePhrase(stage, sub, weeks) {
  const label = STAGE_LABELS[canonicalStage(stage)] || STAGE_LABELS[stage] || stage || "—";
  if (sub && weeks != null) return `${label} · ${sub}, ${weeks} weeks`;
  if (sub) return `${label} · ${sub}`;
  return label;
}

function stageClass(stage) {
  return STAGE_PILL_CLASS[stage] || STAGE_PILL_CLASS[canonicalStage(stage)] || "";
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

function stageDot(stage, sub, weeks) {
  const dot = document.createElement("span");
  const klass = stageClass(stage);
  dot.className = "stage-dot" + (klass ? ` ${klass}` : "");
  dot.title = stagePhrase(stage, sub, weeks);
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
      sub_stage: row.sub_stage || snap.sub_stage || null,
      stage_weeks: row.stage_weeks != null ? row.stage_weeks : snap.stage_weeks,
      ret_1d,
      ret_5d,
      ret_1m,
      rs_spy_1d:
        row.rs_spy_1d != null
          ? row.rs_spy_1d
          : ret_1d != null && spySrc.ret_1d != null
            ? ret_1d - spySrc.ret_1d
            : null,
      rs_spy_5d:
        row.rs_spy_5d != null
          ? row.rs_spy_5d
          : ret_5d != null && spySrc.ret_5d != null
            ? ret_5d - spySrc.ret_5d
            : null,
      rs_spy_1m:
        row.rs_spy_1m != null
          ? row.rs_spy_1m
          : ret_1m != null && spySrc.ret_1m != null
            ? ret_1m - spySrc.ret_1m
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
      if (row.sub_stage) {
        const sub = document.createElement("div");
        sub.className = "stage-sub";
        sub.textContent = row.stage_weeks != null
          ? `${row.sub_stage}, ${row.stage_weeks} weeks`
          : row.sub_stage;
        item.append(sub);
      }
      list.append(item);
    }
    block.append(h, list);
    root.append(block);
  }
}

function spyBench() {
  const benches = enrichBenches(state.rotation, state.snapshots);
  return benches.find((row) => row.symbol === "SPY") || null;
}

function rsVsSpy(row, windowKey, spy) {
  if (!spy) return null;
  const direct = {
    ret_1d: row.rs_spy_1d,
    ret_5d: row.rs_spy_5d,
    ret_1m: row.rs_spy_1m,
  }[windowKey];
  if (direct != null) return direct;
  const ret = row[windowKey];
  const bench = spy[windowKey];
  if (ret == null || bench == null) return null;
  return ret - bench;
}

function flowMetrics(row, spy) {
  const rs5 = rsVsSpy(row, "ret_5d", spy);
  const rs1m = rsVsSpy(row, "ret_1m", spy);
  let quad = "";
  if (rs5 != null && rs1m != null) {
    if (rs5 >= 0 && rs1m >= 0) quad = "leading";
    else if (rs5 >= 0 && rs1m < 0) quad = "improving";
    else if (rs5 < 0 && rs1m >= 0) quad = "weakening";
    else quad = "lagging";
  } else if (rs5 != null) {
    quad = rs5 >= 0 ? "improving" : "lagging";
  }
  let group = "neutral";
  if (rs5 != null) {
    if (rs5 > NEUTRAL_BAND) group = "in";
    else if (rs5 < -NEUTRAL_BAND) group = "out";
  }
  return { rs5, rs1m, quad, group, score: rs5 };
}

function scoredThemes() {
  const rotation = state.rotation || {};
  const spy = spyBench();
  const rows = rotation.rows || [];
  return rows.map((row) => {
    const m = flowMetrics(row, spy);
    return { ...row, ...m, is_benchmark: false };
  });
}

function paintViewTabs() {
  const tabs = document.getElementById("rotation-tabs");
  if (!tabs) return;
  tabs.innerHTML = "";
  for (const item of ROTATION_VIEWS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = item.label;
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", item.key === state.rotationView ? "true" : "false");
    btn.addEventListener("click", () => {
      if (state.rotationView === item.key) return;
      state.rotationView = item.key;
      paintRotation();
    });
    tabs.append(btn);
  }
}

function flowRow(row, max) {
  const item = document.createElement("div");
  item.className = "flow-row" + (row.group ? ` ${row.group}` : "");
  const name = document.createElement("div");
  name.className = "flow-name";
  const top = document.createElement("div");
  top.className = "flow-top";
  top.append(stageDot(row.stage, row.sub_stage, row.stage_weeks));
  const ident = document.createElement("div");
  ident.className = "flow-id";
  const line = document.createElement("div");
  line.className = "flow-sym-line";
  const sym = document.createElement("div");
  sym.className = "flow-sym";
  sym.textContent = row.symbol;
  line.append(sym);
  if (row.quad && QUAD_LABELS[row.quad]) {
    const tag = document.createElement("span");
    tag.className = "quad-tag " + row.quad;
    tag.textContent = QUAD_LABELS[row.quad];
    line.append(tag);
  }
  ident.append(line);
  if (row.theme) {
    const theme = document.createElement("div");
    theme.className = "flow-theme";
    theme.textContent = row.theme;
    ident.append(theme);
  }
  const stageLine = document.createElement("div");
  stageLine.className = "flow-stage";
  stageLine.textContent = stageTag(row.stage, row.sub_stage);
  ident.append(stageLine);
  top.append(ident);
  const meta = document.createElement("div");
  meta.className = "flow-meta";
  const nums = document.createElement("span");
  nums.className = "flow-rs";
  nums.textContent = `5d ${signed(row.rs5)}  ·  1m ${signed(row.rs1m)}`;
  meta.append(nums);
  name.append(top, meta);
  const bar = divergingBar(row.score, max);
  const val = document.createElement("div");
  val.className = "num " + toneClass(row.score);
  val.textContent = signed(row.score);
  item.append(name, bar, val);
  return item;
}

function appendGroup(root, title, rows, max, emptyText, kind) {
  const box = document.createElement("div");
  box.className = "flow-group" + (kind ? " " + kind : "");
  const h = document.createElement("h3");
  h.textContent = rows.length ? `${title} · ${rows.length}` : title;
  box.append(h);
  if (!rows.length) {
    const p = document.createElement("p");
    p.className = "flow-empty";
    p.textContent = emptyText;
    box.append(p);
  } else {
    const list = document.createElement("div");
    list.className = "flow-list";
    for (const row of rows) list.append(flowRow(row, max));
    box.append(list);
  }
  root.append(box);
}

function appendNeutral(root, rows, max) {
  if (!rows.length) return;
  const wrap = document.createElement("details");
  wrap.className = "flow-group neutral";
  const h = document.createElement("summary");
  h.textContent = `Neutral · ${rows.length}`;
  wrap.append(h);
  const list = document.createElement("div");
  list.className = "flow-list";
  for (const row of rows) list.append(flowRow(row, max));
  wrap.append(list);
  root.append(wrap);
}

function rrgChart(rows) {
  const pts = rows.filter((r) => r.rs5 != null && r.rs1m != null);
  if (pts.length < 3) return null;
  const w = 400, h = 220, padL = 36, padR = 36, padT = 22, padB = 24;
  const xs = pts.map((r) => r.rs1m);
  const ys = pts.map((r) => r.rs5);
  const maxX = Math.max(4, ...xs.map(Math.abs));
  const maxY = Math.max(4, ...ys.map(Math.abs));
  const xAt = (v) => padL + ((v + maxX) / (2 * maxX)) * (w - padL - padR);
  const yAt = (v) => padT + (1 - (v + maxY) / (2 * maxY)) * (h - padT - padB);
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("class", "rrg-svg");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Relative strength vs SPY: 1-month on the x-axis, 5-day on the y-axis");

  const add = (name, attrs, text) => {
    const el = document.createElementNS(ns, name);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (text != null) el.textContent = text;
    svg.append(el);
    return el;
  };
  add("line", { x1: xAt(0), y1: padT, x2: xAt(0), y2: h - padB, class: "rrg-axis" });
  add("line", { x1: padL, y1: yAt(0), x2: w - padR, y2: yAt(0), class: "rrg-axis" });
  const qFont = { "font-size": "10", "font-family": "IBM Plex Sans, system-ui, sans-serif", class: "rrg-quad" };
  add("text", { x: w - padR - 2, y: padT + 10, "text-anchor": "end", ...qFont }, "Leading");
  add("text", { x: padL + 2, y: padT + 10, "text-anchor": "start", ...qFont }, "Improving");
  add("text", { x: padL + 2, y: h - padB - 4, "text-anchor": "start", ...qFont }, "Lagging");
  add("text", { x: w - padR - 2, y: h - padB - 4, "text-anchor": "end", ...qFont }, "Weakening");

  const placed = [];
  const boxOf = (t, text) => {
    const width = text.length * 6.2;
    const left = t.anchor === "end" ? t.x - width : t.x;
    return { left, right: left + width, top: t.y - 8, bottom: t.y + 2 };
  };
  const overlaps = (a, b) => a.left < b.right + 2 && b.left < a.right + 2 && a.top < b.bottom + 1 && b.top < a.bottom + 1;
  const ordered = pts.slice().sort((a, b) => Math.abs(b.rs5) + Math.abs(b.rs1m) - (Math.abs(a.rs5) + Math.abs(a.rs1m)));
  const labelAt = [];
  for (const row of ordered) {
    const px = xAt(row.rs1m);
    const py = yAt(row.rs5);
    const tries = [];
    for (const dy of [-4, 12, -14, 20, -22, 28]) {
      tries.push({ x: px + 6, y: py + dy });
      tries.push({ x: px - 6, y: py + dy, anchor: "end" });
    }
    let chosen = null;
    for (const t of tries) {
      const box = boxOf(t, row.symbol);
      if (box.left < padL - 4 || box.right > w - 2) continue;
      if (!placed.some((p) => overlaps(p, box))) {
        chosen = t;
        placed.push(box);
        break;
      }
    }
    labelAt.push({ row, px, py, ...(chosen || tries[0]), hideLabel: !chosen });
  }
  for (const item of labelAt) {
    add("circle", {
      cx: item.px.toFixed(1),
      cy: item.py.toFixed(1),
      r: "3.2",
      class: "rrg-dot " + (item.row.group || item.row.quad || ""),
    });
  }
  for (const item of labelAt) {
    if (item.hideLabel) continue;
    add(
      "text",
      {
        x: item.x.toFixed(1),
        y: item.y.toFixed(1),
        "text-anchor": item.anchor || "start",
        "font-size": "10",
        "font-family": "IBM Plex Sans, system-ui, sans-serif",
        class: "rrg-label",
      },
      item.row.symbol,
    );
  }
  add("text", { x: w / 2, y: h - 4, "text-anchor": "middle", "font-size": "10", "font-family": "IBM Plex Sans, system-ui, sans-serif", class: "rrg-axis-label" }, "1-month RS vs SPY →");
  return svg;
}

function paintFlow(root, rows) {
  const incoming = rows.filter((r) => r.group === "in").sort((a, b) => b.score - a.score);
  const outgoing = rows.filter((r) => r.group === "out").sort((a, b) => a.score - b.score);
  const neutral = rows.filter((r) => r.group === "neutral").sort((a, b) => b.score - a.score);
  const max = maxAbs(rows.map((r) => r.score));
  appendGroup(root, "Rotating in", incoming, max, "None this close — no theme beat SPY over the past 5 days.", "in");
  appendGroup(root, "Rotating out", outgoing, max, "None this close — no theme lagged SPY over the past 5 days.", "out");
  appendNeutral(root, neutral, max);
  const chart = rrgChart(rows);
  if (chart) {
    const fig = document.createElement("figure");
    fig.className = "rrg-wrap";
    const cap = document.createElement("figcaption");
    cap.textContent = "Right of centre beat SPY over the month; above the mid-line beat SPY over 5 days.";
    fig.append(chart, cap);
    root.append(fig);
  }
}

function rawRow(row, key, max, spyVal) {
  const value = metricValue(row, key);
  const item = document.createElement("div");
  item.className = "flow-row raw" + (row.is_benchmark ? " muted" : "");
  const name = document.createElement("div");
  name.className = "flow-name";
  const top = document.createElement("div");
  top.className = "flow-top";
  top.append(stageDot(row.stage, row.sub_stage, row.stage_weeks));
  const ident = document.createElement("div");
  ident.className = "flow-id";
  const sym = document.createElement("div");
  sym.className = "flow-sym";
  sym.textContent = row.symbol;
  ident.append(sym);
  if (row.theme) {
    const theme = document.createElement("div");
    theme.className = "flow-theme";
    theme.textContent = row.theme;
    ident.append(theme);
  }
  const stageLine = document.createElement("div");
  stageLine.className = "flow-stage";
  stageLine.textContent = stageTag(row.stage, row.sub_stage);
  ident.append(stageLine);
  top.append(ident);
  name.append(top);
  const bar = divergingBar(value, max, { muted: Boolean(row.is_benchmark), ref: spyVal });
  const val = document.createElement("div");
  val.className = "num " + toneClass(value);
  val.textContent = signed(value);
  item.append(name, bar, val);
  return item;
}

function paintRaw(root, key) {
  const spy = spyBench();
  const themes = scoredThemes();
  const benches = enrichBenches(state.rotation, state.snapshots);
  const rows = themes.concat(benches).filter((row) => metricValue(row, key) != null);
  rows.sort((a, b) => metricValue(b, key) - metricValue(a, key));
  const max = maxAbs(rows.map((row) => metricValue(row, key)));
  const spyVal = spy ? metricValue(spy, key) : null;
  const list = document.createElement("div");
  list.className = "flow-list raw-list";
  for (const row of rows) list.append(rawRow(row, key, max, spyVal));
  root.append(list);
}

function paintRotation() {
  const root = document.getElementById("rotation");
  const sub = document.getElementById("rotation-sub");
  const caption = document.getElementById("rotation-caption");
  const rotation = state.rotation;
  root.innerHTML = "";
  paintViewTabs();
  if (!rotation) {
    sub.textContent = "";
    if (caption) caption.textContent = "";
    root.innerHTML = "<p class=\"muted\">Rotation data has not been published yet.</p>";
    return;
  }
  const versus = rotation.versus ? formatShortDate(rotation.versus) : null;
  sub.textContent = versus ? `vs ${versus}` : "";
  const view = state.rotationView;
  if (caption) caption.textContent = view === "flow" ? FLOW_CAPTION : (RAW_CAPTIONS[view] || "");

  const banners = document.createElement("div");
  banners.className = "rotation-banners";
  for (const change of rotation.stage_changes || []) {
    const el = document.createElement("p");
    el.className = `rotation-banner ${change.direction || "change"}`;
    el.textContent = `${change.symbol}: ${STAGE_LABELS[change.from] || change.from} → ${STAGE_LABELS[change.to] || change.to}`;
    banners.append(el);
  }
  if (banners.childElementCount) root.append(banners);

  if (view === "flow") paintFlow(root, scoredThemes());
  else paintRaw(root, view);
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
    pill.textContent = stageTag(row.stage, row.sub_stage);
    head.append(id, pill);
    const cap = document.createElement("p");
    cap.className = "wk-cap";
    const phrase = stagePhrase(row.stage, row.sub_stage, row.stage_weeks);
    cap.textContent = `${phrase}. Close ${fmtPx(row.close)} vs 30-wk avg ${fmtPx(row.sma_30w)}`;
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
    renderSummary(summary);
    renderWeeklyCharts(state.weekly);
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
