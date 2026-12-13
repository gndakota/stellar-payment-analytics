"use strict";

const $ = id => document.getElementById(id);
const icons = {
  shield: "M12 22s8-3 8-11V5l-8-3-8 3v6c0 8 8 11 8 11Z M9 12l2 2 4-5",
  database: "M4 5c0-4 16-4 16 0S4 9 4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0",
  radio: "M6 5a10 10 0 0 0 0 14M18 5a10 10 0 0 1 0 14M9 8a6 6 0 0 0 0 8M15 8a6 6 0 0 1 0 8M12 11v2",
  copy: "M9 9h11v12H9zM15 6V3H4v12h2",
  refresh: "M20 11a8 8 0 1 0-2 7M20 5v6h-6",
  coin: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM2 14l19-9M3 19l19-9",
  calendar: "M4 5h16v16H4zM8 3v4M16 3v4M4 10h16",
  down: "m6 9 6 6 6-6", right: "m9 6 6 6-6 6", left: "m15 6-6 6 6 6",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  incoming: "M19 5 5 19M5 7v12h12", outgoing: "M5 19 19 5M7 5h12v12",
  net: "M3 7h17l-4-4M21 17H4l4 4",
  count: "M3 7l9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5",
  line: "M3 4v16h18M6 14l5-6 4 4 6-8",
  bar: "M5 19v-7M12 19V4M19 19V9",
  sort: "M8 20V4L4 8M16 4v16l4-4",
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
  stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(el => el.innerHTML = icon(el.dataset.icon));

let data, chart = "line", page = 0, direction = "all", sortBy = "timestamp_utc", order = -1;
let currentRequest, timer, lastPages = 5;
const pageSize = 10;
const code = id => id.split(":")[0];
const short = (s, n = 7) => s.slice(0, n) + "…" + s.slice(-n);
const label = id => id.includes(":") ? code(id) + " · " + short(id.split(":")[1], 4) : id;
const day = s => new Date(s + "T00:00:00Z");
const date = (s, year = false) => day(s).toLocaleDateString("en-US", {
  day: "numeric", month: "short", year: year ? "numeric" : undefined, timeZone: "UTC"
});
function dates(from, to) {
  if (from === to) return date(from, true);
  const a = date(from, from.slice(0, 4) !== to.slice(0, 4));
  const b = from.slice(0, 7) === to.slice(0, 7) ? Number(to.slice(8)) + ", " + to.slice(0, 4) : date(to, true);
  return a + " – " + b;
}
function amount(s, summary = false) {
  const [whole, fraction] = s.replace("-", "").split(".");
  const sign = s.startsWith("-") ? "−" : "";
  // Round large headline figures with integer arithmetic. Detail and exports stay exact.
  if (summary && BigInt(whole) >= 1n) {
    const cents = (BigInt(whole + fraction) + 50000n) / 100000n;
    return sign + (cents / 100n).toLocaleString("en-US") + "." + String(cents % 100n).padStart(2, "0");
  }
  return sign + BigInt(whole).toLocaleString("en-US") + "." + fraction.replace(/0+$/, "").padEnd(2, "0");
}
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => $("toast").hidden = true, 2500);
}
function pressed(id, yes) { $(id).setAttribute("aria-pressed", yes); }

function curve(pts) {
  // Flat tangents at each sample keep the curve within each pair of endpoints.
  let d = "M" + pts[0];
  for (let i = 1; i < pts.length; i++) {
    const [a, b] = pts[i - 1], [x, y] = pts[i], w = (x - a) * .4;
    d += `C${a + w},${b} ${x - w},${y} ${x},${y}`;
  }
  return d;
}

function spark(values, name, color) {
  if (values.length < 2) return "";
  const low = Math.min(...values), span = Math.max(...values) - low || 1;
  const path = curve(values.map((v, i) => [i * 100 / (values.length - 1), 29 - (v - low) / span * 25]));
  return `<svg class="spark" viewBox="0 0 100 36" preserveAspectRatio="none" aria-hidden="true">
    <defs><linearGradient id="${name}" x2="0" y2="100%"><stop stop-color="${color}" stop-opacity=".19"/>
    <stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
    <path d="${path}L100 36H0Z" fill="url(#${name})"/>
    <path d="${path}" fill="none" stroke="${color}" stroke-width="1.8"/></svg>`;
}
function metrics() {
  const n = data.rows.length, incoming = data.received_count;
  const peers = new Set(data.rows.map(r => r.counterparty)).size;
  const net = data.net.startsWith("-") || data.net === "0.0000000" ? "" : "+";
  const cards = [
    ["incoming", "Incoming", data.incoming, `${incoming} received`, "#0b9e83", "#e1f7f1"],
    ["outgoing", "Outgoing", data.outgoing, `${n-incoming} sent`, "#eb7950", "#fff0e9"],
    ["net", "Net flow", data.net, "Incoming − outgoing", "#6553dc", "#eeebff"],
    ["count", "Payments", n, `${peers} counterpart${peers === 1 ? "y" : "ies"}`, "#367be0", "#e9f2ff"],
  ];
  $("metrics").innerHTML = cards.map(([key, title, raw, sub, color, bg]) => {
    const display = key === "count" ? raw.toLocaleString("en-US") :
      (key === "net" ? net : "") + amount(raw, true) + ` <small>${code(data.asset)}</small>`;
    const series = data.timeline.map(t => key === "net" ? t.incoming - t.outgoing : Number(t[key]));
    // Average adjacent points for compact trend illustrations only.
    const trend = series.filter((_, i) => i % 2 === 0)
      .map((v, i) => (v + (series[2 * i + 1] ?? v)) / 2);
    return `<article class="panel metric" style="--tone:${color};--tint:${bg}">
      <div class="metric-title"><i>${icon(key)}</i>${title}</div>
      <div class="value" title="${raw}">${display}</div><div class="metric-sub">${sub}</div>
      ${spark(trend, "spark-" + key, color)}</article>`;
  }).join("");
}

function flow() {
  if (!data) return;
  const plot = $("plot"), points = data.timeline, n = points.length;
  const width = plot.clientWidth, height = plot.clientHeight;
  const left = width < 430 ? 42 : 53, right = width - 18, bottom = height - 33;
  const spacing = (right - left) / n;
  const bars = chart === "bar" || n === 1;
  const x = i => left + (bars ? spacing * (i + .5) : (right-left) * i / (n - 1));
  const max = Math.max(...points.flatMap(t => [+t.incoming, +t.outgoing])) || 1;
  const base = 10 ** Math.floor(Math.log10(max / 5));
  const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find(v => v * base * 5 >= max) * base;
  const y = v => bottom - (v / step / 5) * (bottom - 12);
  const tick = v => v > 0 && v < .001 ? v.toExponential(1) :
    v.toLocaleString("en-US", {notation: v >= 10000 ? "compact" : "standard", maximumFractionDigits: 5});
  let svg = `<svg width="${width}" height="${height}" aria-hidden="true">`;
  for (let j = 0; j <= 5; j++) {
    const h = y(j * step);
    svg += `<path stroke="#e5e8f0" stroke-dasharray="${j ? "4 4" : "none"}" d="M${left} ${h}H${right}"/>
      <text x="${left - 12}" y="${h + 4}" text-anchor="end">${tick(j * step)}</text>`;
  }
  const labels = Math.min(n, width < 470 ? 4 : 7);
  for (let j = 0; j < labels; j++) {
    const i = labels === 1 ? 0 : Math.round(j * (n - 1) / (labels - 1));
    svg += `<text x="${x(i)}" y="${height-5}" text-anchor="middle">${date(points[i].from)}</text>`;
  }
  const series = ["incoming", "outgoing"];
  series.forEach((key, index) => {
    const color = index ? "#eb7950" : "#0b9e83";
    const pts = points.map((p, i) => [x(i), y(Number(p[key]))]);
    if (bars) {
      const w = Math.min(spacing * .38, 42);
      for (const [px, py] of pts) {
        svg += `<rect fill="${color}" rx="2" x="${px + (index ? .04 : -1.04) * w}" y="${py}" width="${w}" height="${bottom - py}"/>`;
      }
    } else {
      const d = curve(pts);
      svg += `<defs><linearGradient id="area${index}" x2="0" y2="100%">
        <stop stop-color="${color}" stop-opacity=".19"/><stop offset="1" stop-color="${color}" stop-opacity=".01"/>
        </linearGradient></defs><path d="${d}L${right} ${bottom}H${left}Z" fill="url(#area${index})"/>
        <path stroke="${color}" stroke-width="2.6" d="${d}" fill="none" stroke-linecap="round"/>`;
    }
  });
  plot.innerHTML = svg + '<g id="guide"></g></svg><div class="tip" hidden role="status"></div>';
  const tip = plot.querySelector(".tip");
  let active = 0;
  function show(i) {
    active = Math.max(0, Math.min(n-1, i));
    const t = points[active], px = x(active);
    $("guide").innerHTML = `<path d="M${px} 0V${bottom}" stroke="#b1b5c5" stroke-dasharray="3 3"/>` +
      (bars ? "" : series.map((key, k) =>
        `<circle cx="${px}" cy="${y(+t[key])}" r="5" stroke="white" stroke-width="2" fill="${k ? "#eb7950" : "#0b9e83"}"/>`
      ).join(""));
    tip.innerHTML = `<b>${dates(t.from, t.to)} · ${code(data.asset)}</b>
      <div>Incoming <span>${amount(t.incoming)}</span></div><div>Outgoing <span>${amount(t.outgoing)}</span></div>`;
    tip.hidden = false;
    tip.style.left = Math.max(0, Math.min(width - tip.offsetWidth, px > width/2 ? px - tip.offsetWidth - 10 : px + 10)) + "px";
  }
  plot.onpointermove = e => {
    const ratio = (e.clientX - plot.getBoundingClientRect().left - left) / (right - left);
    show(bars ? Math.floor(ratio * n) : Math.round(ratio * (n - 1)));
  };
  plot.onkeydown = e => {
    if (["ArrowLeft", "ArrowRight"].includes(e.key)) show(active + (e.key === "ArrowRight" ? 1 : -1));
  };
  plot.onfocus = () => show(active);
  plot.onpointerleave = plot.onblur = () => { tip.hidden = true; $("guide").innerHTML = ""; };
}

function mix() {
  const total = data.mix.reduce((sum, item) => sum + item.count, 0);
  const items = data.mix.filter(m => m.count).sort((a, b) => b.count - a.count);
  if (items.length > 3) {
    items.splice(2, items.length, {asset: null, count: items.slice(2).reduce((s, m) => s + m.count, 0)});
  }
  let offset = 0, arcs = "", entries = "";
  items.forEach(({asset, count}, i) => {
    const color = ["#6354dc", "#24b59e", "#ffb559"][i];
    const share = count / total * 100;
    const gap = items.length === 1 ? 0 : Math.min(.7, share / 4);
    arcs += `<circle cx="80" cy="80" r="67" pathLength="100" stroke="${color}"
      stroke-dasharray="${share-gap} 100" stroke-dashoffset="-${offset + gap / 2}"/>`;
    offset += share;
    const duplicate = asset && data.mix.some(m => m.asset !== asset && code(m.asset) === code(asset));
    entries += `<button class="mix-entry" data-id="${asset || ""}" title="${asset || "See all assets"}">
      <span class="color" style="background:${color}"></span>
      <strong>${asset ? (duplicate ? label(asset) : code(asset)) : "Other"}</strong>
      <span>${count}</span><em>${share.toFixed(1)}%</em></button>`;
  });
  $("ring").innerHTML = `<svg viewBox="0 0 160 160" fill="none" stroke-width="20" aria-hidden="true">
    ${arcs || '<circle cx="80" cy="80" r="67" stroke="#f0f1f7"/>'}</svg>
    <div><strong>${total.toLocaleString("en-US")}</strong>Payments</div>`;
  $("mix").innerHTML = entries || '<p class="note">No payments in this range</p>';
  $("mix").querySelectorAll("button").forEach(b => b.onclick = () =>
    b.dataset.id ? selectAsset(b.dataset.id) : $("assets").showModal());
  $("asset-list").innerHTML = data.mix.map(({asset, count}) =>
    `<button class="asset-row" data-id="${asset}" aria-pressed="${asset === data.asset}">${code(asset)} · ${count}
    <code>${asset.split(":")[1] || "Stellar native asset"}</code></button>`).join("");
  $("asset-list").querySelectorAll("button").forEach(b => b.onclick = () => selectAsset(b.dataset.id));
}

function details(row) {
  const fields = {
    "Amount": row.amount + " " + row.asset_code,
    "Issuer": row.asset_issuer || "Native asset",
    "Direction": row.direction, "Counterparty": row.counterparty,
    "Time (UTC)": row.timestamp_utc, "Operation": row.type, "Operation ID": row.operation_id,
    "Transaction hash": row.transaction_hash,
  };
  $("fields").replaceChildren();
  for (const [k,v] of Object.entries(fields)) {
    const title = document.createElement("dt"), value = document.createElement("dd");
    title.textContent = k;
    value.textContent = v;
    $("fields").append(title, value);
  }
  $("detail").showModal();
}
function historyTable() {
  const rows = data.rows.filter(r => direction === "all" || r.direction === direction);
  rows.sort((a,b) => {
    const key = r => sortBy === "amount" ? BigInt(r.amount.replace(".", "")) : r.timestamp_utc;
    return order * (key(a) === key(b) ? 0 : key(a) < key(b) ? -1 : 1);
  });
  const first = page * pageSize, visible = rows.slice(first, first + pageSize);
  $("row-count").textContent = rows.length;
  $("history").innerHTML = visible.map(row => {
    const side = row.direction, incoming = side === "incoming";
    const type = row.type === "payment" ? "Payment" : "Path payment";
    return `<tr>
      <td><span class="side ${side}"><i>${icon(side)}</i>${incoming ? "Incoming" : "Outgoing"}</span></td>
      <td><code title="${row.counterparty}">${short(row.counterparty)}</code></td>
      <td>${type}</td>
      <td>${date(row.timestamp_utc.slice(0,10),true)}<small>${row.timestamp_utc.slice(11,16)}</small></td>
      <td class="amount ${side}">${incoming ? "+" : "−"}${amount(row.amount)}<small>${row.asset_code}</small></td>
      <td><button aria-label="View operation ${row.operation_id}"><i>${icon("right")}</i></button></td></tr>`;
  }).join("");
  [...$("history").children].forEach((el,i) => el.onclick = () => details(visible[i]));
  $("prev").disabled = page === 0;
  $("next").disabled = first + pageSize >= rows.length;
  $("showing").textContent = rows.length ? `${first + 1}–${first + visible.length} of ${rows.length} payments` : "0 payments";
  $("page").textContent = `${page + 1} / ${Math.ceil(rows.length / pageSize) || 1}`;
  $("empty").hidden = !!rows.length;
  for (const btn of $("directions").children) btn.setAttribute("aria-pressed", btn.dataset.direction === direction);
  for (const id of ["sort-date", "sort-amount"]) {
    const sorted = (id === "sort-date") === (sortBy === "timestamp_utc");
    $(id).parentNode.setAttribute("aria-sort", sorted ? (order === -1 ? "descending" : "ascending") : "none");
  }
}

function render() {
  const demo = data.source === "demo";
  pressed("demo", demo);
  pressed("live", !demo);
  $("address").textContent = short(data.address, 8);
  $("address").title = data.address;
  $("refresh").hidden = demo;
  $("source").textContent = demo ? "Demo account" : "Public account";
  $("asset").querySelector("span").textContent = label(data.asset);
  $("asset").title = data.asset;
  $("range").querySelector("span").textContent = dates(data.start, data.end);
  $("footnote").textContent = demo ? "Synthetic data · Offline demo · All times UTC" :
    `Public Horizon · ${data.scanned} operations scanned · All times UTC`;
  $("warning").hidden = !data.truncated;
  $("warning").textContent = `Scan limit reached (${data.scanned} operations). Older payments may be missing. Filters apply only to loaded data.`;
  page = 0;
  direction = "all";
  metrics();
  flow();
  mix();
  historyTable();
}

async function request(path, body, signal) {
  const res = await fetch("/api/" + path, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body), signal
  });
  if (!res.ok) throw new Error((await res.json()).error);
  return path === "csv" ? res.blob() : res.json();
}
function filters() {
  const {snapshot, asset, start, end} = data;
  return {snapshot, asset, start, end};
}
async function load(params, live = false) {
  currentRequest?.abort();
  const controller = currentRequest = new AbortController();
  $("lookup-error").textContent = "";
  $("error").hidden = true;
  $("load").disabled = live;
  $("load").textContent = live ? "Loading…" : "Analyze account";
  $("refresh").disabled = live;
  if (live && !$("connect").open) toast("Refreshing payments…");
  try {
    const result = await request(live ? "load" : "report", params, controller.signal);
    if (controller.signal.aborted) return;
    if (live) lastPages = params.pages;
    data = result;
    render();
    $("connect").close();
    $("account-input").value = "";
  } catch (e) {
    if (controller.signal.aborted) return;
    const target = $("connect").open ? $("lookup-error") : $("error");
    target.hidden = false;
    target.textContent = e instanceof TypeError ? "Cannot load data. Check the local server." : e.message;
  } finally {
    if (controller === currentRequest) {
      $("load").disabled = $("refresh").disabled = false;
      $("load").textContent = "Analyze account";
    }
  }
}

function selectAsset(asset) {
  $("assets").close();
  load({...filters(), asset});
}
function toggleExport(show) {
  $("formats").hidden = !show;
  $("export").setAttribute("aria-expanded", show);
}
async function download(format) {
  toggleExport(false);
  const {snapshot, ...report} = data;
  try {
    const blob = format === "csv" ? await request("csv", filters()) :
      new Blob([JSON.stringify(report, null, 2)], {type:"application/json"});
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `stellar-${report.source}-${code(report.asset)}-${report.start}-${report.end}.${format}`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  } catch (e) { toast(e.message); }
}

$("export").onclick = () => toggleExport($("formats").hidden);
$("csv").onclick = () => download("csv");
$("json").onclick = () => download("json");
document.addEventListener("click", e => { if (!e.target.closest(".exporter")) toggleExport(false); });
document.addEventListener("keydown", e => { if (e.key === "Escape") toggleExport(false); });
$("asset").onclick = () => $("assets").showModal();
$("range").onclick = () => {
  $("start").value = data.start;
  $("end").value = data.end;
  $("date-error").textContent = "";
  $("dates").showModal();
};
document.querySelectorAll("[data-days]").forEach(b => b.onclick = () => {
  const end = day(data.latest), days = Number(b.dataset.days);
  end.setUTCDate(end.getUTCDate() - days + 1);
  $("end").value = data.latest;
  $("start").value = days ? end.toISOString().slice(0, 10) : data.earliest;
});
$("date-form").onsubmit = e => {
  e.preventDefault();
  const start = $("start").value, end = $("end").value;
  if (start > end) {
    $("date-error").textContent = "Start date must be on or before end date.";
    return;
  }
  $("dates").close();
  load({...filters(), start, end});
};
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(data.address);
    toast("Address copied");
  } catch { toast(data.address); }
};
for (const mode of ["line", "bar"]) {
  $(mode).onclick = () => {
    chart = mode;
    pressed("line", chart === "line");
    pressed("bar", chart === "bar");
    flow();
  };
}
for (const b of $("directions").children) b.onclick = () => {
  direction = b.dataset.direction;
  page = 0;
  historyTable();
};
for (const [id, key] of [["sort-date", "timestamp_utc"], ["sort-amount", "amount"]]) {
  $(id).onclick = () => {
    order = sortBy === key ? -order : -1;
    sortBy = key;
    page = 0;
    historyTable();
  };
}
$("prev").onclick = () => { page--; historyTable(); };
$("next").onclick = () => { page++; historyTable(); };
document.querySelectorAll(".cancel").forEach(b => b.onclick = () => b.closest("dialog").close());
$("demo").onclick = () => load({snapshot:"demo"});
$("live").onclick = () => {
  $("lookup-error").textContent = "";
  $("account-input").value = data?.source === "horizon" ? data.address : "";
  $("connect").showModal();
};
$("refresh").onclick = () => load({address:data.address, pages:lastPages}, true);
$("connect").onclose = () => {
  currentRequest?.abort();
  $("account-input").value = "";
};
$("lookup").onsubmit = e => {
  e.preventDefault();
  load({address:$("account-input").value.trim(), pages:Number($("pages").value)}, true);
};
new ResizeObserver(flow).observe($("plot"));
load({snapshot:"demo"});
