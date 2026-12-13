// Himal Siren static demo. All data comes from data/demo.json, built from results/ by
// `make demo` (src/himal_siren/demo/build.py). Nothing here is hard-coded.
const LEVEL_COLORS = { NORMAL: "#3a7d44", WATCH: "#c9a227", WARNING: "#d9822b", EVACUATE: "#c0392b" };
const RTL = new Set(["ur", "ps"]);
const LANG_NAMES = { en: "English", ne: "Nepali", ur: "Urdu", ps: "Pashto" };
let D = null;

document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("active", x === b));
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "map" && window._map) setTimeout(() => window._map.invalidateSize(), 50);
});

fetch("data/demo.json").then(r => r.json()).then(d => { D = d; init(); });

function init() {
  const dt = document.getElementById("draftTag"); if (dt) dt.style.display = D.draft ? "inline" : "none";
  renderMap(); setupReplay(); setupEdge(); renderValidation();
  const tab = new URLSearchParams(location.search).get("tab");
  if (tab) document.querySelector(`nav button[data-tab=${tab}]`)?.click();
}

// ---------------- map ----------------
function renderMap() {
  document.getElementById("mapDate").textContent = D.map_date;
  const map = L.map("map").setView([31.2, 79.5], 5);
  window._map = map;
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap contributors", maxZoom: 12 }).addTo(map);
  const rows = ["<tr><th>Basin</th><th>Country</th><th>P(exceed 2-yr, 1 to 3 d)</th><th>Level</th></tr>"];
  D.basins.forEach(b => {
    L.circleMarker([b.lat, b.lon], { radius: 9, color: "#fff", weight: 2, fillColor: LEVEL_COLORS[b.level], fillOpacity: .95 })
      .addTo(map).bindPopup(`<b>${b.river} at ${b.station}</b><br>${b.country}<br>P(exceed) ${b.prob.toFixed(2)}<br>Level: ${b.level}`);
    rows.push(`<tr><td>${b.river} at ${b.station}</td><td>${b.country}</td><td>${b.prob.toFixed(2)}</td><td><span class="badge" style="background:${LEVEL_COLORS[b.level]}">${b.level}</span></td></tr>`);
  });
  document.getElementById("basinTable").innerHTML = rows.join("");
}

// ---------------- generic chart ----------------
function chart(svg, opts) {
  // opts: {x: [labels], series: [{y:[], color, width, dash, label}], band: {lo:[], hi:[], color}, hline: {y, color, label},
  //        bars: {y:[], color, label}, cursor: idx, vlines: [{i, color, label}], ylabel}
  const W = 640, H = 340, m = { l: 52, r: 14, t: 14, b: 48 };
  const n = opts.x.length;
  const vals = [];
  opts.series.forEach(s => s.y.forEach(v => v != null && vals.push(v)));
  if (opts.band) opts.band.hi.forEach(v => v != null && vals.push(v));
  if (opts.hline) vals.push(opts.hline.y);
  const ymax = Math.max(...vals) * 1.08, ymin = Math.min(0, Math.min(...vals));
  const X = i => m.l + (W - m.l - m.r) * i / Math.max(1, n - 1);
  const Y = v => H - m.b - (H - m.t - m.b) * (v - ymin) / (ymax - ymin);
  let s = "";
  for (let k = 0; k <= 4; k++) { const v = ymin + (ymax - ymin) * k / 4; s += `<line class="gridl" x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text class="lbl" x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${v >= 100 ? v.toFixed(0) : v.toFixed(2)}</text>`; }
  if (opts.bars) {
    const bmax = Math.max(...opts.bars.y.filter(v => v != null), 1e-9);
    const bh = (H - m.t - m.b) * 0.3;
    opts.bars.y.forEach((v, i) => { if (v) s += `<rect x="${X(i) - 1.5}" y="${m.t}" width="3" height="${bh * v / bmax}" fill="${opts.bars.color}" opacity=".55"/>`; });
    s += `<text class="lbl" x="${W - m.r}" y="${m.t + 10}" text-anchor="end">${opts.bars.label} (max ${bmax.toFixed(1)})</text>`;
  }
  if (opts.band) {
    let p = "";
    opts.band.hi.forEach((v, i) => { if (v != null) p += `${p ? "L" : "M"}${X(i)},${Y(v)}`; });
    for (let i = n - 1; i >= 0; i--) if (opts.band.lo[i] != null) p += `L${X(i)},${Y(opts.band.lo[i])}`;
    if (p) s += `<path d="${p}Z" fill="${opts.band.color}" opacity=".45"/>`;
  }
  if (opts.hline) s += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(opts.hline.y)}" y2="${Y(opts.hline.y)}" stroke="${opts.hline.color}" stroke-dasharray="5,4"/><text class="lbl" x="${m.l + 4}" y="${Y(opts.hline.y) - 4}" fill="${opts.hline.color}">${opts.hline.label}</text>`;
  opts.series.forEach(se => {
    let p = "";
    se.y.forEach((v, i) => { if (v != null) p += `${p && se.y[i - 1] != null ? "L" : "M"}${X(i)},${Y(v)}`; });
    s += `<path d="${p}" fill="none" stroke="${se.color}" stroke-width="${se.width || 1.6}" ${se.dash ? `stroke-dasharray="${se.dash}"` : ""}/>`;
  });
  (opts.vlines || []).forEach(v => { s += `<line x1="${X(v.i)}" x2="${X(v.i)}" y1="${m.t}" y2="${H - m.b}" stroke="${v.color}" stroke-width="2"/><text class="lbl" x="${X(v.i) + 3}" y="${m.t + 24}" fill="${v.color}">${v.label}</text>`; });
  if (opts.cursor != null) s += `<line x1="${X(opts.cursor)}" x2="${X(opts.cursor)}" y1="${m.t}" y2="${H - m.b}" stroke="#0f2236" stroke-width="1.2" stroke-dasharray="2,2"/>`;
  s += `<line class="axis" x1="${m.l}" x2="${W - m.r}" y1="${H - m.b}" y2="${H - m.b}"/>`;
  const step = Math.max(1, Math.floor(n / 6));
  for (let i = 0; i < n; i += step) s += `<text class="lbl" x="${X(i)}" y="${H - m.b + 16}" text-anchor="middle">${opts.x[i]}</text>`;
  s += `<text class="lbl" transform="rotate(-90)" x="${-(H - m.b) / 2 - 20}" y="14" text-anchor="middle">${opts.ylabel || ""}</text>`;
  let lx = m.l + 6;
  opts.series.concat(opts.band ? [{ color: opts.band.color, label: opts.band.label }] : []).forEach(se => {
    if (!se.label) return;
    s += `<rect x="${lx}" y="${H - 18}" width="12" height="4" fill="${se.color}"/><text class="lbl" x="${lx + 16}" y="${H - 13}">${se.label}</text>`;
    lx += 22 + se.label.length * 5.6;
  });
  svg.innerHTML = s;
}

function renderMsgs(el, msgs, key) {
  // only rebuild when the alert changes, so the fade-in does not restart on every slider step
  if (key !== undefined && el.dataset.key === String(key)) return;
  if (key !== undefined) el.dataset.key = String(key);
  el.innerHTML = (msgs || []).map(m => `<div class="msg ${RTL.has(m.lang) ? "rtl" : ""}"><div class="lang">${LANG_NAMES[m.lang] || m.lang}</div>${m.text}${m.review_status && m.review_status !== "final draft" ? `<div class="review">${m.review_status}</div>` : ""}</div>`).join("");
}

function player(slider, btn, onStep, ms) {
  let timer = null;
  btn.onclick = () => {
    if (timer) { clearInterval(timer); timer = null; btn.textContent = "▶ Play"; return; }
    if (+slider.value >= +slider.max) slider.value = 0;
    btn.textContent = "❚❚ Pause";
    timer = setInterval(() => { if (+slider.value >= +slider.max) { clearInterval(timer); timer = null; btn.textContent = "▶ Play"; return; } slider.value = +slider.value + 1; onStep(); }, ms);
  };
  slider.oninput = onStep;
}

// ---------------- event replay (daily, real model outputs) ----------------
function setupReplay() {
  const sel = document.getElementById("replaySel"), slider = document.getElementById("replaySlider");
  Object.entries(D.replays).forEach(([k, r]) => sel.add(new Option(r.title, k)));
  const draw = () => {
    const r = D.replays[sel.value], i = +slider.value;
    document.getElementById("replayNote").textContent = r.note;
    document.getElementById("replayDate").textContent = r.days[i].date;
    const lvl = r.days[i].level;
    const el = document.getElementById("replayLevel"); el.className = "level " + lvl; el.textContent = lvl;
    let last = null; r.transitions.forEach(t => { if (t.i <= i) last = t; });
    renderMsgs(document.getElementById("replayMsgs"), last ? last.messages : [], sel.value + ":" + (last ? last.i : -1));
    chart(document.getElementById("replayChart"), {
      x: r.days.map(d => d.date.slice(5)), ylabel: "discharge m3/s (GloFAS)",
      series: [{ y: r.days.map((d, j) => j <= i ? d.q_obs : null), color: "#111", width: 2, label: "observed (GloFAS)" },
               { y: r.days.map(d => d.q50), color: "#1f4e79", dash: "4,3", label: "forecast median, 1 day ahead" }],
      band: { lo: r.days.map(d => d.lo), hi: r.days.map(d => d.hi), color: "#9dc3e6", label: "80% band" },
      hline: { y: r.q2, color: "#c0392b", label: "2-year flood level" },
      bars: { y: r.days.map(d => d.rain), color: "#5b9bd5", label: "catchment rain mm/day" },
      cursor: i, vlines: r.first_alert_i != null ? [{ i: r.first_alert_i, color: "#d9822b", label: "first alert" }] : []
    });
  };
  sel.onchange = () => { slider.max = D.replays[sel.value].days.length - 1; slider.value = 0; draw(); };
  player(slider, document.getElementById("replayPlay"), draw, 450);
  sel.onchange();
}

// ---------------- edge replay (15-min, SYNTHETIC) ----------------
function setupEdge() {
  const sel = document.getElementById("edgeSel"), slider = document.getElementById("edgeSlider");
  Object.entries(D.edge).forEach(([k, r]) => sel.add(new Option(r.title, k)));
  const pill = (id, up, txtUp, txtDown) => { const e = document.getElementById(id); e.className = "pill " + (up ? "up" : "down"); e.textContent = up ? txtUp : txtDown; };
  const draw = () => {
    const r = D.edge[sel.value], i = +slider.value, s = r.series[i];
    document.getElementById("edgeNote").textContent = r.note;
    document.getElementById("edgeTime").textContent = s.t + " UTC";
    pill("cloudState", s.cloud_up, "cloud up", "cloud DOWN");
    pill("meshState", s.mesh_up, "mesh up", "mesh DOWN");
    pill("nodeU", s.read_u != null, "upstream node reporting", "upstream node SILENT");
    const el = document.getElementById("edgeLevel"); el.className = "level " + s.level; el.textContent = s.level;
    document.getElementById("edgeMode").textContent = "mode " + s.mode.replace(/_/g, " ");
    let last = null; r.transitions.forEach(t => { if (t.i <= i) last = t; });
    renderMsgs(document.getElementById("edgeMsgs"), last ? last.messages : [], sel.value + ":" + (last ? last.i : -1));
    chart(document.getElementById("edgeChart"), {
      x: r.series.map(d => d.t.slice(5)), ylabel: "river stage m (SYNTHETIC)",
      series: [{ y: r.series.map((d, j) => j <= i ? d.stage_d : null), color: "#111", width: 2, label: "village stage" },
               { y: r.series.map((d, j) => j <= i ? d.read_u : null), color: "#7f7f7f", label: "upstream node readings" }],
      hline: { y: r.danger_stage_m, color: "#c0392b", label: "danger level" },
      bars: { y: r.series.map(d => d.rain), color: "#5b9bd5", label: "rain mm/h (ERA5)" },
      cursor: i
    });
  };
  sel.onchange = () => { slider.max = D.edge[sel.value].series.length - 1; slider.value = 0; draw(); };
  player(slider, document.getElementById("edgePlay"), draw, 120);
  sel.onchange();
}

// ---------------- validation ----------------
function fmt(v, k = 2) { return v == null ? "n/a" : (typeof v === "number" ? v.toFixed(k) : v); }
function renderValidation() {
  const v = D.validation, el = document.getElementById("validation");
  let h = `<div class="cards">` + v.cards.map(c => `<div class="card"><div class="k">${c.label}</div><div class="v">${c.value}</div><div class="ci">${c.ci || ""}</div></div>`).join("") + `</div>`;
  v.tables.forEach(t => {
    h += `<h3>${t.title}</h3><table class="tbl"><tr>${t.columns.map(c => `<th>${c}</th>`).join("")}</tr>` +
      t.rows.map(r => `<tr>${r.map(x => `<td>${x}</td>`).join("")}</tr>`).join("") + `</table>`;
    if (t.note) h += `<p class="note">${t.note}</p>`;
  });
  v.figures.forEach(f => { h += `<h3>${f.title}</h3><img src="${f.src}" style="max-width:100%;border:1px solid #d9e0e7;border-radius:8px">`; });
  el.innerHTML = h;
}
