// Panneau TrendGuard, « Trading manuel » : votre bilan. Ce que disent vos trades
// clos, avec la marge d'erreur de leur moyenne : avant une trentaine de trades, un
// bon résultat ne prouve rien, et c'est dit. Calculs : trendguard/manuel_bilan.py.

import { api, button, card, cssVar, el, fdate, fpct, fpx, fR, ftime, fusd, nf, sign, t, tone, verbatim } from "../core.js";
import { baseline, COLORS, dropChart, LIVE, makeChart, uniq } from "../charts.js";
import { fold, sure } from "../formes.js";
import { RULE, sectionOf, short } from "../valeurs.js";
import { act, B } from "./bureau.js";
import { download } from "./marche.js";
import { gain, HOW, kindName, lasting, many, part, sum } from "./mots.js";
import { entry, facts, field, figure } from "./pieces.js";
import { note } from "./tableaux.js";

const LINES = 40, DAY = 86400;
let ui = {}, H = null, chart = null, curve = null, bitcoin = null, most = LINES, opened = null, drawn = "";
const R = (v) => (v == null ? "–" : fR(v));

// ---------- Le verdict, en clair ----------
function verdict(s, enough) {                            // les mots de manuel_bilan.verdict
  return {
    aucun: ["muted", "Aucun trade clos pour l'instant : votre bilan commencera à la première vente."],
    peu: ["warn", `${many(s.n, "trade")} clos : trop peu pour juger une méthode. Comptez-en au moins ${enough}.`],
    sans_stop: ["warn", `Trop de trades sans stop pour juger : sans stop, un trade n'a pas de risque de départ. Comptez-en au moins ${enough} avec un stop.`],
    prouve: ["up", "Vos gains dépassent la part du hasard sur ces trades. Rien ne garantit la suite."],
    hasard: ["warn", "Vous gagnez en moyenne, mais la marge d'erreur comprend zéro : la chance peut encore l'expliquer."],
    perd: ["down", "Vos trades perdent en moyenne : relisez ce qui les distingue ci-dessous."],
  }[s.verdict];
}
function figures(s, enough) {
  const [cls, text] = verdict(s, enough), box = el("div", "kpis tr-figs");
  box.append(
    figure("Trades clos", nf(0).format(s.n), s.n ? `${many(s.won, "gagnant")}, ${many(s.lost, "perdant")}` : ""),
    figure("Résultat", gain(s.pnl), `dont ${fusd(s.fees)} de frais`, tone(s.pnl)),
    figure("Réussite", part(s.win_pct, 0), s.payoff ? `gain moyen ${nf(1).format(s.payoff)} fois la perte moyenne` : ""),
    figure("Par trade, en R", R(s.mean_r), s.margin_r == null ? "" : `marge d'erreur ±${nf(2).format(s.margin_r)}`, tone(s.mean_r)),
    figure("Gains pour 1 perdu", s.factor == null ? "–" : nf(2).format(s.factor), "au-dessus de 1, vous gagnez"),
    figure("Séries", `${s.best_run} / ${s.worst_run}`, "gains et pertes d'affilée"),
    figure("Durée médiane", lasting(s.held), s.heat == null ? "" : `vos gagnants baissent d'abord de ${nf(2).format(s.heat)} R`),
    figure("Sans stop", nf(0).format(s.without_stop || 0), "trades ouverts sans protection"));
  return [el("p", "tr-verdict " + cls, text), box];
}

// ---------- Répartitions ----------
const NAMES = { section: (x) => (sectionOf(x) || { name: "Autre" }).name, rule: (x) => (x && RULE[x] ? RULE[x][1] : "Sans avis"), kind: kindName,
  why: (x) => ({ stop: "Stop", suiveur: "Stop suiveur", objectif: "Objectif", manuel: "Vendu par vous" }[x] || HOW[x] || x), tag: (x) => x || "Sans étiquette" };
const TITLES = [["section", "Par section"], ["rule", "Avec ou contre la règle du bot"], ["why", "Par sortie"], ["kind", "Par type d'ordre"], ["tag", "Par étiquette"]];
function split(name, title, rows) {
  const box = el("div", "tr-split"), list = el("ul", "tr-bars"), top = Math.max(...rows.map((r) => Math.abs(r.pnl)), 1);
  list.append(...rows.map((r) => {
    const li = el("li"), bar = el("i", r.pnl >= 0 ? "up" : "down"), said = NAMES[name](r.name);
    bar.style.width = `${Math.round((Math.abs(r.pnl) / top) * 100)}%`;
    li.append(name === "tag" && r.name ? verbatim("span", "", said) : el("span", "", said), el("span", "sub", `${many(r.n, "trade")} · ${part(r.win_pct, 0)}`), el("span", "num " + tone(r.pnl), gain(r.pnl)), el("span", "num sub", R(r.mean_r)), bar);
    return li;
  }));
  box.append(el("h3", "", title), list);
  return box;
}
function spread(rows) {                                  // combien de trades à chaque résultat, en R
  const top = Math.max(...rows.map((r) => r.n), 1), box = el("div", "tr-hist"), root = el("div", "tr-split");
  box.setAttribute("role", "img");
  box.setAttribute("aria-label", "Répartition des trades selon leur résultat en R");
  box.append(...rows.map((r) => {
    const col = el("div", "tr-col"), bar = el("i", r.from >= 0 ? "up" : "down");
    bar.style.height = `${Math.round((r.n / top) * 100)}%`;
    col.title = many(r.n, "trade");
    col.append(el("b", "num", r.n ? String(r.n) : ""), bar, el("span", "num", `${sign(r.from)}${nf(Number.isInteger(r.from) ? 0 : 1).format(Math.abs(r.from))}`));
    return col;
  }));
  root.append(el("h3", "", "Répartition des résultats, en R"), box, el("p", "sub", "Chaque barre commence au résultat écrit dessous. Une bonne méthode perd souvent peu et gagne parfois beaucoup."));
  return root;
}

// ---------- Courbe ----------
// Le bitcoin gardé avec la même somme depuis le premier jour : sans lui, une
// courbe qui monte ne dit pas si vos choix y sont pour quelque chose.
async function drawBitcoin(h) {
  const a = h.account, age = Date.now() / 1000 - a.since, [iv, step] = age < 7 * DAY ? ["15m", 900] : age < 30 * DAY ? ["1h", 3600] : ["1d", DAY];
  if (a.bitcoin_pct == null) return;
  const d = await api(`/api/trading/candles?key=${encodeURIComponent("btc/usdt")}&interval=${iv}&limit=${Math.min(1000, Math.ceil(age / step) + 2)}`);
  if (h !== H || !bitcoin || !d.price) return;
  const base = d.price / (1 + a.bitcoin_pct / 100), now = Math.floor(Date.now() / 1000);
  const pts = d.candles.map((r) => ({ time: r[0] + step, value: (a.capital * r[4]) / base })).filter((x) => x.time > a.since && x.time < now);
  bitcoin.setData(uniq([{ time: Math.floor(a.since), value: a.capital }, ...pts, { time: now, value: (a.capital * d.price) / base }]));
  chart.timeScale().fitContent();
}
export function restyle() {                              // autre thème : les couleurs changent
  dropChart(chart);
  chart = curve = bitcoin = null;
  if (H) drawCurve(H);
}
function drawCurve(h) {
  const pts = uniq(h.curve.map(([t, v]) => ({ time: Math.floor(t), value: v }))), a = h.account;
  ui.curve.hidden = pts.length < 2;
  ui.noCurve.hidden = pts.length >= 2;
  ui.versus.replaceChildren(facts([["Votre bourse", fpct(a.gain_pct), tone(a.gain_pct)], a.bitcoin_pct != null && ["Bitcoin conservé sans rien faire, même période", fpct(a.bitcoin_pct), tone(a.bitcoin_pct)],
    ["Pire baisse depuis un sommet", fpct(-Math.abs(a.fall_pct || 0)), a.fall_pct ? "down" : ""], ["Depuis le", fdate(a.since * 1000)]]));
  if (pts.length < 2) return;
  if (!chart) {
    const c = COLORS();
    chart = makeChart(ui.curve, { handleScroll: false, handleScale: false }, false);
    if (!chart) return;
    bitcoin = chart.addLineSeries({ color: cssVar("--muted"), lineWidth: 1, priceLineVisible: false, title: t("Bitcoin conservé") });
    curve = chart.addBaselineSeries({ ...baseline(c.up, c.down), priceLineVisible: false, title: t("Votre bourse"), ...LIVE });
  }
  curve.applyOptions({ baseValue: { type: "price", price: a.capital } });
  curve.setData(uniq([...pts, { time: Math.floor(Date.now() / 1000), value: a.value }]));
  chart.timeScale().fitContent();
  drawBitcoin(h).catch(() => { /* cours du bitcoin illisible : le chiffre reste écrit dessous */ });
}

// ---------- Trades ----------
function trades(h) {
  const table = el("table", "tr-table"), thead = el("thead"), head = el("tr"), body = el("tbody"), wrap = el("div", "table-wrap");
  ["Valeur", "Vendu le", "Achat", "Vente", "Résultat", "En R", "Sortie", "Durée", "Étiquette", ""].forEach((x) => { const th = el("th", "", x); th.scope = "col"; head.append(th); });
  thead.append(head);
  h.trades.slice(0, most).forEach((t) => {
    const tr = el("tr"), cells = [verbatim("strong", "", short(t)), ftime(t.left), fpx(t.entry), fpx(t.exit), `${gain(t.pnl)}`, R(t.r), HOW[t.why] || t.why, lasting(t.left - t.at), t.tag ? verbatim("span", "tag muted", t.tag) : "–",
      button(opened === t.id ? "Fermer" : "Note", "btn ghost small", () => { opened = opened === t.id ? null : t.id; show(); })];
    cells.forEach((x, k) => { const td = el("td", k === 4 || k === 5 ? "num " + tone(t.pnl) : ""); td.append(x); tr.append(td); });
    body.append(tr);
    if (opened !== t.id) return;
    const line = el("tr", "tr-open"), td = el("td");
    td.colSpan = cells.length;
    td.append(note(t));
    line.append(td);
    body.append(line);
  });
  table.append(thead, body);
  wrap.append(table);
  const more = button("Montrer les suivants", "btn ghost small", () => { most += LINES; show(); });
  more.hidden = h.trades.length <= most;
  return h.trades.length ? [wrap, more] : [el("p", "hint", "Aucun trade clos.")];
}

// ---------- La bourse ----------
function past(h) {
  if (!h.past.length) return [];
  return [fold("tr:past", `Bourses terminées (${h.past.length})`, ...h.past.map((x) => facts([["Dates", `${fdate(x.since * 1000)} → ${fdate(x.ended * 1000)}`], ["Départ", sum(x.capital)], ["Fin", `${fusd(x.value)} (${fpct((x.value / x.capital - 1) * 100)})`, tone(x.value - x.capital)],
    ["Trades clos", String(x.n)], x.mean_r != null && ["Par trade", R(x.mean_r)]])))];
}
function purse() {
  const amount = entry("USDT"), line = el("div", "toolbar");
  amount.value = String(B.view ? B.view.limits.start : 10000);
  line.append(field("Nouvelle bourse de", amount), sure("Recommencer", "btn danger small", "Confirmer : tout reprendre à zéro", async (b) => { if (await act("restart", { capital: amount.value }, b)) await render(true); }));
  return line;
}

function show() {
  const h = H, s = h.stats;
  ui.top.replaceChildren(...figures(s, h.enough));
  ui.splits.replaceChildren(...(s.n ? [spread(h.spread), ...TITLES.filter(([k]) => h.by[k] && h.by[k].length).map(([k, title]) => split(k, title, h.by[k]))] : [el("p", "hint", "Les répartitions s'afficheront avec vos premiers trades clos : par section, selon l'avis de la règle du bot, par sortie, par étiquette.")]));
  ui.trades.replaceChildren(...trades(h));
  ui.past.replaceChildren(...past(h));
  drawCurve(h);
}
export function start(host) {
  ui = { top: el("div"), splits: el("div", "tr-splits"), trades: el("div"), past: el("div"), curve: el("div", "tr-curve"), versus: el("div"), noCurve: el("p", "hint", "La courbe commence avec vos premières heures de trading : un point toutes les demi-heures.") };
  const list = card("Vos trades clos", ui.trades), out = button("Exporter pour un tableur", "btn ghost small", async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    try { const f = await api("/api/trading/export"); download(f.name, f.csv.replace(/^\ufeff/, "")); } finally { b.disabled = false; }
  });
  list.querySelector(".card-head").append(out);
  const both = el("div", "tr-versus");
  both.append(ui.curve, ui.noCurve, ui.versus);
  host.append(card("Votre bilan", ui.top), card("Votre bourse face au bitcoin", both), card("Ce qui marche, ce qui ne marche pas", ui.splits), list,
    card("Recommencer", el("p", "hint", "Une nouvelle bourse fictive ; l'ancienne est archivée en entier et son résumé reste ici."), purse(), ui.past));
}
export async function render(force = false) {
  const h = await api("/api/trading/history"), now = JSON.stringify([h.stats, h.trades.length, h.curve.length, h.past.length, h.trades.map((t) => t.tag + t.note)]);
  if (!force && now === drawn) return;
  drawn = now;
  H = h;
  show();
}
