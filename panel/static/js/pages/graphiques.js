// Panneau TrendGuard, page « Graphiques » : vos deux portefeuilles, une valeur
// connue de chaque section (à compléter ou à changer), et les positions des deux
// portefeuilles. Cartes vivantes : une crypto en bougies, avec ses moyennes 20
// et 50 et son volume ; une autre valeur par ses clôtures, sa moyenne de 150
// séances et le niveau que la règle attend. Sous chacune, une lecture rapide.
// Période de la page (Auto, 24 h… 1 an) qui glisse avec le temps, zoom de chaque
// carte (zoom.js). Un clic ouvre l'analyse complète (detail.js).

import { $, $$, api, cssVar, el, fdate, flashValue, fpct, fpx, fR, fusd, icon, prefs, toast, withLoader } from "../core.js";
import { addPositionLines, baseline, buyMarkersOn, candleData, charts, COLORS, DASHED, dropChart, gridInterval, legend, LIVE, makeChart, tradeMarkers, uniq } from "../charts.js";
import { candleRows, quickReading } from "../analyse.js";
import { sma } from "../indicateurs.js";
import { refreshTab, register } from "../navigation.js";
import { openDetail, openValue } from "../detail.js";
import { finder } from "../recherche.js";
import { coin, isRegional, named, read, readOverview, RULE, sectionOf, short, tone, why } from "../valeurs.js";
import { daysFor, IV_NAME, IV_SEC, labelOf, preferredInterval, spanOf, TimeZoom, zoomBar } from "../zoom.js";

const WARMUP = 60;                  // bougies de plus, pour les moyennes 20 et 50
const gridCharts = new Map();       // id → carte : graphique, séries, zoom
let pageWin = prefs.get("window:charts", "auto");

// Période de la page : « Auto » (capital sur 90 jours, marchés sur un an,
// position depuis son achat) ou une période qui glisse avec le temps.
function pressWindows() {
  $$("#charts-windows [data-cwin]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.cwin === pageWin)));
}
$$("#charts-windows [data-cwin]").forEach((b) => b.addEventListener("click", () => {
  pageWin = b.dataset.cwin;
  prefs.set("window:charts", pageWin);
  pressWindows();
  withLoader(`Période : ${pageWin === "auto" ? "auto" : labelOf(pageWin)}…`, () => refreshTab(true));
}));
pressWindows();

// ---------- Les valeurs de la page ----------
// Au départ, une valeur connue par section (le bitcoin a sa carte : c'est lui
// qui ouvre ou ferme les achats de cryptos) ; vous en ajoutez, vous en retirez.
const FIRST = ["eurusd", "or", "sp500", "aapl", "tlt"], MOST = 12, MOST_HELD = 8;
const kept = () => { const v = prefs.get("charts:values", null); return v == null ? FIRST : v.split(",").filter(Boolean); };
function keep(keys) {
  prefs.set("charts:values", keys.join(","));
  return refreshTab(true);
}
const close = finder($("#charts-search"), $("#charts-found"), (r) => {
  close();
  if (kept().includes(r.key)) { toast("Cette valeur est déjà dans la page.", "ok"); return; }
  if (kept().length >= MOST) { toast(`${MOST} graphiques ajoutés au plus : retirez-en un d'abord.`, "err"); return; }
  withLoader("Ajout du graphique…", () => keep([...kept(), r.key]));
}, (r) => !isRegional(r));                       // BRVM : pas encore d'historique à dessiner

// Bougies d'une carte de crypto : [unité, nombre, libellé]. Auto : depuis
// l'achat, ou un an sans position ; sinon l'unité la plus parlante pour la
// période choisie.
const PER_YEAR = 365;
function cardInterval(entryDate) {
  if (pageWin === "auto") return entryDate ? gridInterval({ entry_date: entryDate }) : ["1d", PER_YEAR, IV_NAME["1d"]];
  const iv = preferredInterval(pageWin);
  return [iv, Math.max(30, Math.ceil(spanOf(pageWin) / IV_SEC[iv])), IV_NAME[iv]];
}

// ---------- Une carte ----------
const lined = (s) => s.kind === "regime" || s.kind === "market";       // une courbe de clôtures et sa moyenne
function setTitle(card, s) {
  const h = card.querySelector("h2");
  if (s.r) h.replaceChildren(icon(sectionOf(s.r.section).icon), named(s.r, "span"), el("span", "sub", s.note));
  else h.replaceChildren(el("span", "", s.title));
  card.setAttribute("aria-label", `${s.r ? short(s.r) : s.title} : ouvrir le détail`);
}
function newCard(s, k) {
  const c = COLORS();
  const card = el("article", "card chart-card");
  card.style.animationDelay = (k * 60) + "ms";
  card.tabIndex = 0;
  card.setAttribute("role", "button");
  const head = el("div", "head"), side = el("span", "head-side");
  head.append(el("h2", "with-icon"), side);
  if (s.kind === "asset" || s.kind === "regime") {      // cours du moment
    const live = el("span", "live-tag");
    live.append(el("i"), el("span", "", "Direct"));
    side.append(live);
  }
  side.append(el("span", "val", "…"));
  if (s.kept) {
    const out = el("button", "chart-out", "×");
    out.type = "button";
    out.title = "Retirer ce graphique";
    out.setAttribute("aria-label", "Retirer ce graphique");
    out.addEventListener("click", (e) => { e.stopPropagation(); keep(kept().filter((x) => x !== s.r.key)); });
    side.append(out);
  }
  const lg = el("div", "legend");
  legend(lg, s.legend);
  const bar = zoomBar();
  const box = el("div", "chart-box");
  const foot = el("div", "chart-foot");
  foot.append(el("div", "mini-reading"), el("span", "open-hint", s.kind === "trial" ? "Cliquer pour ouvrir Vos sections" : "Cliquer pour l'analyse complète"));
  card.append(head, lg, bar.root, box, foot);
  setTitle(card, s);
  const open = () => (s.kind === "trial" ? location.assign("#sections") : s.r ? openValue(g.r || s.r) : openDetail(s));
  card.addEventListener("click", open);
  card.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === card) open(); });
  const chart = makeChart(box, { handleScroll: false, handleScale: false }, false, false);
  // La carte s'ouvre d'un clic : ni molette ni glisser sur le graphique,
  // le zoom passe par la barre (− + ↺).
  const g = { chart, card, lines: [], zoom: new TimeZoom(chart, bar.parts, { interactive: false, win: pageWin }) };
  if (!chart) return g;
  chart.timeScale().subscribeSizeChange(() => { if (!g.zoom.free) g.zoom.apply(); });
  const thin = { lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false };
  if (s.kind === "equity" || s.kind === "trial") {
    g.main = chart.addBaselineSeries({ ...baseline(c.up, c.down), priceLineVisible: false, ...LIVE });
  } else if (lined(s)) {
    g.main = chart.addLineSeries({ color: c.ink, lineWidth: 2, priceLineVisible: false, ...LIVE });
    g.sma = chart.addLineSeries({ color: c.sma, lineWidth: 2, priceLineVisible: false, crosshairMarkerVisible: false });
    if (s.kind === "market") g.high = chart.addLineSeries({ ...thin, color: c.accent, lineStyle: DASHED });
  } else {
    // Volume dans une bande à part en bas, sous les bougies.
    chart.priceScale("right").applyOptions({ scaleMargins: { top: 0.08, bottom: 0.24 } });
    g.vol = chart.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
    g.main = chart.addCandlestickSeries({ upColor: c.up, downColor: c.down, wickUpColor: c.up, wickDownColor: c.down, borderVisible: false });
    g.ma20 = chart.addLineSeries({ ...thin, color: cssVar("--s1") });
    g.ma50 = chart.addLineSeries({ ...thin, color: cssVar("--s2") });
  }
  return g;
}

// Valeur de la carte, qui s'illumine quand le nombre suivi change.
function setVal(g, text, cls, num) {
  const v = g.card.querySelector(".val");
  v.textContent = text;
  v.className = "val " + (cls || "");
  if (num != null) {
    flashValue(v, Number(v.dataset.v), num);
    v.dataset.v = num;
  }
}
function setReading(g, items) {
  g.card.querySelector(".mini-reading").replaceChildren(...items.map(([text, cls, reason]) => {
    const t = el("span", "tag " + (cls || "muted"), text);
    if (reason) t.title = reason;
    return t;
  }));
}
function setLive(g, stale) {
  const tag = g.card.querySelector(".live-tag");
  if (!tag) return;
  tag.classList.toggle("stale", !!stale);
  tag.lastChild.textContent = stale ? "En retard" : "Direct";
}
function setLines(g, position) {
  g.lines.forEach((l) => g.main.removePriceLine(l));
  g.lines = addPositionLines(g.main, position);
}

// Une carte refaite pendant une lecture (période changée, liste nouvelle) : son
// ancien graphique n'existe plus, y dessiner serait une erreur.
const gone = (g) => !charts.has(g.chart);
// Bougies d'une crypto avec leurs moyennes 20 et 50, leur volume, les
// achats et ventes du bot ; rend la réponse de l'API (null : carte refaite
// entre-temps). Les bougies de calcul des moyennes restent à gauche, hors de
// la période montrée.
async function drawAsset(g, asset, entryDate) {
  const c = COLORS(), [iv, lim] = cardInterval(entryDate);
  const d = await api(`/api/candles?asset=${asset}&interval=${iv}&limit=${lim + WARMUP}`);
  if (gone(g)) return null;
  const rows = candleRows(d.candles), closes = rows.map((r) => r.close);
  const line = (vals) => rows.map((r, i) => (vals[i] == null ? { time: r.time } : { time: r.time, value: vals[i] }));
  g.main.setData(candleData(d.candles));
  g.vol.setData(rows.map((r) => ({ time: r.time, value: r.volume, color: (r.close >= r.open ? c.up : c.down) + "55" })));
  g.ma20.setData(line(sma(closes, 20)));
  g.ma50.setData(line(sma(closes, 50)));
  g.main.setMarkers(tradeMarkers(d.markers, c));
  g.zoom.fixed = lim * IV_SEC[iv];               // « Auto » : depuis l'achat
  g.zoom.data(rows.map((r) => r.time));
  setLive(g, d.stale);
  setReading(g, quickReading(d.candles));
  return d;
}
const MARKET_AGE = 300000;                       // un marché n'a qu'une clôture par jour
async function drawMarket(g, s) {
  const m = await read(`/api/market?code=${encodeURIComponent(s.r.code)}&days=${PER_YEAR}`, MARKET_AGE), r = m.value;
  if (gone(g) || g.read === m) return;           // carte refaite, ou rien de neuf depuis le dernier tracé
  g.read = m;
  const drawn = (key) => m.points.filter((p) => p[key] != null).map((p) => ({ time: p.t, value: p[key] }));
  g.main.setData(drawn("close"));
  g.sma.setData(drawn("sma"));
  g.high.setData(drawn("high"));
  g.zoom.data(m.points.map((p) => p.t));
  if (!r) return;                                // pas encore dans le catalogue : la courbe seule
  g.r = r;
  setTitle(g.card, { ...s, r, note: s.note || sectionOf(r.section).name });
  setLines(g, r.position);
  setVal(g, `${fpx(r.close)} · ${fpct(r.d1, 1)}`, tone(r.d1), r.close);
  setReading(g, [
    [`Écart ${fpct(r.gap, 1)}`, r.gap == null ? "" : r.trend ? "up" : "down", "Écart à la moyenne de 150 séances : au-dessus, tendance haussière"],
    [RULE[r.buying][1], RULE[r.buying][0], why(r)],
    [`Clôture du ${fdate(r.day)}`, "", "Dernière séance lue"],
  ]);
}

// ---------- La page ----------
// Les cartes à montrer : portefeuilles, bitcoin, vos valeurs, positions.
function listed(reg, o, pos, sold) {
  const c = COLORS(), t = o.trial, held = t ? t.positions : [], keys = kept(), of = new Map(held.map((p) => [p.key, p]));
  const candles = [[c.up, "Bougies"], [cssVar("--s1"), "MM 20"], [cssVar("--s2"), "MM 50"], [c.muted, "Volume"]];
  const levels = [[c.accent, "Entrée", true], [c.down, "Stop de clôture (vente)"]];
  // Une valeur : la crypto en bougies, les autres par leurs clôtures.
  const value = (key, p, mine) => {
    const crypto = key.endsWith("/usdt"), code = key.split("/")[0], note = p ? "dans votre poche" : "";
    return { id: "value:" + key, kind: crypto ? "asset" : "market", held: p, kept: mine,
      r: p || (crypto ? coin(code) : { key, code, section: "indices", name: "…", en: "…" }), note: note || (crypto ? "Cryptos" : ""),
      legend: [...(crypto ? candles : [[c.ink, "Clôtures"], [c.sma, "Moyenne 150 séances"], [c.accent, "Niveau d'achat", true]]), ...(p ? levels : [])] };
  };
  return [
    ...(t && t.curve.length > 1 ? [{ id: "trial", kind: "trial", title: "Portefeuille fictif de vos sections", legend: [[c.up, "Au-dessus du départ"], [c.down, "En dessous du départ"]] }] : []),
    { id: "equity", kind: "equity", title: "Capital du bot", legend: [[c.accent, "Capital (USDT)"], [c.muted, "Capital de départ", true], [c.up, "▲ Achats du bot"], [c.down, "▼ Ventes du bot"]] },
    { id: "regime", kind: "regime", title: `Régime BTC · moyenne ${reg.sma} jours`, legend: [[c.ink, "BTC (clôture)"], [c.sma, `Moyenne ${reg.sma} j`]] },
    ...keys.map((key) => value(key, of.get(key), true)),
    ...held.filter((p) => !keys.includes(p.key)).slice(0, MOST_HELD).map((p) => value(p.key, p, false)),
    ...pos.map((p) => ({ id: "asset:" + p.asset, kind: "asset", r: coin(p.asset), note: `capital du bot · ${cardInterval(p.entry_date)[2]}`, bot: p,
      legend: [...candles, [c.up, "▲ Achats du bot"], ...levels, [c.down, "Stop catastrophe", true]] })),
    ...sold.map((x) => ({ id: "sold:" + x.asset, kind: "asset", r: coin(x.asset), note: `capital du bot, vendue · ${cardInterval(x.entry_date)[2]}`, sold: x,
      legend: [...candles, [c.up, "▲ Achat du bot"], [c.down, "▼ Vente du bot"]] })),
  ];
}
// Une courbe de capital, et ce qu'elle a fait sur la période de la page.
function drawCapital(g, pts, start, told) {
  g.main.applyOptions({ baseValue: { type: "price", price: start } });
  g.main.setData(pts);
  g.zoom.data(pts.map((p) => p.time));
  const last = pts[pts.length - 1], span = spanOf(pageWin);
  const seen = last && span ? pts.filter((p) => p.time >= last.time - span) : pts, first = seen[0];
  let peak = -Infinity, worst = 0;
  seen.forEach((p) => { peak = Math.max(peak, p.value); worst = Math.min(worst, p.value / peak - 1); });
  setVal(g, last ? fusd(last.value) : "—", "", last ? last.value : null);
  setReading(g, last && first ? [
    [`${pageWin === "auto" ? "Sur la courbe" : labelOf(pageWin)} ${fpct((last.value / first.value - 1) * 100, 1)}`, last.value >= first.value ? "up" : "down", "Variation du capital sur la période"],
    [`Baisse max ${fpct(worst * 100, 1)}`, worst < -0.1 ? "down" : "", "Plus forte baisse depuis un plus haut, sur la période"],
    told(first.time),
  ] : []);
}
function drawRegime(g, reg) {
  g.main.setData(uniq(reg.points.map((p) => ({ time: p.t, value: p.close }))));
  g.sma.setData(uniq(reg.points.map((p) => ({ time: p.t, value: p.sma }))));
  g.main.setMarkers(tradeMarkers(reg.markers, COLORS()));
  g.zoom.data(reg.points.map((p) => p.t));
  const l = reg.points[reg.points.length - 1];
  setVal(g, reg.bull ? "Haussier" : "Baissier", reg.bull ? "up" : "down");
  setLive(g, reg.stale);
  setReading(g, l ? [
    [`BTC ${fpx(l.close)}`, "", "Dernière clôture de BTC"],
    [`Écart ${fpct((l.close / l.sma - 1) * 100, 1)}`, l.close >= l.sma ? "up" : "down", `Écart à la moyenne ${reg.sma} jours : au-dessus, achats permis`],
    [reg.bull ? "Achats permis" : "Aucun achat", reg.bull ? "up" : "warn", "Règle du bot : BTC au-dessus de sa moyenne"],
  ] : []);
}
const plural = (n, word) => `${n} ${word}${n > 1 ? "s" : ""}`;
async function draw(s, { eq, reg, trial }) {
  const g = gridCharts.get(s.id);
  if (!g || !g.main) return;
  if (s.kind === "trial") {
    const pts = uniq(trial.curve.map(([day, value]) => ({ time: Date.parse(day) / 1000, value })));
    drawCapital(g, pts, trial.capital, () => [plural(trial.positions.length, "position"), "", "Positions ouvertes de vos sections"]);
  } else if (s.kind === "equity") {
    const pts = uniq(eq.points.map((p) => ({ time: p.t, value: p.v })));
    drawCapital(g, pts, pts.length ? pts[0].value : 0, (from) => [plural(eq.buys.filter((b) => b.t >= from).length, "achat"), "", "Achats du bot sur la période"]);
    g.main.setMarkers(buyMarkersOn(pts, eq.buys, COLORS(), true, eq.sells));
  } else if (s.kind === "regime") drawRegime(g, reg);
  else if (s.kind === "market") await drawMarket(g, s);
  else {
    const p = s.bot || s.sold, d = await drawAsset(g, s.r.code, p ? p.entry_date : s.held && s.held.since);
    if (!d) return;
    const last = d.candles[d.candles.length - 1];
    if (s.sold) setVal(g, `${fR(p.r)} · ${fdate(p.date)}`, tone(p.r));
    else if (s.bot) { setLines(g, d.position); setVal(g, `${fpx(p.price)} · ${fpct(p.pnl_pct, 1)}`, (p.pnl_pct || 0) >= 0 ? "up" : "down", p.price); }
    else {
      setLines(g, s.held);
      setVal(g, s.held ? `${fpx(last[4])} · ${fpct((last[4] / s.held.entry - 1) * 100, 1)}` : fpx(last && last[4]), s.held ? tone(last[4] - s.held.entry) : "", last && last[4]);
    }
  }
}

async function renderCharts() {
  const [eq, reg, pos, tr, o] = await Promise.all([api(`/api/equity?days=${daysFor(pageWin, 90)}`), api("/api/regime"), api("/api/positions"), api("/api/trades"),
    readOverview().catch(() => ({ trial: null }))]);
  const held = new Set(pos.positions.map((p) => p.asset));
  const month = Date.now() - 30 * 86400e3, soldSeen = new Set();
  const sold = tr.trades.filter((t) => t.entry_date && Date.parse(t.date) >= month && !held.has(t.asset)
    && !soldSeen.has(t.asset) && soldSeen.add(t.asset));
  const specs = listed(reg, o, pos.positions, sold), grid = $("#chart-grid");
  // Cartes refaites quand la liste change ou la période de la page (unités
  // de temps des cryptos) ; sinon mises à jour, leur zoom gardé.
  const ids = pageWin + "|" + specs.map((s) => s.id + (s.held ? "+" : "")).join("|");
  if (grid.dataset.ids !== ids) {
    gridCharts.forEach((g) => dropChart(g.chart));
    gridCharts.clear();
    grid.dataset.ids = ids;
    grid.replaceChildren(...specs.map((s, k) => {
      const g = newCard(s, k);
      gridCharts.set(s.id, g);
      return g.card;
    }));
  }
  // Une carte qui ne se lit pas le dit, sans arrêter les autres.
  await Promise.all(specs.map((s) => draw(s, { eq, reg, trial: o.trial }).catch((e) => {
    const g = gridCharts.get(s.id);
    if (g) setReading(g, [[e.message, "warn"]]);
  })));
}

register("charts", renderCharts, 15);

// Achat en temps réel : la carte de la crypto achetée s'illumine.
export function flashBuy(asset) {
  const g = gridCharts.get("asset:" + asset);
  if (!g) return;
  g.card.classList.remove("new-buy");
  void g.card.offsetWidth;
  g.card.classList.add("new-buy");
}
