// Panneau TrendGuard, « Trading manuel » : le filtre de marché et la carte de
// chaleur. Toutes les valeurs des six sections, triées et filtrées sur ce que le
// catalogue du bot mesure chaque jour (trendguard/catalogue.py). Un filtre se garde
// sous un nom ; la liste s'exporte pour un tableur.

import { $, button, card, el, fpct, fpx, nf, prefs, toast, tone, typed, verbatim } from "../core.js";
import { fcompact } from "../analyse.js";
import { matches, readValues, RULE, ruleTag, SECTIONS, short } from "../valeurs.js";
import { trade } from "./bureau.js";
import { bare, many } from "./mots.js";
import { check, choice, entry, field, pick } from "./pieces.js";

const STEP = 60, KEPT_MOST = 12, HEAT_MOST = 400;
const COLS = [["name", "Valeur"], ["close", "Cours"], ["d1", "Jour"], ["d7", "7 j"], ["d30", "30 j"], ["d365", "1 an"], ["gap", "Écart MM 150"], ["m90", "Élan 90 j"], ["high", "Plus haut 30 j"], ["stop_pct", "Stop (3 × vol.)"], ["volume", "Volume"], ["buying", "Règle du bot"]];
const HELP = { gap: "Écart à la moyenne de 150 séances : au-dessus, tendance haussière", m90: "Pente des 90 dernières séances, en unités de volatilité", high: "Distance à son plus haut de 30 séances",
  stop_pct: "Où tomberait le stop de la règle du bot : une valeur agitée demande un stop plus large", volume: "Échangé par jour, là où il est publié" };
const SPANS = [["d1", "Jour"], ["d7", "7 j"], ["d30", "30 j"], ["d365", "1 an"]];
// Des filtres tout prêts : ce qu'ils règlent, et le tri.
const READY = [
  ["Achats de la règle", { rule: "signal" }, "high", false], ["Proches d'un achat", { rule: "proche" }, "high", false],
  ["En hausse sur 30 j", { d30: 5, trend: true }, "d30", false], ["En repli dans une hausse", { trend: true, d7: null, d7max: -3 }, "d7", true],
  ["Les plus échangées", {}, "volume", false], ["Calmes", { trend: true, volmax: 6 }, "stop_pct", true], ["Tout", {}, "name", true],
];
const EMPTY = { q: "", sections: SECTIONS.map((s) => s.id), rule: "", d1: null, d7: null, d7max: null, d30: null, volmax: null, trend: false };
let F = { ...EMPTY }, sort = "d30", up = false, most = STEP, rows = [], span = "d1", ui = {}, view = "table";

// ---------- Filtrer ----------
const over = (v, least) => least == null || (v != null && v >= least);
const under = (v, high) => high == null || (v != null && v <= high);
const kept = () => rows.filter((r) => F.sections.includes(r.section) && (!F.rule || r.buying === F.rule) && over(r.d1, F.d1) && over(r.d7, F.d7) && under(r.d7, F.d7max)
  && over(r.d30, F.d30) && under(r.stop_pct, F.volmax) && (!F.trend || r.trend) && (!F.q || matches(r, F.q)));
function ordered(list) {
  const of = (r) => (sort === "name" ? short(r) : sort === "buying" ? Object.keys(RULE).indexOf(r.buying) : r[sort]);
  return list.sort((a, b) => {
    const x = of(a), y = of(b);
    if (x == null || y == null) return (x == null) - (y == null);        // une valeur inconnue reste en bas, quel que soit le sens
    const d = typeof x === "string" ? x.localeCompare(y) : x - y;
    return up ? d : -d;
  });
}

// ---------- Tableau ----------
function drawTable(list) {
  const table = el("table", "tr-table"), head = el("tr"), body = el("tbody"), thead = el("thead");
  COLS.forEach(([id, text]) => {
    const th = el("th"), b = button(text, "tr-sort", () => { if (sort === id) up = !up; else { sort = id; up = id === "name"; } draw(); });
    if (sort === id) b.append(el("span", "", up ? " ↑" : " ↓"));
    if (HELP[id]) b.title = HELP[id];
    th.scope = "col";
    th.setAttribute("aria-sort", sort !== id ? "none" : up ? "ascending" : "descending");
    th.append(b);
    head.append(th);
  });
  thead.append(head);
  list.slice(0, most).forEach((r) => {
    const tr = el("tr", "click"), name = el("td"), close = el("td", "num"), pct = (v, d = 1) => el("td", "num " + tone(v, d), fpct(v, d));
    name.append(verbatim("strong", "", short(r)), el("span", "sub", SECTIONS.find((s) => s.id === r.section).name));
    close.append(fpx(r.close), el("span", "sub", r.unit));
    tr.append(name, close, pct(r.d1), pct(r.d7), pct(r.d30), pct(r.d365), pct(r.gap), el("td", "num " + tone(r.m90), r.m90 == null ? "–" : nf(2).format(r.m90)),
      pct(r.high), el("td", "num", r.stop_pct == null ? "–" : `${nf(1).format(r.stop_pct)} %`), el("td", "num", r.volume ? fcompact(r.volume) : "–"));
    const rule = el("td");
    rule.append(ruleTag(r));
    tr.append(rule);
    tr.tabIndex = 0;
    tr.addEventListener("click", () => trade(r.key));
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter") trade(r.key); });
    body.append(tr);
  });
  table.append(thead, body);
  const wrap = el("div", "table-wrap"), more = button(`Montrer ${many(Math.max(0, Math.min(STEP, list.length - most)), "valeur")} de plus`, "btn ghost small", () => { most += STEP; draw(); });
  wrap.append(table);
  more.hidden = list.length <= most;
  ui.out.replaceChildren(list.length ? wrap : el("p", "hint", "Aucune valeur ne remplit ces conditions : élargissez le filtre."), more);
}

// ---------- Carte de chaleur ----------
function drawHeat(list) {
  const root = el("div", "tr-heat");
  SECTIONS.filter((s) => F.sections.includes(s.id)).forEach((s) => {
    const mine = list.filter((r) => r.section === s.id && r[span] != null).sort((a, b) => b[span] - a[span]);
    if (!mine.length) return;
    const box = el("section", "tr-heat-part"), tiles = el("div", "tr-tiles"), step = [...mine].map((r) => Math.abs(r[span])).sort((a, b) => a - b)[Math.floor(mine.length * 0.9)] || 1;
    const ups = mine.filter((r) => r[span] > 0).length;
    box.append(el("h3", "", s.name), el("span", "sub", `${ups} en hausse sur ${mine.length}`));
    tiles.append(...mine.slice(0, HEAT_MOST).map((r) => {
      const b = button("", "tr-tile " + (r[span] >= 0 ? "up" : "down"), () => trade(r.key));
      b.style.setProperty("--heat", `${Math.round(12 + 68 * Math.min(1, Math.abs(r[span]) / step))}%`);
      b.append(verbatim("strong", "", short(r)), el("span", "num", fpct(r[span], 1)));
      return b;
    }));
    box.append(tiles);
    root.append(box);
  });
  ui.out.replaceChildren(el("p", "sub", "Une case par valeur, de la plus forte hausse à la plus forte baisse. La couleur s'intensifie par rapport aux autres valeurs de la même section : une devise bouge moins qu'une crypto."), root);
}
function draw() {
  const list = ordered(kept());
  ui.count.textContent = `${many(list.length, "valeur")} sur ${rows.length}`;
  ui.spans.hidden = view !== "heat";
  if (view === "heat") drawHeat(list); else drawTable(list);
}

// ---------- Filtres gardés, export ----------
const saved = () => { try { const v = JSON.parse(prefs.get("trade:filters", "[]")); return Array.isArray(v) ? v : []; } catch { return []; } };
function apply(f, by, asc) {
  F = { ...EMPTY, q: F.q, ...f };
  [sort, up, most] = [by, asc, STEP];
  fill();
  draw();
}
function drawSaved() {
  ui.saved.replaceChildren(...READY.map(([name, f, by, asc]) => button(name, "chip", () => apply(f, by, asc))), ...saved().map((x, k) => {
    const b = verbatim("button", "chip mine", x.name);
    b.type = "button";
    b.title = "Clic : appliquer. Clic droit : supprimer ce filtre.";
    b.addEventListener("click", () => apply(x.f, x.sort, x.up));
    b.addEventListener("contextmenu", (e) => { e.preventDefault(); prefs.set("trade:filters", JSON.stringify(saved().filter((_, i) => i !== k))); drawSaved(); });
    return b;
  }));
}
function save(name) {
  if (!name) return;
  if (saved().length >= KEPT_MOST) { toast(`${KEPT_MOST} filtres au plus : supprimez-en un (clic droit).`, "err"); return; }
  prefs.set("trade:filters", JSON.stringify([...saved().filter((x) => x.name !== name), { name, f: { ...F, q: "" }, sort, up }]));
  drawSaved();
}
export function download(name, text) {                   // un fichier pour tableur : avec sa marque UTF-8
  const a = document.createElement("a"), url = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv;charset=utf-8" }));
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
function exported() {
  const cell = (v) => (v == null ? "" : typeof v === "number" ? String(v).replace(".", ",") : `"${String(v).replace(/"/g, '""')}"`);
  const head = ["Valeur", "Section", ...COLS.slice(1).map((c) => c[1])];
  const lines = ordered(kept()).map((r) => [short(r), SECTIONS.find((s) => s.id === r.section).name, ...COLS.slice(1).map(([id]) => (id === "buying" ? RULE[r.buying][1] : r[id]))]);
  download(`valeurs-${new Date().toISOString().slice(0, 10)}.csv`, [head, ...lines].map((l) => l.map(cell).join(";")).join("\r\n"));
}

// ---------- Construction ----------
function fill() {
  [["d1", ui.d1], ["d7", ui.d7], ["d30", ui.d30], ["volmax", ui.volmax]].forEach(([k, x]) => { x.value = F[k] == null ? "" : bare(F[k]); });
  ui.rule.value = F.rule;
  ui.trend.box.checked = F.trend;
  ui.sections.forEach((b, id) => b.setAttribute("aria-pressed", String(F.sections.includes(id))));
}
export function start(host) {
  const number = (k) => { const x = entry("%"); x.addEventListener("input", () => { F[k] = typed(x.value); most = STEP; draw(); }); return x; };
  const q = el("input", "find-value"), sections = el("div", "tr-quick"), form = el("div", "toolbar tr-filters"), tools = el("div", "toolbar tr-seen"), name = entry("Nom du filtre", "text");
  q.type = "search";
  q.placeholder = "Chercher parmi toutes les valeurs…";
  q.setAttribute("aria-label", "Chercher parmi toutes les valeurs");
  q.addEventListener("input", () => { F.q = q.value; most = STEP; draw(); });
  ui = { d1: number("d1"), d7: number("d7"), d30: number("d30"), volmax: number("volmax"), sections: new Map(), out: el("div"), count: el("strong", "num"), saved: el("div", "tr-quick") };
  SECTIONS.forEach((s) => {
    const b = button(s.name, "chip", () => { F.sections = F.sections.includes(s.id) ? F.sections.filter((x) => x !== s.id) : [...F.sections, s.id]; fill(); draw(); });
    ui.sections.set(s.id, b);
    sections.append(b);
  });
  ui.rule = pick([["", "Peu importe"], ...Object.entries(RULE).filter(([k]) => k).map(([k, v]) => [k, v[1]])], "", (v) => { F.rule = v; draw(); });
  ui.trend = check("Au-dessus de sa moyenne de 150 séances", false, (on) => { F.trend = on; draw(); });
  form.append(field("Règle du bot", ui.rule), field("Jour, au moins", ui.d1), field("7 j, au moins", ui.d7), field("30 j, au moins", ui.d30), field("Stop, au plus", ui.volmax), ui.trend);
  ui.spans = choice("Période de la carte", SPANS, span, (k) => { span = k; draw(); });
  tools.append(choice("Présentation", [["table", "Liste"], ["heat", "Carte de chaleur"]], view, (k) => { view = k; draw(); }), ui.spans, ui.count,
    button("Exporter pour un tableur", "btn ghost small", exported), name, button("Garder ce filtre", "btn ghost small", () => { save(name.value.trim()); name.value = ""; }));
  const c = card("Filtre de marché", el("p", "hint", "Toutes les valeurs suivies, au même titre. Un clic sur une ligne l'ouvre dans « Trader ». Ces chiffres décrivent le passé : ils ne prédisent rien."), ui.saved, q, sections, form, tools, ui.out);
  host.append(c);
  drawSaved();
  fill();
}
export async function render() {
  const d = await readValues();
  if (d.rows === rows) return;                           // pas de nouvelle lecture
  rows = d.rows;
  if (!$("#page-trading .tr-filters input:focus")) draw();
}
