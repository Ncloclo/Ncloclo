// Panneau TrendGuard, « Trading auto » : ce que vaut la bourse de l'équipe, face à
// ses rivales (la technique seule, la règle du bot, le bitcoin gardé), et ce
// qu'elle tient. On regarde ; rien ne se vend d'ici.

import { baseline, COLORS, dropChart, LIVE, makeChart, uniq } from "../charts.js";
import { card, cssVar, el, fdate, fpct, fpx, fR, ftime, fusd, t, tone, verbatim } from "../core.js";
import { gain, lasting, many, part, sum } from "../trading/mots.js";
import { facts, figure } from "../trading/pieces.js";
import { short } from "../valeurs.js";
import { LEFT, SECTIONS } from "./mots.js";

let ui = null, chart = null, team = null, rule = null, last = null;
export function start(strip, host) {
  ui = { strip, curve: el("div", "chart au-curve"), none: el("p", "hint", "La courbe commencera à la première position."), versus: el("div"), held: el("div"), done: el("div") };
  const side = el("div", "tr-below");
  const left = el("div");
  left.append(ui.curve, ui.none);
  side.append(left, ui.versus);
  host.append(card("Ce qu'elle tient", ui.held), card("L'équipe face à ses rivales", side), card("Trades clos", ui.done));
}

const rival = (v, name) => { const r = v.rivals[v.rivals.length - 1]; return r && r[name] != null ? (r[name] - 1) * 100 : null; };
export function strip(v) {
  const a = v.account;
  ui.strip.replaceChildren(
    figure("Bourse de l'équipe", fusd(a.value), `${gain(a.gain)} (${fpct(a.gain_pct)})`, tone(a.gain)),
    figure("Investi", fusd(a.invested), `${many(v.positions.length, "position")} · ${many(v.orders.length, "ordre")} en attente`),
    figure("Risque ouvert", fusd(a.risk), `${part(a.risk_pct)} si tous les stops sont touchés`, a.risk_pct > 8 ? "down" : ""),
    figure("La technique seule", fpct(rival(v, "alone")), "sans l'équipe", tone(rival(v, "alone"))),
    figure("La règle du bot", fpct(rival(v, "rule")), "sur les mêmes sections", tone(rival(v, "rule"))),
    figure("Bitcoin conservé", fpct(a.bitcoin_pct), "sur la même période", tone(a.bitcoin_pct)));
}

function table(head, rows, empty) {
  if (!rows.length) return el("p", "hint", empty);
  const wrap = el("div", "table-wrap"), tab = el("table", "tr-table"), thead = el("thead"), tr = el("tr"), body = el("tbody");
  head.forEach((x) => { const th = el("th", "", x); th.scope = "col"; tr.append(th); });
  thead.append(tr);
  rows.forEach((cells) => {
    const row = el("tr");
    cells.forEach(([x, cls]) => { const td = el("td", cls || ""); td.append(x); row.append(td); });
    body.append(row);
  });
  tab.append(thead, body);
  wrap.append(tab);
  return wrap;
}
function named(x, technique) {                          // une valeur, sa section, la technique qui l'a choisie
  const box = el("div");
  box.append(verbatim("strong", "", short(x)), el("span", "sub", SECTIONS[x.section] || ""));
  if (technique) box.append(el("span", "sub", technique));
  return box;
}
const two = (main, under) => { const box = el("div"); box.append(el("span", "", main), el("span", "sub", under)); return box; };
export function lines(v, names) {
  const waiting = v.orders.map((o) => [[named(o, names[o.section])], [el("span", "sub", "en attente de l'ouverture")], [fpx(o.price), "num"], ["–"], ["–"], [sum(Math.round(o.amount)), "num"]]);
  const held = v.positions.map((p) => [[named(p, names[p.section])], [lasting(v.now - p.at)], [fpx(p.price), "num"], [two(fpct(p.gain_pct), fR(p.r)), "num " + tone(p.gain_pct)],
    [p.closing ? two(fpx(p.closing), fpct((p.closing / (p.price || p.entry) - 1) * 100, 1)) : "–", "num"], [sum(Math.round(p.value)), "num"]]);
  ui.held.replaceChildren(table(["Valeur", "Tenue", "Cours", "Gain", "Stop de clôture", "Montant"], [...held, ...waiting], "Aucune position : l'équipe attend un signal."));
  const done = v.results.map((r) => [[named(r)], [ftime(r.left)], [gain(r.pnl), "num " + tone(r.pnl)], [fR(r.r), "num " + tone(r.r)], [LEFT[r.why] || r.why], [lasting(r.left - r.at)]]);
  ui.done.replaceChildren(table(["Valeur", "Vendue le", "Résultat", "En R", "Pourquoi", "Tenue"], done, "Aucun trade clos."));
}

// ---------- La courbe ----------
export function restyle() {
  dropChart(chart);
  chart = team = rule = null;
  if (last) curve(last);
}
export function curve(v) {
  last = v;
  const a = v.account, pts = uniq(v.curve.map(([at, x]) => ({ time: Math.floor(at), value: x })));
  ui.curve.hidden = pts.length < 2;
  ui.none.hidden = pts.length >= 2;
  ui.versus.replaceChildren(facts([["L'équipe", fpct(a.gain_pct), tone(a.gain_pct)], ["La technique de chaque section, sans l'équipe", fpct(rival(v, "alone")), tone(rival(v, "alone"))],
    ["La règle gelée du bot, sur les mêmes sections", fpct(rival(v, "rule")), tone(rival(v, "rule"))], a.bitcoin_pct != null && ["Bitcoin conservé sans rien faire", fpct(a.bitcoin_pct), tone(a.bitcoin_pct)],
    ["Pire baisse depuis un sommet", fpct(-Math.abs(a.fall_pct || 0)), a.fall_pct ? "down" : ""], v.since && ["Depuis le", fdate(v.since)]]));
  if (pts.length < 2) return;
  if (!chart) {
    const c = COLORS();
    chart = makeChart(ui.curve, { handleScroll: false, handleScale: false }, false);
    if (!chart) return;
    rule = chart.addLineSeries({ color: cssVar("--muted"), lineWidth: 1, priceLineVisible: false, title: t("Règle du bot") });
    team = chart.addBaselineSeries({ ...baseline(c.up, c.down), priceLineVisible: false, title: t("L'équipe"), ...LIVE });
  }
  team.applyOptions({ baseValue: { type: "price", price: a.capital } });
  team.setData(uniq([...pts, { time: Math.floor(v.now), value: a.value }]));
  rule.setData(uniq(v.rivals.map((r) => ({ time: Math.floor(Date.parse(`${r.day}T00:30:00Z`) / 1000), value: a.capital * r.rule }))));
  chart.timeScale().fitContent();
}
