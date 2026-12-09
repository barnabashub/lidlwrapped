/* Lidl Wrapped – minden statisztika a böngészőben számolódik a data.js-ből. */
(() => {
  "use strict";

  // ------------------------------------------------------------------ segédek
  const $ = (sel, root = document) => root.querySelector(sel);
  const nf0 = new Intl.NumberFormat("hu-HU", { maximumFractionDigits: 0 });
  const nf1 = new Intl.NumberFormat("hu-HU", { maximumFractionDigits: 1 });
  const nf2 = new Intl.NumberFormat("hu-HU", { maximumFractionDigits: 2 });
  const ft = (v) => `${nf0.format(Math.round(v || 0))} Ft`;
  const ftShort = (v) => (Math.abs(v) >= 1e6 ? `${nf1.format(v / 1e6)} M Ft` : Math.abs(v) >= 1e4 ? `${nf0.format(v / 1e3)} e Ft` : ft(v));
  const num = (v) => nf0.format(v || 0);
  const pct = (v) => `${nf1.format((v || 0) * 100)}%`;
  const qtyFmt = (q, unit) => (unit === "kg" ? `${nf2.format(q)} kg` : `${nf0.format(q)} db`);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const sum = (arr, f = (x) => x) => arr.reduce((a, x) => a + (f(x) || 0), 0);
  const groupBy = (arr, keyFn) => { const m = new Map(); for (const x of arr) { const k = keyFn(x); if (!m.has(k)) m.set(k, []); m.get(k).push(x); } return m; };
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const MONTHS = ["január", "február", "március", "április", "május", "június", "július", "augusztus", "szeptember", "október", "november", "december"];
  const MONTHS_SHORT = ["jan", "feb", "már", "ápr", "máj", "jún", "júl", "aug", "szep", "okt", "nov", "dec"];
  const DAYS = ["hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap"];
  const DAYS_SHORT = ["H", "K", "Sze", "Cs", "P", "Szo", "V"];
  const fmtDate = (d) => `${d.getFullYear()}. ${MONTHS[d.getMonth()]} ${d.getDate()}.`;
  const fmtDateTime = (d) => `${fmtDate(d)} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  const dayKey = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const DEPOSIT = "Betétdíj, göngyöleg";

  // ------------------------------------------------------------------ adatok
  const D = window.LIDL_DATA;
  const main = $("#main");
  if (!D || !D.receipts || !D.receipts.length) {
    main.innerHTML = `<div class="empty-state"><h2>Még nincs adat 🛒</h2>
      <p>Futtasd a projekt gyökerében:</p>
      <pre>python -m lidlwrapped demo      # kipróbáláshoz demó adatokkal\npython -m lidlwrapped fetch     # saját Lidl Plus nyugták letöltése\npython -m lidlwrapped build</pre>
      <p>majd töltsd újra ezt az oldalt.</p></div>`;
    return;
  }
  const CATS = D.categories || {};
  const icon = (c) => (CATS[c] && CATS[c].icon) || "•";
  const isFood = (c) => (CATS[c] ? CATS[c].food : true);

  const ALL = D.receipts.map((r) => {
    const dt = new Date(r.date);
    const items = r.items.map((it) => ({
      ...it,
      key: it.name.toLowerCase().replace(/\s+/g, " ").trim(),
      deposit: it.cat === DEPOSIT,
      pieces: it.unit === "kg" ? 1 : Math.max(0, it.qty),
    }));
    return { ...r, dt, year: dt.getFullYear(), month: dt.getMonth(), wd: (dt.getDay() + 6) % 7, hour: dt.getHours(), day: dayKey(dt), items };
  });
  const YEARS = [...new Set(ALL.map((r) => r.year))].sort();

  const state = { year: YEARS[YEARS.length - 1], tab: "overview", cat: null };
  const charts = {};

  // ------------------------------------------------------------------ szűrt nézet + aggregátumok (cache-elve évenként)
  const cache = new Map();
  function scope(year = state.year) {
    if (cache.has(year)) return cache.get(year);
    const receipts = year === "all" ? ALL : ALL.filter((r) => r.year === year);
    const items = receipts.flatMap((r) => r.items.map((it) => ({ ...it, r })));
    const goods = items.filter((it) => !it.deposit);
    // termékek
    const prodMap = new Map();
    for (const it of goods) {
      let p = prodMap.get(it.key);
      if (!p) { p = { key: it.key, name: it.name, cat: it.cat, sub: it.sub, unit: it.unit, pieces: 0, kg: 0, lines: 0, receipts: new Set(), net: 0, gross: 0, discount: 0, hist: [] }; prodMap.set(it.key, p); }
      p.lines++; p.receipts.add(it.r.id); p.net += it.net; p.gross += it.gross; p.discount += it.discount;
      if (it.unit === "kg") p.kg += it.qty; else p.pieces += it.qty;
      p.hist.push({ dt: it.r.dt, unitPrice: it.unitPrice, qty: it.qty, unit: it.unit, net: it.net, rid: it.r.id });
    }
    const products = [...prodMap.values()].map((p) => {
      const prices = p.hist.map((h) => h.unitPrice).filter((x) => x > 0);
      p.count = p.receipts.size;
      p.minPrice = prices.length ? Math.min(...prices) : 0;
      p.maxPrice = prices.length ? Math.max(...prices) : 0;
      p.avgPrice = p.unit === "kg" ? (p.kg ? p.gross / p.kg : 0) : (p.pieces ? p.gross / p.pieces : 0);
      p.hist.sort((a, b) => a.dt - b.dt);
      p.first = p.hist[0].dt; p.last = p.hist[p.hist.length - 1].dt;
      return p;
    });
    // kategóriák
    const catMap = new Map();
    for (const it of items) {
      let c = catMap.get(it.cat);
      if (!c) { c = { cat: it.cat, net: 0, pieces: 0, kg: 0, lines: 0, products: new Set(), subs: new Map(), months: new Array(12).fill(0), discount: 0 }; catMap.set(it.cat, c); }
      c.net += it.net; c.lines++; c.products.add(it.key); c.discount += it.discount;
      if (it.unit === "kg") c.kg += it.qty; else c.pieces += it.qty;
      c.months[it.r.month] += it.net;
      const s = c.subs.get(it.sub) || { sub: it.sub, net: 0, pieces: 0, kg: 0, products: new Set() };
      s.net += it.net; s.products.add(it.key); if (it.unit === "kg") s.kg += it.qty; else s.pieces += it.qty;
      c.subs.set(it.sub, s);
    }
    const categories = [...catMap.values()].sort((a, b) => b.net - a.net);
    const total = sum(receipts, (r) => r.total);
    const res = { receipts, items, goods, products, categories, total };
    cache.set(year, res);
    return res;
  }

  // ------------------------------------------------------------------ chart.js alapbeállítások
  function palette() {
    return {
      series: [1, 2, 3, 4, 5, 6, 7, 8].map((i) => css(`--s${i}`)),
      other: css("--other"), ink: css("--ink"), ink2: css("--ink-2"), grid: css("--grid"), axis: css("--axis"), surface: css("--surface"),
      seq: [0, 1, 2, 3, 4, 5, 6].map((i) => css(`--seq-${i}`)),
    };
  }
  let P = palette();
  function setChartDefaults() {
    P = palette();
    Chart.defaults.font.family = css("--font");
    Chart.defaults.font.size = 12;
    Chart.defaults.color = P.ink2;
    Chart.defaults.borderColor = P.grid;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.plugins.legend.display = false;
    Chart.defaults.plugins.tooltip.backgroundColor = P.surface;
    Chart.defaults.plugins.tooltip.titleColor = P.ink2;
    Chart.defaults.plugins.tooltip.bodyColor = P.ink;
    Chart.defaults.plugins.tooltip.borderColor = P.axis;
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.bodyFont = { weight: "600", size: 13 };
    Chart.defaults.plugins.tooltip.boxWidth = 10; Chart.defaults.plugins.tooltip.boxHeight = 2;
    Chart.defaults.elements.bar.borderRadius = 4;
    Chart.defaults.elements.bar.borderSkipped = "start";
    Chart.defaults.elements.line.borderWidth = 2;
    Chart.defaults.elements.point.radius = 0;
    Chart.defaults.elements.point.hoverRadius = 5;
    Chart.defaults.interaction.mode = "index";
    Chart.defaults.interaction.intersect = false;
  }
  setChartDefaults();
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { setChartDefaults(); render(); });

  function chart(id, cfg) {
    if (charts[id]) charts[id].destroy();
    const cv = document.getElementById(id);
    if (!cv) return null;
    charts[id] = new Chart(cv, cfg);
    return charts[id];
  }
  const ftTick = { callback: (v) => ftShort(v) };
  const axisX = (extra = {}) => ({ grid: { display: false }, border: { color: P.axis }, ...extra });
  const axisY = (extra = {}) => ({ grid: { color: P.grid }, border: { display: false }, ticks: ftTick, beginAtZero: true, ...extra });
  const ftTooltip = (labelFn) => ({ callbacks: { label: labelFn || ((c) => ` ${ft(c.parsed.y ?? c.parsed)}`) } });

  function barH(id, labels, values, { color, onClick, fmt = ft, tooltipExtra } = {}) {
    return chart(id, {
      type: "bar",
      data: { labels, datasets: [{ data: values, backgroundColor: color || P.series[0], maxBarThickness: 22, categoryPercentage: 0.85, barPercentage: 0.9 }] },
      options: {
        indexAxis: "y",
        interaction: { mode: "nearest", axis: "y", intersect: false },
        scales: {
          x: { grid: { color: P.grid }, border: { display: false }, ticks: { callback: (v) => (fmt === ft ? ftShort(v) : nf0.format(v)) }, beginAtZero: true },
          y: { grid: { display: false }, border: { color: P.axis }, ticks: { color: P.ink, autoSkip: false, callback: function (v) { const l = this.getLabelForValue(v); return l.length > 30 ? l.slice(0, 29) + "…" : l; } } },
        },
        plugins: { tooltip: { callbacks: { label: (c) => ` ${fmt(c.parsed.x)}${tooltipExtra ? tooltipExtra(c.dataIndex) : ""}` } } },
        onClick: onClick ? (e, els) => { if (els.length) onClick(els[0].index); } : undefined,
        onHover: onClick ? (e, els) => { e.native.target.style.cursor = els.length ? "pointer" : "default"; } : undefined,
      },
    });
  }

  // ------------------------------------------------------------------ saját tooltip (hőtérképekhez)
  const tip = $("#tip");
  function showTip(e, html) { tip.innerHTML = html; tip.style.display = "block"; const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8); const y = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8); tip.style.left = `${x}px`; tip.style.top = `${y}px`; }
  function hideTip() { tip.style.display = "none"; }
  document.addEventListener("pointermove", (e) => { const t = e.target.closest("[data-tip]"); if (t) showTip(e, t.dataset.tip); else hideTip(); });

  // ------------------------------------------------------------------ modal
  const modalBg = $("#modalBg");
  function openModal(html, after) { $("#modalBody").innerHTML = html; modalBg.classList.add("open"); document.body.style.overflow = "hidden"; if (after) after(); }
  function closeModal() { modalBg.classList.remove("open"); document.body.style.overflow = ""; if (charts.modalChart) { charts.modalChart.destroy(); delete charts.modalChart; } }
  $("#modalClose").onclick = closeModal;
  modalBg.addEventListener("click", (e) => { if (e.target === modalBg) closeModal(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

  // ------------------------------------------------------------------ általános, rendezhető, lapozható táblázat
  function table(container, columns, rows, { sortKey, sortDir = -1, pageSize = 50, onRow } = {}) {
    let key = sortKey || columns[0].key, dir = sortDir, page = 0;
    function draw() {
      const col = columns.find((c) => c.key === key);
      const val = col.sort || ((r) => r[key]);
      const sorted = [...rows].sort((a, b) => { const x = val(a), y = val(b); return (typeof x === "string" ? x.localeCompare(y, "hu") : x - y) * dir; });
      const pages = Math.max(1, Math.ceil(sorted.length / pageSize));
      page = Math.min(page, pages - 1);
      const slice = sorted.slice(page * pageSize, (page + 1) * pageSize);
      container.innerHTML = `<div class="tbl-wrap"><table class="data"><thead><tr>${columns.map((c) => `<th data-k="${c.key}" class="${c.num ? "num" : ""}">${esc(c.label)} <span class="arrow">${c.key === key ? (dir < 0 ? "▼" : "▲") : ""}</span></th>`).join("")}</tr></thead>
        <tbody>${slice.map((r, i) => `<tr data-i="${i}" class="${onRow ? "clickable" : ""}">${columns.map((c) => `<td class="${c.num ? "num" : ""}">${c.html ? c.html(r) : esc(c.fmt ? c.fmt(r[c.key], r) : r[c.key])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
        <div class="pager"><span>${num(sorted.length)} sor</span>${pages > 1 ? `<button data-p="-1" ${page === 0 ? "disabled" : ""}>‹</button><span>${page + 1} / ${pages}</span><button data-p="1" ${page >= pages - 1 ? "disabled" : ""}>›</button>` : ""}</div>`;
      container.querySelectorAll("th").forEach((th) => (th.onclick = () => { if (key === th.dataset.k) dir = -dir; else { key = th.dataset.k; dir = columns.find((c) => c.key === key).num ? -1 : 1; } draw(); }));
      container.querySelectorAll("[data-p]").forEach((b) => (b.onclick = () => { page += +b.dataset.p; draw(); }));
      if (onRow) container.querySelectorAll("tbody tr").forEach((tr) => (tr.onclick = () => onRow(slice[+tr.dataset.i])));
    }
    draw();
  }

  // ------------------------------------------------------------------ közös építőelemek
  const kpi = (label, value, sub = "") => `<div class="card kpi"><div class="label">${label}</div><div class="value" title="${esc(value)}">${value}</div>${sub ? `<div class="sub">${sub}</div>` : ""}</div>`;
  const card = (title, hint, body, cls = "") => `<div class="card ${cls}"><h3>${title}</h3>${hint ? `<p class="hint">${hint}</p>` : ""}${body}</div>`;
  const canvas = (id, cls = "") => `<div class="chart-box ${cls}"><canvas id="${id}" role="img" aria-label="grafikon"></canvas></div>`;
  const rankList = (rows, fmtVal, { clickable } = {}) => `<ol class="rank">${rows.map((r, i) => `<li class="${clickable ? "clickable" : ""}" data-i="${i}"><span class="nm" title="${esc(r.title || r.name)}">${r.label || esc(r.name)}</span><span class="val">${fmtVal(r)}</span></li>`).join("")}</ol>`;
  const periodTxt = () => (state.year === "all" ? "Összesen" : `${state.year}`);
  const prevYear = () => (state.year !== "all" && YEARS.includes(state.year - 1) ? state.year - 1 : null);
  function deltaHtml(cur, prev, { goodWhenDown = true } = {}) {
    if (!prev) return "";
    const d = (cur - prev) / prev;
    const up = d > 0;
    const cls = up === goodWhenDown ? "delta-up" : "delta-down";
    return `<span class="${cls}">${up ? "▲" : "▼"} ${pct(Math.abs(d))}</span> vs. ${state.year - 1}`;
  }

  function onProductClick(container, rows) {
    container.querySelectorAll(".rank li.clickable").forEach((li) => (li.onclick = () => productModal(rows[+li.dataset.i].key)));
  }

  // ------------------------------------------------------------------ tények (szöveges riport)
  function longestGap(receipts) {
    const days = [...new Set(receipts.map((r) => r.day))].sort();
    let best = { len: 0 };
    for (let i = 1; i < days.length; i++) {
      const len = Math.round((new Date(days[i]) - new Date(days[i - 1])) / 864e5) - 1;
      if (len > best.len) best = { len, from: new Date(days[i - 1]), to: new Date(days[i]) };
    }
    let streak = { len: days.length ? 1 : 0, end: days[0] }, cur = 1;
    for (let i = 1; i < days.length; i++) {
      cur = Math.round((new Date(days[i]) - new Date(days[i - 1])) / 864e5) === 1 ? cur + 1 : 1;
      if (cur > streak.len) streak = { len: cur, end: days[i] };
    }
    return { gap: best, streak, days: days.length };
  }

  function priceChanges(products) {
    const out = [];
    for (const p of products) {
      const h = p.hist.filter((x) => x.unitPrice > 0);
      if (h.length < 3) continue;
      if ((h[h.length - 1].dt - h[0].dt) / 864e5 < 60) continue;
      const k = Math.max(1, Math.floor(h.length / 4));
      const first = sum(h.slice(0, k), (x) => x.unitPrice) / k;
      const last = sum(h.slice(-k), (x) => x.unitPrice) / k;
      out.push({ ...p, firstPrice: first, lastPrice: last, change: (last - first) / first });
    }
    return out.sort((a, b) => b.change - a.change);
  }

  function facts(S) {
    const R = S.receipts;
    const out = [];
    if (!R.length) return out;
    const weeks = state.year === "all" ? Math.max(1, (R[R.length - 1].dt - R[0].dt) / 6048e5) : (state.year === new Date().getFullYear() ? Math.max(1, (new Date() - new Date(state.year, 0, 1)) / 6048e5) : 52.14);
    const pieces = sum(S.goods, (i) => i.pieces);
    const kg = sum(S.goods.filter((i) => i.unit === "kg"), (i) => i.qty);
    out.push(["🛒", `<b>${num(R.length)}</b> alkalommal vásároltál, összesen <b>${ft(S.total)}</b> értékben – ez átlagosan <b>${ft(S.total / R.length)}</b> kosaranként és <b>${ft(S.total / weeks)}</b> hetente.`]);
    out.push(["📦", `<b>${num(pieces)}</b> terméket tettél a kosárba (<b>${num(S.products.length)}</b> különbözőt), plusz <b>${nf1.format(kg)} kg</b> mérlegelt árut.`]);
    const byCount = [...S.products].sort((a, b) => b.count - a.count)[0];
    if (byCount) out.push(["❤️", `Kedvenc terméked: <b>${esc(byCount.name)}</b> – <b>${num(byCount.count)}</b> vásárlásnál volt a kosárban, összesen ${qtyFmt(byCount.unit === "kg" ? byCount.kg : byCount.pieces, byCount.unit)}.`]);
    const bySpend = [...S.products].sort((a, b) => b.net - a.net)[0];
    if (bySpend) out.push(["💰", `A legtöbb pénz erre ment: <b>${esc(bySpend.name)}</b> – <b>${ft(bySpend.net)}</b>.`]);
    const topCat = S.categories.filter((c) => c.cat !== DEPOSIT)[0];
    if (topCat) out.push([icon(topCat.cat), `A legnagyobb kategória: <b>${esc(topCat.cat)}</b> – ${ft(topCat.net)}, a költés <b>${pct(topCat.net / S.total)}</b>-a.`]);
    const biggest = [...R].sort((a, b) => b.total - a.total)[0];
    out.push(["🏆", `Legnagyobb bevásárlásod: <b>${fmtDate(biggest.dt)}</b> – <b>${ft(biggest.total)}</b>, ${num(biggest.items.filter((i) => !i.deposit).length)} tétel.`]);
    const priciest = [...S.goods].sort((a, b) => b.unitPrice - a.unitPrice)[0];
    if (priciest) out.push(["💎", `A legdrágább dolog, amit vettél: <b>${esc(priciest.name)}</b> – <b>${ft(priciest.unitPrice)}</b>${priciest.unit === "kg" ? "/kg" : ""} (${fmtDate(priciest.r.dt)}).`]);
    const wd = groupBy(R, (r) => r.wd); const favWd = [...wd.entries()].sort((a, b) => b[1].length - a[1].length)[0];
    const hr = groupBy(R, (r) => r.hour); const favHr = [...hr.entries()].sort((a, b) => b[1].length - a[1].length)[0];
    out.push(["📅", `Kedvenc vásárlónapod a <b>${DAYS[favWd[0]]}</b> (${num(favWd[1].length)} alkalom), kedvenc idősávod <b>${favHr[0]}–${favHr[0] + 1} óra</b>.`]);
    const months = new Array(12).fill(0); R.forEach((r) => (months[r.month] += r.total));
    const mMax = months.indexOf(Math.max(...months));
    const activeMonths = months.filter((m) => m > 0);
    const mMin = months.indexOf(Math.min(...activeMonths));
    out.push(["📈", `A legköltősebb hónap: <b>${MONTHS[mMax]}</b> (${ft(months[mMax])}); a legtakarékosabb: <b>${MONTHS[mMin]}</b> (${ft(months[mMin])}).`]);
    const g = longestGap(R);
    if (g.gap.len > 0) out.push(["🏖️", `Leghosszabb Lidl-mentes időszakod: <b>${g.gap.len} nap</b> (${fmtDate(g.gap.from)} → ${fmtDate(g.gap.to)}).`]);
    if (g.streak.len > 1) out.push(["🔥", `Leghosszabb sorozatod: <b>${g.streak.len} egymást követő nap</b> vásárlás. Összesen ${num(g.days)} különböző napon jártál a boltban.`]);
    const early = [...R].sort((a, b) => a.hour * 60 + a.dt.getMinutes() - (b.hour * 60 + b.dt.getMinutes()))[0];
    const late = [...R].sort((a, b) => b.hour * 60 + b.dt.getMinutes() - (a.hour * 60 + a.dt.getMinutes()))[0];
    out.push(["⏰", `Legkorábbi vásárlás: <b>${early.dt.toTimeString().slice(0, 5)}</b> (${fmtDate(early.dt)}), legkésőbbi: <b>${late.dt.toTimeString().slice(0, 5)}</b> (${fmtDate(late.dt)}).`]);
    const disc = sum(S.items, (i) => i.discount);
    if (disc > 0) out.push(["🏷️", `Kedvezményekkel és kuponokkal <b>${ft(disc)}</b>-ot spóroltál (${num(sum(R, (r) => r.couponsUsed))} beváltott Lidl Plus kupon).`]);
    const food = sum(S.items.filter((i) => isFood(i.cat)), (i) => i.net);
    out.push(["🥗", `A kosarad <b>${pct(food / S.total)}</b>-a élelmiszer, a maradék háztartás, drogéria és nonfood.`]);
    const nonfood = S.categories.find((c) => c.cat === "Nonfood");
    if (nonfood) out.push(["🛠️", `A „középső sorból” (nonfood akciók) <b>${num(nonfood.pieces)}</b> dolgot vettél <b>${ft(nonfood.net)}</b> értékben.`]);
    const pc = priceChanges(S.products);
    if (pc.length && pc[0].change > 0.03) out.push(["📊", `Legnagyobb drágulás: <b>${esc(pc[0].name)}</b> – ${ft(pc[0].firstPrice)} → ${ft(pc[0].lastPrice)} (<span class="delta-up">+${pct(pc[0].change)}</span>).`]);
    const dep = S.items.filter((i) => i.deposit && i.sub === "Betétdíj");
    if (dep.length) {
      const paid = sum(dep.filter((i) => i.net > 0), (i) => i.net), back = -sum(dep.filter((i) => i.net < 0), (i) => i.net);
      out.push(["♻️", `Betétdíjként <b>${ft(paid)}</b>-ot fizettél ki, és <b>${ft(back)}</b>-ot kaptál vissza visszaváltásból (${pct(paid ? back / paid : 0)}).`]);
    }
    const stores = groupBy(R, (r) => r.store.name);
    if (stores.size > 1) { const fav = [...stores.entries()].sort((a, b) => b[1].length - a[1].length)[0]; out.push(["📍", `<b>${stores.size}</b> különböző Lidl-ben jártál, a törzsbolt: <b>${esc(fav[0])}</b> (${num(fav[1].length)} alkalom).`]); }
    const py = prevYear();
    if (py) { const P2 = scope(py); out.push(["↕️", `${py}-hoz képest ${deltaHtml(S.total, P2.total)} a költés (${ft(P2.total)} → ${ft(S.total)}), a vásárlások száma ${num(P2.receipts.length)} → ${num(R.length)}.`]); }
    return out;
  }

  // ================================================================== FÜLEK
  function renderOverview() {
    const S = scope();
    const R = S.receipts;
    const py = prevYear(); const PS = py ? scope(py) : null;
    const pieces = sum(S.goods, (i) => i.pieces);
    const disc = sum(S.items, (i) => i.discount);
    const biggest = [...R].sort((a, b) => b.total - a.total)[0];
    main.innerHTML = `
      <section class="hero">
        <div class="eyebrow">Lidl Wrapped · ${periodTxt()}</div>
        <div class="big">${ft(S.total)}</div>
        <div class="lead">${num(R.length)} vásárlás · ${num(pieces)} termék · ${num(S.products.length)} különböző cikk · ${S.categories.length} kategória</div>
      </section>
      <div class="grid g4 mt">
        ${kpi("Vásárlások", num(R.length), PS ? deltaHtml(R.length, PS.receipts.length, { goodWhenDown: false }) : `átlag ${nf1.format(R.length / Math.max(1, new Set(R.map((r) => r.month + "-" + r.year)).size))} / hónap`)}
        ${kpi("Átlagos kosár", ft(S.total / R.length), PS ? deltaHtml(S.total / R.length, PS.total / PS.receipts.length) : `medián ${ft(median(R.map((r) => r.total)))}`)}
        ${kpi("Legnagyobb kosár", ft(biggest.total), fmtDate(biggest.dt))}
        ${kpi("Megtakarítás", ft(disc), `a bruttó ${pct(disc / (S.total + disc))}-a`)}
      </div>
      <h2 class="section-title">Az éved számokban</h2>
      <p class="section-sub">Automatikusan generált szöveges összefoglaló.</p>
      <div class="card"><ul class="facts">${facts(S).map(([ic, t]) => `<li><span class="ic">${ic}</span><span>${t}</span></li>`).join("")}</ul></div>

      <h2 class="section-title">Költés időben</h2>
      <div class="grid g2">
        ${card("Havi költés", "Fizetett végösszeg havonta. Vidd fölé az egeret a részletekhez.", canvas("cMonthly"))}
        ${card("Halmozott költés", "Hogyan gyűlt az összeg az év során.", canvas("cCumul"))}
      </div>
      <div class="card mt"><h3>Vásárlási naptár</h3><p class="hint">Minden négyzet egy nap; minél sötétebb, annál többet költöttél.</p><div id="calendar"></div></div>

      <h2 class="section-title">Mire ment el a pénz?</h2>
      <div class="grid g2">
        ${card("Kategóriák", "A 7 legnagyobb kategória, a többi „Többi” néven.", canvas("cCatDonut") + `<div class="legend" id="catLegend"></div>`)}
        ${card("Top 15 termék költés szerint", "Kattints egy termékre az ártörténetért.", canvas("cTopProd", "tall"))}
      </div>`;

    monthlyChart("cMonthly", R);
    cumulChart("cCumul", R);
    calendar($("#calendar"), R);
    catDonut("cCatDonut", $("#catLegend"), S);
    const top = [...S.products].sort((a, b) => b.net - a.net).slice(0, 15);
    barH("cTopProd", top.map((p) => p.name), top.map((p) => Math.round(p.net)), { onClick: (i) => productModal(top[i].key), tooltipExtra: (i) => ` · ${num(top[i].count)} vásárlás` });
  }

  function median(arr) { if (!arr.length) return 0; const s = [...arr].sort((a, b) => a - b); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; }

  function monthlyChart(id, R) {
    let labels, values, counts;
    if (state.year === "all") {
      const g = groupBy(R, (r) => `${r.year}-${String(r.month + 1).padStart(2, "0")}`);
      labels = [...g.keys()].sort();
      values = labels.map((k) => sum(g.get(k), (r) => r.total)); counts = labels.map((k) => g.get(k).length);
      labels = labels.map((k) => `${k.slice(0, 4)} ${MONTHS_SHORT[+k.slice(5) - 1]}`);
    } else {
      labels = MONTHS_SHORT; values = new Array(12).fill(0); counts = new Array(12).fill(0);
      R.forEach((r) => { values[r.month] += r.total; counts[r.month]++; });
    }
    chart(id, {
      type: "bar",
      data: { labels, datasets: [{ label: "Költés", data: values.map(Math.round), backgroundColor: P.series[0], maxBarThickness: 34 }] },
      options: { scales: { x: axisX(), y: axisY() }, plugins: { tooltip: { callbacks: { label: (c) => ` ${ft(c.parsed.y)}`, afterLabel: (c) => ` ${counts[c.dataIndex]} vásárlás · átlag ${ft(values[c.dataIndex] / (counts[c.dataIndex] || 1))}` } } } },
    });
  }

  function cumulChart(id, R) {
    let acc = 0;
    const pts = R.map((r) => ({ x: r.dt.getTime(), y: (acc += r.total) }));
    chart(id, {
      type: "line",
      data: { datasets: [{ label: "Halmozott", data: pts, borderColor: P.series[0], backgroundColor: P.series[0] + "22", fill: true, tension: 0.15, stepped: false }] },
      options: {
        parsing: false,
        scales: {
          x: { type: "linear", grid: { display: false }, border: { color: P.axis }, ...(state.year === "all" ? {} : { min: new Date(state.year, 0, 1).getTime(), max: new Date(state.year, 11, 31).getTime() }), afterBuildTicks: (ax) => { if (state.year !== "all") ax.ticks = [...Array(12).keys()].filter((m) => m % 2 === 0).map((m) => ({ value: new Date(state.year, m, 1).getTime() })); }, ticks: { maxTicksLimit: 8, callback: (v) => { const d = new Date(v); return `${state.year === "all" ? d.getFullYear() + " " : ""}${MONTHS_SHORT[d.getMonth()]}`; } } },
          y: axisY(),
        },
        plugins: { tooltip: { callbacks: { title: (c) => fmtDate(new Date(c[0].parsed.x)), label: (c) => ` ${ft(c.parsed.y)}` } } },
      },
    });
  }

  function seqStep(v, max) { if (!v) return P.seq[0]; const t = Math.sqrt(v / max); return P.seq[Math.min(6, 1 + Math.floor(t * 5.999))]; }

  function calendar(container, R) {
    const years = state.year === "all" ? YEARS : [state.year];
    const byDay = groupBy(R, (r) => r.day);
    const max = Math.max(...[...byDay.values()].map((rs) => sum(rs, (r) => r.total)), 1);
    container.innerHTML = years.map((y) => {
      const start = new Date(y, 0, 1); const offset = (start.getDay() + 6) % 7;
      const cells = []; const monthPos = [];
      for (let i = 0; i < offset; i++) cells.push(`<div class="empty"></div>`);
      for (let d = new Date(start); d.getFullYear() === y; d.setDate(d.getDate() + 1)) {
        const k = dayKey(d); const rs = byDay.get(k); const v = rs ? sum(rs, (r) => r.total) : 0;
        if (d.getDate() === 1) monthPos.push([d.getMonth(), Math.floor((cells.length) / 7)]);
        const t = `${fmtDate(d)} (${DAYS[(d.getDay() + 6) % 7]})<b>${rs ? ft(v) : "nincs vásárlás"}</b>${rs ? `${rs.length} nyugta` : ""}`;
        cells.push(`<div style="background:${seqStep(v, max)}" data-tip="${esc(t)}" ${rs ? `data-day="${k}"` : ""}></div>`);
      }
      return `${years.length > 1 ? `<div class="small muted" style="margin:8px 0 2px;font-weight:700">${y}</div>` : ""}
        <div class="cal-months">${monthPos.map(([m, w]) => `<span style="left:${w * 16}px">${MONTHS_SHORT[m]}</span>`).join("")}</div>
        <div class="cal-wrap"><div class="cal-days">${DAYS_SHORT.map((d, i) => `<span>${i % 2 === 0 ? d : ""}</span>`).join("")}</div><div class="cal">${cells.join("")}</div></div>`;
    }).join("") + `<div class="legend-scale">kevesebb ${P.seq.map((c) => `<i style="background:${c}"></i>`).join("")} több · kattints egy napra a nyugtákért</div>`;
    container.querySelectorAll("[data-day]").forEach((el) => (el.style.cursor = "pointer", el.onclick = () => { const rs = byDay.get(el.dataset.day); if (rs.length === 1) receiptModal(rs[0]); else dayModal(rs); }));
  }

  function catColorMap(S, n = 7) {
    const m = new Map();
    S.categories.filter((c) => c.cat !== DEPOSIT).slice(0, n).forEach((c, i) => m.set(c.cat, P.series[i]));
    return m;
  }

  function catDonut(id, legendEl, S) {
    const cats = S.categories.filter((c) => c.cat !== DEPOSIT && c.net > 0);
    const top = cats.slice(0, 7); const rest = cats.slice(7);
    const labels = top.map((c) => c.cat).concat(rest.length ? [`Többi (${rest.length} kategória)`] : []);
    const values = top.map((c) => c.net).concat(rest.length ? [sum(rest, (c) => c.net)] : []);
    const colors = top.map((_, i) => P.series[i]).concat(rest.length ? [P.other] : []);
    const tot = sum(values);
    chart(id, {
      type: "doughnut",
      data: { labels, datasets: [{ data: values.map(Math.round), backgroundColor: colors, borderColor: P.surface, borderWidth: 2, hoverOffset: 6 }] },
      options: { cutout: "62%", interaction: { mode: "nearest", intersect: true }, plugins: { tooltip: { callbacks: { label: (c) => ` ${ft(c.parsed)} · ${pct(c.parsed / tot)}` } } },
        onClick: (e, els) => { if (els.length && els[0].index < top.length) { state.cat = top[els[0].index].cat; switchTab("categories"); } } },
    });
    legendEl.innerHTML = labels.map((l, i) => `<span><i style="background:${colors[i]}"></i>${i < top.length ? icon(l) + " " : ""}${esc(l)} · <b>${pct(values[i] / tot)}</b></span>`).join("");
  }

  // ------------------------------------------------------------------ Kategóriák
  function renderCategories() {
    const S = scope();
    const cats = S.categories;
    const maxNet = Math.max(...cats.map((c) => Math.abs(c.net)), 1);
    if (state.cat && !cats.find((c) => c.cat === state.cat)) state.cat = null;
    const sel = state.cat || (cats.find((c) => c.cat !== DEPOSIT) || cats[0]).cat;
    state.cat = sel;
    main.innerHTML = `
      <h2 class="section-title" style="margin-top:6px">Kategóriák</h2>
      <p class="section-sub">${cats.length} főkategória, ${sum(cats, (c) => c.subs.size)} alkategória. Kattints egy kategóriára a részletekért.</p>
      <div class="cat-tiles">${cats.map((c) => `<button class="cat-tile ${c.cat === sel ? "active" : ""}" data-cat="${esc(c.cat)}">
          <div class="ic">${icon(c.cat)}</div><div class="nm">${esc(c.cat)}</div><div class="amt">${ft(c.net)}</div>
          <div class="meta">${pct(c.net / S.total)} · ${num(c.pieces)} db${c.kg ? ` + ${nf1.format(c.kg)} kg` : ""} · ${c.products.size} termék</div>
          <div class="bar"><span style="width:${(Math.max(0, c.net) / maxNet) * 100}%"></span></div></button>`).join("")}</div>

      <div class="grid g2 mt">
        ${card("Költés kategóriánként", "", canvas("cCats", "tall"))}
        ${card("Kategóriák havi bontásban", "A 5 legnagyobb kategória havonta, a többi szürkén.", canvas("cCatStack", "tall") + `<div class="legend" id="stackLegend"></div>`)}
      </div>

      <h2 class="section-title" id="catDetail">${icon(sel)} ${esc(sel)}</h2>
      <div id="catDetailBody"></div>

      <h2 class="section-title">Összesítő táblázat</h2>
      <div class="card"><div id="catTable"></div></div>`;

    main.querySelectorAll(".cat-tile").forEach((b) => (b.onclick = () => { state.cat = b.dataset.cat; renderCategories(); $("#catDetail").scrollIntoView({ behavior: "smooth" }); }));
    const pos = cats.filter((c) => c.cat !== DEPOSIT);
    barH("cCats", pos.map((c) => `${icon(c.cat)} ${c.cat}`), pos.map((c) => Math.round(c.net)), { onClick: (i) => { state.cat = pos[i].cat; renderCategories(); $("#catDetail").scrollIntoView({ behavior: "smooth" }); }, tooltipExtra: (i) => ` · ${pct(pos[i].net / S.total)}` });

    // halmozott havi
    const cmap = catColorMap(S, 5);
    const topCats = [...cmap.keys()];
    const monthsIdx = [...Array(12).keys()];
    const ds = topCats.map((c) => ({ label: c, data: monthsIdx.map((m) => Math.round(cats.find((x) => x.cat === c).months[m])), backgroundColor: cmap.get(c), borderColor: P.surface, borderWidth: { top: 2 }, borderSkipped: false, borderRadius: 0, maxBarThickness: 34 }));
    ds.push({ label: "Többi", data: monthsIdx.map((m) => Math.round(sum(cats.filter((c) => !cmap.has(c.cat)), (c) => c.months[m]))), backgroundColor: P.other, borderColor: P.surface, borderWidth: { top: 2 }, borderSkipped: false, borderRadius: { topLeft: 4, topRight: 4 }, maxBarThickness: 34 });
    chart("cCatStack", { type: "bar", data: { labels: MONTHS_SHORT, datasets: ds }, options: { scales: { x: axisX({ stacked: true }), y: axisY({ stacked: true }) }, plugins: { tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${ft(c.parsed.y)}` } } } } });
    $("#stackLegend").innerHTML = ds.map((d) => `<span><i style="background:${d.backgroundColor}"></i>${esc(d.label)}</span>`).join("");

    renderCatDetail(S, sel);

    table($("#catTable"), [
      { key: "cat", label: "Kategória", html: (r) => `${icon(r.cat)} ${esc(r.cat)}` },
      { key: "net", label: "Költés", num: true, fmt: ft },
      { key: "share", label: "Arány", num: true, fmt: pct },
      { key: "pieces", label: "Darab", num: true, fmt: num },
      { key: "kg", label: "kg", num: true, fmt: (v) => (v ? nf1.format(v) : "–") },
      { key: "nprod", label: "Termékek", num: true, fmt: num },
      { key: "nsub", label: "Alkategóriák", num: true, fmt: num },
      { key: "discount", label: "Megtakarítás", num: true, fmt: ft },
      { key: "avg", label: "Átlag / tétel", num: true, fmt: ft },
    ], cats.map((c) => ({ ...c, share: c.net / S.total, nprod: c.products.size, nsub: c.subs.size, avg: c.net / (c.lines || 1) })), { sortKey: "net", onRow: (r) => { state.cat = r.cat; renderCategories(); $("#catDetail").scrollIntoView({ behavior: "smooth" }); } });
  }

  function renderCatDetail(S, cat) {
    const c = S.categories.find((x) => x.cat === cat);
    const subs = [...c.subs.values()].sort((a, b) => b.net - a.net);
    const prods = S.products.filter((p) => p.cat === cat).sort((a, b) => b.net - a.net);
    const body = $("#catDetailBody");
    body.innerHTML = `
      <div class="grid g4">
        ${kpi("Költés", ft(c.net), `${pct(c.net / S.total)} az összesből`)}
        ${kpi("Mennyiség", `${num(c.pieces)} db`, c.kg ? `+ ${nf2.format(c.kg)} kg` : `${num(c.lines)} tétel`)}
        ${kpi("Különböző termékek", num(c.products.size), `${subs.length} alkategória`)}
        ${kpi("Megtakarítás", ft(c.discount), "")}
      </div>
      <div class="grid g3 mt">
        ${card("Alkategóriák", "", canvas("cSubs"))}
        ${card("Havi költés", "", canvas("cCatMonth"))}
        ${card("Top termékek", "", `<div id="catTop"></div>`)}
      </div>
      <div class="card mt"><h3>Minden termék ebben a kategóriában</h3><p class="hint">Kattints egy sorra az ártörténetért.</p><div id="catProdTable"></div></div>`;
    barH("cSubs", subs.map((s) => s.sub), subs.map((s) => Math.round(s.net)), { tooltipExtra: (i) => ` · ${num(subs[i].pieces)} db${subs[i].kg ? ` + ${nf1.format(subs[i].kg)} kg` : ""}` });
    chart("cCatMonth", { type: "bar", data: { labels: MONTHS_SHORT, datasets: [{ data: c.months.map(Math.round), backgroundColor: P.series[0], maxBarThickness: 26 }] }, options: { scales: { x: axisX(), y: axisY() }, plugins: { tooltip: ftTooltip() } } });
    const top = prods.slice(0, 10);
    $("#catTop").innerHTML = rankList(top.map((p) => ({ ...p, label: `${esc(p.name)}<small>${p.count}×</small>` })), (p) => ft(p.net), { clickable: true });
    onProductClick($("#catTop"), top);
    productTable($("#catProdTable"), prods);
  }

  function productTable(container, prods, opts = {}) {
    table(container, [
      { key: "name", label: "Termék", html: (r) => `${esc(r.name)}` },
      ...(opts.showCat ? [{ key: "cat", label: "Kategória", html: (r) => `<span class="pill">${icon(r.cat)} ${esc(r.cat)} › ${esc(r.sub)}</span>` }] : [{ key: "sub", label: "Alkategória", html: (r) => `<span class="pill">${esc(r.sub)}</span>` }]),
      { key: "count", label: "Vásárlás", num: true, fmt: num },
      { key: "amount", label: "Mennyiség", num: true, sort: (r) => (r.unit === "kg" ? r.kg : r.pieces), fmt: (v, r) => qtyFmt(r.unit === "kg" ? r.kg : r.pieces, r.unit) },
      { key: "net", label: "Költés", num: true, fmt: ft },
      { key: "avgPrice", label: "Átlagár", num: true, fmt: (v, r) => `${ft(v)}${r.unit === "kg" ? "/kg" : ""}` },
      { key: "minPrice", label: "Min", num: true, fmt: ft },
      { key: "maxPrice", label: "Max", num: true, fmt: ft },
      { key: "discount", label: "Kedv.", num: true, fmt: (v) => (v ? ft(v) : "–") },
      { key: "last", label: "Utoljára", sort: (r) => r.last.getTime(), fmt: (v) => fmtDate(v) },
    ], prods, { sortKey: opts.sortKey || "net", onRow: (r) => productModal(r.key), pageSize: opts.pageSize || 25 });
  }

  // ------------------------------------------------------------------ Termékek
  function renderProducts() {
    const S = scope();
    const P_ = S.products;
    const byQty = P_.filter((p) => p.unit === "db").sort((a, b) => b.pieces - a.pieces).slice(0, 12);
    const byCount = [...P_].sort((a, b) => b.count - a.count).slice(0, 12);
    const byKg = P_.filter((p) => p.unit === "kg").sort((a, b) => b.kg - a.kg).slice(0, 12);
    const priciest = [...S.goods].sort((a, b) => b.unitPrice - a.unitPrice).filter((it, i, arr) => arr.findIndex((x) => x.key === it.key) === i).slice(0, 12);
    const pc = priceChanges(P_);
    const up = pc.filter((p) => p.change > 0).slice(0, 10);
    const down = pc.filter((p) => p.change < 0).reverse().slice(0, 10);
    const oneTimers = P_.filter((p) => p.count === 1).length;
    main.innerHTML = `
      <h2 class="section-title" style="margin-top:6px">Termékek</h2>
      <p class="section-sub">${num(P_.length)} különböző termék · ebből ${num(oneTimers)} csak egyszer került a kosárba.</p>
      <div class="grid g2">
        ${card("Miből vettél a legtöbbet? (darab)", "Darabra mért termékek, összes mennyiség.", canvas("cByQty", "tall"))}
        ${card("Mit vettél a legtöbbször?", "Hány különböző vásárlásnál volt a kosárban.", canvas("cByCount", "tall"))}
      </div>
      <div class="grid g3 mt">
        ${card("💎 A legdrágább dolgok", "Legmagasabb egységár (egyedi termékek).", `<div id="lPriciest"></div>`)}
        ${card("⚖️ Mérlegelt áruk (kg)", "Összes súly termékenként.", `<div id="lKg"></div>`)}
        ${card("🏷️ Legtöbb kedvezmény", "Termékenként összegzett megtakarítás.", `<div id="lDisc"></div>`)}
      </div>
      <h2 class="section-title">Árváltozások</h2>
      <p class="section-sub">Legalább 3 vásárlás és 60 nap alapján: az időszak eleji és végi egységár összevetése.</p>
      <div class="grid g2">
        ${card("📈 Legnagyobb drágulások", "", `<div id="lUp"></div>`)}
        ${card("📉 Legnagyobb árcsökkenések", "", `<div id="lDown"></div>`)}
      </div>
      <h2 class="section-title">Termékböngésző</h2>
      <div class="card">
        <div class="toolbar"><input type="search" id="pSearch" placeholder="Keresés terméknévre…"><select id="pCat"><option value="">Minden kategória</option>${S.categories.filter((c) => c.cat !== DEPOSIT).map((c) => `<option>${esc(c.cat)}</option>`).join("")}</select></div>
        <div id="pTable"></div>
      </div>`;
    barH("cByQty", byQty.map((p) => p.name), byQty.map((p) => p.pieces), { fmt: (v) => `${num(v)} db`, onClick: (i) => productModal(byQty[i].key) });
    barH("cByCount", byCount.map((p) => p.name), byCount.map((p) => p.count), { fmt: (v) => `${num(v)} alkalom`, color: P.series[2], onClick: (i) => productModal(byCount[i].key) });
    const lp = $("#lPriciest"); lp.innerHTML = rankList(priciest.map((it) => ({ key: it.key, name: it.name, label: `${esc(it.name)}<small>${fmtDate(it.r.dt)}</small>` })), (r) => { const it = priciest.find((x) => x.key === r.key); return `${ft(it.unitPrice)}${it.unit === "kg" ? "/kg" : ""}`; }, { clickable: true }); onProductClick(lp, priciest);
    const lk = $("#lKg"); lk.innerHTML = byKg.length ? rankList(byKg.map((p) => ({ ...p, label: `${esc(p.name)}<small>${ft(p.net)}</small>` })), (p) => `${nf2.format(p.kg)} kg`, { clickable: true }) : `<p class="muted">Nincs mérlegelt áru.</p>`; onProductClick(lk, byKg);
    const disc = P_.filter((p) => p.discount > 0).sort((a, b) => b.discount - a.discount).slice(0, 12);
    const ld = $("#lDisc"); ld.innerHTML = disc.length ? rankList(disc.map((p) => ({ ...p, label: `${esc(p.name)}<small>${pct(p.discount / p.gross)}</small>` })), (p) => ft(p.discount), { clickable: true }) : `<p class="muted">Nincs kedvezmény.</p>`; onProductClick(ld, disc);
    const lu = $("#lUp"); lu.innerHTML = up.length ? rankList(up.map((p) => ({ ...p, label: `${esc(p.name)}<small>${ft(p.firstPrice)} → ${ft(p.lastPrice)}</small>` })), (p) => `<span class="delta-up">+${pct(p.change)}</span>`, { clickable: true }) : `<p class="muted">Nincs elég adat.</p>`; onProductClick(lu, up);
    const ldn = $("#lDown"); ldn.innerHTML = down.length ? rankList(down.map((p) => ({ ...p, label: `${esc(p.name)}<small>${ft(p.firstPrice)} → ${ft(p.lastPrice)}</small>` })), (p) => `<span class="delta-down">${pct(p.change)}</span>`, { clickable: true }) : `<p class="muted">Nincs árcsökkenés.</p>`; onProductClick(ldn, down);

    const draw = () => {
      const q = $("#pSearch").value.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
      const c = $("#pCat").value;
      productTable($("#pTable"), P_.filter((p) => (!c || p.cat === c) && (!q || p.key.normalize("NFD").replace(/[̀-ͯ]/g, "").includes(q))), { showCat: true });
    };
    $("#pSearch").oninput = draw; $("#pCat").onchange = draw; draw();
  }

  function productModal(key) {
    const S = scope();
    const p = S.products.find((x) => x.key === key);
    if (!p) return;
    const amount = p.unit === "kg" ? p.kg : p.pieces;
    openModal(`
      <div class="muted small">${icon(p.cat)} ${esc(p.cat)} › ${esc(p.sub)}</div>
      <h2>${esc(p.name)}</h2>
      <div class="stat-row">
        <div>Összes költés<b>${ft(p.net)}</b></div>
        <div>Mennyiség<b>${qtyFmt(amount, p.unit)}</b></div>
        <div>Vásárlások<b>${num(p.count)}</b></div>
        <div>Átlagár<b>${ft(p.avgPrice)}${p.unit === "kg" ? "/kg" : ""}</b></div>
        <div>Ártartomány<b>${ft(p.minPrice)} – ${ft(p.maxPrice)}</b></div>
        <div>Megtakarítás<b>${ft(p.discount)}</b></div>
        <div>Először / utoljára<b>${fmtDate(p.first)} · ${fmtDate(p.last)}</b></div>
      </div>
      <h3>Egységár alakulása</h3>
      <div class="chart-box short"><canvas id="modalChart"></canvas></div>
      <h3 class="mt">Vásárlások</h3><div id="mHist"></div>`, () => {
      chart("modalChart", {
        type: "line",
        data: { datasets: [{ data: p.hist.map((h) => ({ x: h.dt.getTime(), y: h.unitPrice })), borderColor: P.series[0], pointRadius: 4, pointBackgroundColor: P.series[0], pointBorderColor: P.surface, pointBorderWidth: 2, stepped: "before" }] },
        options: { parsing: false, interaction: { mode: "nearest", intersect: false }, scales: { x: { type: "linear", grid: { display: false }, ticks: { maxTicksLimit: 7, callback: (v) => { const d = new Date(v); return `${MONTHS_SHORT[d.getMonth()]} ${String(d.getFullYear()).slice(2)}`; } } }, y: axisY({ beginAtZero: false }) }, plugins: { tooltip: { callbacks: { title: (c) => fmtDate(new Date(c[0].parsed.x)), label: (c) => ` ${ft(c.parsed.y)}${p.unit === "kg" ? "/kg" : ""}` } } } },
      });
      table($("#mHist"), [
        { key: "dt", label: "Dátum", sort: (r) => r.dt.getTime(), fmt: (v) => fmtDateTime(v) },
        { key: "qty", label: "Mennyiség", num: true, fmt: (v, r) => qtyFmt(v, r.unit) },
        { key: "unitPrice", label: "Egységár", num: true, fmt: ft },
        { key: "net", label: "Fizetve", num: true, fmt: ft },
      ], p.hist, { sortKey: "dt", pageSize: 15, onRow: (r) => { const rc = ALL.find((x) => x.id === r.rid); closeModal(); receiptModal(rc); } });
    });
  }

  // ------------------------------------------------------------------ Vásárlások
  function renderReceipts() {
    const S = scope();
    const R = S.receipts;
    const byTotal = [...R].sort((a, b) => b.total - a.total);
    const nGoods = (r) => r.items.filter((i) => !i.deposit).length;
    const byItems = [...R].sort((a, b) => nGoods(b) - nGoods(a));
    const totals = R.map((r) => r.total);
    const bins = [0, 2000, 5000, 10000, 15000, 20000, 30000, 50000, Infinity];
    const binLabels = ["< 2e", "2–5e", "5–10e", "10–15e", "15–20e", "20–30e", "30–50e", "50e+"];
    const binCounts = binLabels.map((_, i) => totals.filter((t) => t >= bins[i] && t < bins[i + 1]).length);
    const lines = R.map((r) => r.items.filter((i) => !i.deposit).length);
    main.innerHTML = `
      <h2 class="section-title" style="margin-top:6px">Vásárlások</h2>
      <p class="section-sub">${num(R.length)} nyugta ${periodTxt() === "Összesen" ? "az összes évből" : `${state.year}-ből`}.</p>
      <div class="grid g4">
        ${kpi("Átlagos kosár", ft(S.total / R.length), `medián ${ft(median(totals))}`)}
        ${kpi("Átlagos tételszám", nf1.format(sum(lines) / R.length), `max ${num(Math.max(...lines))} tétel`)}
        ${kpi("Legkisebb vásárlás", ft(Math.min(...totals.filter((t) => t > 0))), "")}
        ${kpi("Nagy bevásárlások", num(totals.filter((t) => t >= 20000).length), "20 000 Ft felett")}
      </div>
      <div class="grid g2 mt">
        ${card("Kosárméret eloszlás", "Hány vásárlás esett az egyes összegsávokba.", canvas("cHist"))}
        ${card("Átlagos kosárérték havonta", "", canvas("cAvgBasket"))}
      </div>
      <div class="grid g2 mt">
        ${card("🏆 A 10 legnagyobb bevásárlás", "Kattints a részletekért.", `<div id="lBig"></div>`)}
        ${card("🧺 A legtöbb tételes vásárlások", "", `<div id="lMany"></div>`)}
      </div>
      <h2 class="section-title">Nyugtaböngésző</h2>
      <div class="card"><div class="toolbar"><input type="search" id="rSearch" placeholder="Keresés: termék a nyugtán, dátum (pl. 2026-03), bolt…"></div><div id="rTable"></div></div>`;
    chart("cHist", { type: "bar", data: { labels: binLabels, datasets: [{ data: binCounts, backgroundColor: P.series[0], maxBarThickness: 40 }] }, options: { scales: { x: axisX({ title: { display: true, text: "kosárérték (Ft)" } }), y: axisY({ ticks: { callback: (v) => num(v) } }) }, plugins: { tooltip: { callbacks: { label: (c) => ` ${c.parsed.y} vásárlás` } } } } });
    const g = groupBy(R, (r) => `${r.year}-${String(r.month).padStart(2, "0")}`);
    const keys = [...g.keys()].sort();
    chart("cAvgBasket", { type: "line", data: { labels: keys.map((k) => `${state.year === "all" ? k.slice(2, 4) + " " : ""}${MONTHS_SHORT[+k.slice(5)]}`), datasets: [{ data: keys.map((k) => Math.round(sum(g.get(k), (r) => r.total) / g.get(k).length)), borderColor: P.series[0], pointRadius: 3, pointBackgroundColor: P.series[0], tension: 0 }] }, options: { scales: { x: axisX(), y: axisY() }, plugins: { tooltip: ftTooltip() } } });
    const rcLabel = (r) => `${fmtDateTime(r.dt)}<small>${esc(r.store.name)}</small>`;
    const lb = $("#lBig"); const big = byTotal.slice(0, 10); lb.innerHTML = rankList(big.map((r) => ({ name: fmtDate(r.dt), label: rcLabel(r) })), (_, i) => "", {}); fillRankVals(lb, big.map((r) => `${ft(r.total)} · ${nGoods(r)} tétel`), big);
    const lm = $("#lMany"); const many = byItems.slice(0, 10); lm.innerHTML = rankList(many.map((r) => ({ name: fmtDate(r.dt), label: rcLabel(r) })), () => ""); fillRankVals(lm, many.map((r) => `${r.items.filter((i) => !i.deposit).length} tétel · ${ft(r.total)}`), many);
    const draw = () => {
      const q = $("#rSearch").value.toLowerCase();
      const rows = R.filter((r) => !q || r.date.includes(q) || r.store.name.toLowerCase().includes(q) || r.items.some((i) => i.key.includes(q)));
      table($("#rTable"), [
        { key: "dt", label: "Időpont", sort: (r) => r.dt.getTime(), fmt: (v) => fmtDateTime(v) },
        { key: "wd", label: "Nap", fmt: (v) => DAYS[v] },
        { key: "store", label: "Bolt", sort: (r) => r.store.name, fmt: (v) => v.name },
        { key: "n", label: "Tételek", num: true, sort: (r) => r.items.length, fmt: (v, r) => num(r.items.filter((i) => !i.deposit).length) },
        { key: "discount", label: "Kedvezmény", num: true, fmt: (v) => (v ? ft(v) : "–") },
        { key: "total", label: "Végösszeg", num: true, fmt: ft },
      ], rows, { sortKey: "dt", onRow: receiptModal, pageSize: 30 });
    };
    $("#rSearch").oninput = draw; draw();
  }
  function fillRankVals(container, vals, receipts) {
    container.querySelectorAll("li").forEach((li, i) => { li.querySelector(".val").textContent = vals[i]; li.classList.add("clickable"); li.onclick = () => receiptModal(receipts[i]); });
  }

  function receiptModal(r) {
    const items = [...r.items];
    const cats = groupBy(items, (i) => i.cat);
    openModal(`
      <div class="muted small">${esc(r.store.name)}${r.store.city ? ", " + esc(r.store.city) : ""}</div>
      <h2>🧾 ${fmtDateTime(r.dt)} · ${DAYS[r.wd]}</h2>
      <div class="stat-row">
        <div>Végösszeg<b>${ft(r.total)}</b></div>
        <div>Tételek<b>${num(items.filter((i) => !i.deposit).length)}</b></div>
        <div>Megtakarítás<b>${ft(r.discount)}</b></div>
        <div>Fizetés<b>${esc(r.payments.map((p) => p.type).join(", ") || "–")}</b></div>
        <div>Kategóriák<b>${[...cats.keys()].map((c) => icon(c)).join(" ")}</b></div>
      </div>
      <div id="rItems"></div>`, () => {
      table($("#rItems"), [
        { key: "name", label: "Termék", html: (i) => `${esc(i.name)}${i.discounts ? `<br><small class="muted">${i.discounts.map((d) => esc(d.label) + " −" + ft(d.amount)).join(", ")}</small>` : ""}` },
        { key: "cat", label: "Kategória", html: (i) => `<span class="pill">${icon(i.cat)} ${esc(i.sub)}</span>` },
        { key: "qty", label: "Menny.", num: true, fmt: (v, i) => qtyFmt(v, i.unit) },
        { key: "unitPrice", label: "Egységár", num: true, fmt: ft },
        { key: "discount", label: "Kedv.", num: true, fmt: (v) => (v ? "−" + ft(v) : "") },
        { key: "net", label: "Összeg", num: true, fmt: ft },
      ], items, { sortKey: "net", pageSize: 200, onRow: (i) => { if (!i.deposit) { closeModal(); productModal(i.key); } } });
    });
  }
  function dayModal(rs) {
    openModal(`<h2>${fmtDate(rs[0].dt)} – ${rs.length} vásárlás</h2><div id="dayList"></div>`, () => {
      table($("#dayList"), [
        { key: "dt", label: "Időpont", sort: (r) => r.dt.getTime(), fmt: (v) => fmtDateTime(v) },
        { key: "store", label: "Bolt", sort: (r) => r.store.name, fmt: (v) => v.name },
        { key: "total", label: "Végösszeg", num: true, fmt: ft },
      ], rs, { sortKey: "dt", sortDir: 1, onRow: (r) => { closeModal(); receiptModal(r); } });
    });
  }

  // ------------------------------------------------------------------ Szokások
  function renderHabits() {
    const S = scope();
    const R = S.receipts;
    const wdSpend = new Array(7).fill(0), wdCount = new Array(7).fill(0);
    const hours = [...Array(24).keys()];
    const hrCount = new Array(24).fill(0), hrSpend = new Array(24).fill(0);
    const hm = Array.from({ length: 7 }, () => new Array(24).fill(0));
    R.forEach((r) => { wdSpend[r.wd] += r.total; wdCount[r.wd]++; hrCount[r.hour]++; hrSpend[r.hour] += r.total; hm[r.wd][r.hour]++; });
    const activeHours = hours.filter((h) => hrCount[h] > 0);
    const h0 = Math.min(...activeHours, 7), h1 = Math.max(...activeHours, 20);
    const hrs = hours.filter((h) => h >= h0 && h <= h1);
    const stores = [...groupBy(R, (r) => r.store.name).entries()].map(([name, rs]) => ({ name, n: rs.length, total: sum(rs, (r) => r.total) })).sort((a, b) => b.n - a.n);
    const pays = new Map(); R.forEach((r) => r.payments.forEach((p) => pays.set(p.type, (pays.get(p.type) || 0) + p.amount)));
    const payArr = [...pays.entries()].sort((a, b) => b[1] - a[1]);
    const multiYear = YEARS.length > 1;
    const g = longestGap(R);
    const weeks = groupBy(R, (r) => { const d = new Date(r.dt); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - r.wd); return dayKey(d); });
    const busiest = [...weeks.entries()].sort((a, b) => sum(b[1], (r) => r.total) - sum(a[1], (r) => r.total))[0];
    main.innerHTML = `
      <h2 class="section-title" style="margin-top:6px">Vásárlási szokások</h2>
      <div class="grid g4">
        ${kpi("Kedvenc nap", DAYS[wdCount.indexOf(Math.max(...wdCount))], `${num(Math.max(...wdCount))} vásárlás`)}
        ${kpi("Kedvenc időpont", `${hrCount.indexOf(Math.max(...hrCount))}:00–${hrCount.indexOf(Math.max(...hrCount)) + 1}:00`, `${num(Math.max(...hrCount))} vásárlás`)}
        ${kpi("Leghosszabb szünet", `${g.gap.len} nap`, g.gap.from ? `${fmtDate(g.gap.from)} után` : "")}
        ${kpi("Legköltősebb hét", busiest ? ft(sum(busiest[1], (r) => r.total)) : "–", busiest ? `${busiest[0]} hete · ${busiest[1].length} vásárlás` : "")}
      </div>
      <div class="grid g2 mt">
        ${card("Költés a hét napjai szerint", "", canvas("cWdSpend"))}
        ${card("Vásárlások száma a hét napjai szerint", "", canvas("cWdCount"))}
      </div>
      <div class="grid g2 mt">
        ${card("Mikor vásárolsz? (nap × óra)", "Vásárlások száma; minél sötétebb, annál gyakoribb.", `<div id="heat"></div>`)}
        ${card("Vásárlások óránként", "", canvas("cHours"))}
      </div>
      <div class="grid g2 mt">
        ${card("📍 Boltok", "", `<div id="lStores"></div>`)}
        ${card("💳 Fizetési módok", "", `<div id="lPays"></div>`)}
      </div>
      ${multiYear ? `<h2 class="section-title">Évek összehasonlítása</h2><div class="grid g2">${card("Havi költés évenként", "", canvas("cYoY") + `<div class="legend" id="yoyLegend"></div>`)}${card("Éves összesítő", "", `<div id="yearTable"></div>`)}</div>` : ""}`;
    const dayOpts = { scales: { x: axisX(), y: axisY() }, plugins: { tooltip: ftTooltip() } };
    chart("cWdSpend", { type: "bar", data: { labels: DAYS, datasets: [{ data: wdSpend.map(Math.round), backgroundColor: P.series[0], maxBarThickness: 40 }] }, options: { ...dayOpts, plugins: { tooltip: { callbacks: { label: (c) => ` ${ft(c.parsed.y)}`, afterLabel: (c) => ` átlag ${ft(wdSpend[c.dataIndex] / (wdCount[c.dataIndex] || 1))} / vásárlás` } } } } });
    chart("cWdCount", { type: "bar", data: { labels: DAYS, datasets: [{ data: wdCount, backgroundColor: P.series[2], maxBarThickness: 40 }] }, options: { scales: { x: axisX(), y: axisY({ ticks: { callback: (v) => num(v) } }) }, plugins: { tooltip: { callbacks: { label: (c) => ` ${c.parsed.y} vásárlás` } } } } });
    chart("cHours", { type: "bar", data: { labels: hrs.map((h) => `${h}h`), datasets: [{ data: hrs.map((h) => hrCount[h]), backgroundColor: P.series[2], maxBarThickness: 30 }] }, options: { scales: { x: axisX(), y: axisY({ ticks: { callback: (v) => num(v) } }) }, plugins: { tooltip: { callbacks: { label: (c) => ` ${c.parsed.y} vásárlás`, afterLabel: (c) => ` ${ft(hrSpend[hrs[c.dataIndex]])}` } } } } });
    const hmMax = Math.max(1, ...hm.flat());
    $("#heat").innerHTML = `<div class="hm" style="grid-template-columns: 70px repeat(${hrs.length}, 1fr)">
      <div></div>${hrs.map((h) => `<div class="hlab">${h % 2 === 0 ? h : ""}</div>`).join("")}
      ${DAYS.map((d, wd) => `<div class="lab">${d}</div>${hrs.map((h) => `<div class="cell" style="background:${seqStep(hm[wd][h], hmMax)}" data-tip="${esc(`${d}, ${h}:00–${h + 1}:00<b>${hm[wd][h]} vásárlás</b>`)}"></div>`).join("")}`).join("")}</div>
      <div class="legend-scale">ritkán ${P.seq.map((c) => `<i style="background:${c}"></i>`).join("")} gyakran</div>`;
    $("#lStores").innerHTML = rankList(stores.map((s) => ({ name: s.name, label: `${esc(s.name)}<small>${s.n} vásárlás</small>` })), () => ""); $("#lStores").querySelectorAll(".val").forEach((v, i) => (v.textContent = ft(stores[i].total)));
    const payTot = sum(payArr, (p) => p[1]);
    $("#lPays").innerHTML = rankList(payArr.map(([t]) => ({ name: t })), () => ""); $("#lPays").querySelectorAll(".val").forEach((v, i) => (v.textContent = `${ft(payArr[i][1])} · ${pct(payArr[i][1] / payTot)}`));
    if (multiYear) {
      const ds = YEARS.slice(-8).map((y, i) => { const m = new Array(12).fill(0); ALL.filter((r) => r.year === y).forEach((r) => (m[r.month] += r.total)); return { label: String(y), data: m.map(Math.round), borderColor: P.series[i], backgroundColor: P.series[i], pointRadius: 3, tension: 0 }; });
      chart("cYoY", { type: "line", data: { labels: MONTHS_SHORT, datasets: ds }, options: { scales: { x: axisX(), y: axisY() }, plugins: { tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${ft(c.parsed.y)}` } } } } });
      $("#yoyLegend").innerHTML = ds.map((d) => `<span><i style="background:${d.borderColor}"></i>${d.label}</span>`).join("");
      table($("#yearTable"), [
        { key: "year", label: "Év", fmt: String },
        { key: "total", label: "Költés", num: true, fmt: ft },
        { key: "n", label: "Vásárlás", num: true, fmt: num },
        { key: "avg", label: "Átlag kosár", num: true, fmt: ft },
        { key: "disc", label: "Megtakarítás", num: true, fmt: ft },
      ], YEARS.map((y) => { const s = scope(y); return { year: y, total: s.total, n: s.receipts.length, avg: s.total / s.receipts.length, disc: sum(s.items, (i) => i.discount) }; }), { sortKey: "year" });
    }
  }

  // ------------------------------------------------------------------ Megtakarítás
  function renderSavings() {
    const S = scope();
    const R = S.receipts;
    const disc = sum(S.items, (i) => i.discount);
    const gross = sum(S.items.filter((i) => !i.deposit), (i) => i.gross);
    const coupons = sum(R, (r) => r.couponsUsed);
    const discLines = S.items.filter((i) => i.discount > 0);
    const byLabel = new Map(); discLines.forEach((i) => (i.discounts || [{ label: "Kedvezmény", amount: i.discount }]).forEach((d) => byLabel.set(d.label, (byLabel.get(d.label) || 0) + d.amount)));
    const labels = [...byLabel.entries()].sort((a, b) => b[1] - a[1]);
    const months = new Array(12).fill(0); S.items.forEach((i) => (months[i.r.month] += i.discount));
    const dep = S.items.filter((i) => i.deposit && i.sub === "Betétdíj");
    const depPaid = sum(dep.filter((i) => i.net > 0), (i) => i.net), depBack = -sum(dep.filter((i) => i.net < 0), (i) => i.net);
    const bags = S.items.filter((i) => i.deposit && i.sub === "Szatyor");
    const best = [...R].sort((a, b) => b.discount - a.discount).slice(0, 10);
    main.innerHTML = `
      <h2 class="section-title" style="margin-top:6px">Megtakarítás és betétdíj</h2>
      <div class="grid g4">
        ${kpi("Összes megtakarítás", ft(disc), `a bruttó ár ${pct(disc / (gross || 1))}-a`)}
        ${kpi("Kedvezményes tételek", num(discLines.length), `${pct(discLines.length / (S.goods.length || 1))} a tételekből`)}
        ${kpi("Lidl Plus kuponok", num(coupons), "beváltva")}
        ${kpi("Betétdíj egyenleg", ft(depPaid - depBack), `${ft(depPaid)} fizetve · ${ft(depBack)} vissza`)}
      </div>
      <div class="grid g2 mt">
        ${card("Megtakarítás havonta", "", canvas("cSave"))}
        ${card("Kedvezmény típusok", "A nyugtán szereplő kedvezmény-megnevezések szerint.", `<div id="lLabels"></div>`)}
      </div>
      <div class="grid g2 mt">
        ${card("🏷️ Legtöbbet spórolt vásárlások", "", `<div id="lBest"></div>`)}
        ${card("♻️ Betétdíj és göngyöleg", "", `<div class="stat-row"><div>Betétdíjas tétel<b>${num(sum(dep.filter((i) => i.net > 0), (i) => i.qty))} db</b></div><div>Kifizetett betétdíj<b>${ft(depPaid)}</b></div><div>Visszaváltva<b>${ft(depBack)}</b></div><div>Szatyrok<b>${num(sum(bags, (i) => i.qty))} db · ${ft(sum(bags, (i) => i.net))}</b></div></div>
          <p class="muted small">A 2024-ben indult visszaváltási rendszer (DRS) miatt minden italos palack/doboz után 50 Ft betétdíj kerül a nyugtára, amit az automatában visszaválthatsz.</p>`)}
      </div>`;
    chart("cSave", { type: "bar", data: { labels: MONTHS_SHORT, datasets: [{ data: months.map(Math.round), backgroundColor: P.series[5], maxBarThickness: 30 }] }, options: { scales: { x: axisX(), y: axisY() }, plugins: { tooltip: ftTooltip() } } });
    $("#lLabels").innerHTML = labels.length ? rankList(labels.map(([l]) => ({ name: l })), () => "") : `<p class="muted">Nincs kedvezmény az időszakban.</p>`;
    $("#lLabels").querySelectorAll(".val").forEach((v, i) => (v.textContent = ft(labels[i][1])));
    $("#lBest").innerHTML = rankList(best.map((r) => ({ name: fmtDate(r.dt), label: `${fmtDateTime(r.dt)}<small>${ft(r.total)}</small>` })), () => "");
    fillRankVals($("#lBest"), best.map((r) => `−${ft(r.discount)}`), best);
  }

  // ------------------------------------------------------------------ vezérlés
  const RENDER = { overview: renderOverview, categories: renderCategories, products: renderProducts, receipts: renderReceipts, habits: renderHabits, savings: renderSavings };
  function render() {
    Object.keys(charts).forEach((k) => { charts[k].destroy(); delete charts[k]; });
    $("#years").innerHTML = [...YEARS.map((y) => `<button class="chip ${state.year === y ? "active" : ""}" data-y="${y}">${y}</button>`), YEARS.length > 1 ? `<button class="chip ${state.year === "all" ? "active" : ""}" data-y="all">Összes</button>` : ""].join("");
    $("#years").querySelectorAll(".chip").forEach((b) => (b.onclick = () => { state.year = b.dataset.y === "all" ? "all" : +b.dataset.y; render(); }));
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === state.tab));
    RENDER[state.tab]();
    location.hash = `${state.tab}/${state.year}`;
  }
  function switchTab(t) { state.tab = t; render(); window.scrollTo({ top: 0 }); }
  document.querySelectorAll("#tabs button").forEach((b) => (b.onclick = () => switchTab(b.dataset.tab)));

  $("#demoBadge").hidden = !D.demo;
  $("#footer").innerHTML = `Adatok: ${num(ALL.length)} nyugta (${esc(D.source || "")}) · frissítve: ${esc((D.generated || "").replace("T", " "))} · Lidl Wrapped – nem hivatalos, nyílt forrású eszköz, nem áll kapcsolatban a Lidl-lel.`;
  const [hTab, hYear] = location.hash.slice(1).split("/");
  if (RENDER[hTab]) state.tab = hTab;
  if (hYear === "all" && YEARS.length > 1) state.year = "all"; else if (YEARS.includes(+hYear)) state.year = +hYear;
  render();
})();
