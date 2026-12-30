// Panneau TrendGuard, « Trading manuel » : vos positions, vos ordres en attente et
// ce qui vient de se passer. Une ligne s'ouvre pour changer le stop, l'objectif ou
// le stop suiveur, et pour vendre tout ou partie.

import { button, el, fpct, fpx, fR, ftime, fusd, tone, typed, verbatim, writePx } from "../core.js";
import { sure } from "../formes.js";
import { short } from "../valeurs.js";
import { act, B, choose, follow } from "./bureau.js";
import { ACTED, detail, gain, lasting, session, sum, waiting } from "./mots.js";
import { choice, entry, field } from "./pieces.js";

let tab = "positions", box = null, tabs = null, opened = null, drawn = "";
const named = (r) => { const b = button("", "tr-link", () => choose(r.key)); b.append(verbatim("strong", "", short(r))); return b; };
const editing = () => !!box && box.contains(document.activeElement) && document.activeElement.matches("input");

function row(cells, more, id) {
  const tr = el("tr"), out = [tr];
  cells.forEach(([value, cls]) => { const td = el("td", cls || ""); td.append(value ?? "–"); tr.append(td); });
  if (more && opened === id) {
    const line = el("tr", "tr-open"), td = el("td");
    td.colSpan = cells.length;
    td.append(more());
    line.append(td);
    out.push(line);
  }
  return out;
}
function grid(head, lines, empty) {
  const wrap = el("div", "table-wrap"), table = el("table", "tr-table"), thead = el("thead"), tr = el("tr"), body = el("tbody");
  head.forEach((h) => { const th = el("th", "", h); th.scope = "col"; tr.append(th); });
  thead.append(tr);
  body.append(...lines.flat());
  table.append(thead, body);
  wrap.append(table);
  return lines.length ? wrap : el("p", "hint", empty);
}
const toggle = (id) => button(opened === id ? "Fermer" : "Gérer", "btn ghost small", () => { opened = opened === id ? null : id; draw(true); });

// ---------- Positions ----------
function manage(p) {                                     // changer une position, la vendre
  const root = el("div", "tr-manage"), sell = el("div", "toolbar"), stop = entry("Cours"), target = entry("Cours"), trail = entry("%"), save = el("div", "toolbar");
  stop.value = writePx(p.own_stop);
  target.value = writePx(p.target);
  trail.value = p.trail_pct ? writePx(p.trail_pct) : "";
  save.append(field("Stop", stop), field("Objectif", target), field("Stop suiveur, en %", trail),
    button("Enregistrer", "btn small", async (e) => { if (await act("position", { do: "change", id: p.id, stop: typed(stop.value) ?? "", target: typed(target.value) ?? "", trail_pct: typed(trail.value) ?? "" }, e.currentTarget)) { opened = null; draw(true); } }),
    ...(p.price > p.even ? [button("Stop au seuil de rentabilité", "btn ghost small", async (e) => { if (await act("position", { do: "change", id: p.id, even: true }, e.currentTarget)) { opened = null; draw(true); } })] : []));
  sell.append(...[25, 50].map((n) => button(`Vendre ${n} %`, "btn ghost small", (e) => act("position", { do: "sell", id: p.id, share: n }, e.currentTarget))),
    sure("Tout vendre", "btn danger small", "Confirmer la vente", (b) => act("position", { do: "sell", id: p.id, share: 100 }, b)));
  root.append(save, sell, note(p));
  if (p.leaving) root.append(el("p", "ac-wait", "Vente demandée : elle se fera à l'ouverture."), button("Renoncer à cette vente", "btn ghost small", (e) => act("position", { do: "stay", id: p.id }, e.currentTarget)));
  return root;
}
export function note(p) {                                // étiquette et note, relues dans le bilan
  const line = el("div", "toolbar"), tag = entry("ex. cassure", "text"), text = entry("Votre note", "text");
  tag.maxLength = 24;
  text.maxLength = 500;
  text.classList.add("tr-wide-input");
  tag.value = p.tag || "";
  text.value = p.note || "";
  line.append(field("Étiquette", tag), field("Note", text), button("Garder", "btn ghost small", (e) => act("note", { id: p.id, tag: tag.value, note: text.value }, e.currentTarget)));
  return line;
}
function positions(v) {
  const sold = (p) => (p.stop ? `${fpx(p.stop)}${p.stop_kind === "suiveur" ? " ↗" : ""} (${fpct((p.stop / p.price - 1) * 100, 1)})` : "aucun");
  return grid(["Valeur", "Cours", "Achat", "Vaut", "Résultat", "En R", "Stop", "Objectif", "Depuis", ""], v.positions.map((p) => row([
    [named(p)], [p.leaving ? "vente à l'ouverture" : fpx(p.price)], [fpx(p.entry)], [fusd(p.value)], [`${gain(p.gain)} (${fpct(p.gain_pct, 1)})`, tone(p.gain)],
    [fR(p.r), tone(p.r)], [sold(p), p.stop ? "" : "down"], [p.target ? `${fpx(p.target)} (${fpct((p.target / p.price - 1) * 100, 1)})` : "–"],
    [lasting(v.now - p.at)], [toggle("p" + p.id)]], () => manage(p), "p" + p.id)), "Aucune position. Choisissez une valeur, une somme et un stop, puis « Acheter ».");
}

// ---------- Ordres ----------
function rework(o) {
  const line = el("div", "toolbar"), inputs = [["trigger", "Seuil d'achat"], ["limit", "Limite d'achat"], ["stop", "Stop"], ["target", "Objectif"]]
    .filter(([k]) => ["stop", "target"].includes(k) || o[k]).map(([k, name]) => { const x = entry("Cours"); x.value = writePx(o[k]); line.append(field(name, x)); return [k, x]; });
  line.append(button("Enregistrer", "btn small", async (e) => {
    if (await act("order", { do: "move", key: o.key, id: o.id, ...Object.fromEntries(inputs.map(([k, x]) => [k, typed(x.value) ?? ""])) }, e.currentTarget)) { opened = null; draw(true); }
  }));
  const root = el("div", "tr-manage");
  root.append(line, note(o));
  return root;
}
function orders(v) {
  return grid(["Valeur", "Ordre", "Somme", "Distance", "Stop", "Objectif", "Validité", "Séance", ""], v.orders.map((o) => {
    const both = el("div", "toolbar tr-tight");
    both.append(toggle("o" + o.id), button("Annuler", "btn ghost small", (e) => act("order", { do: "cancel", id: o.id }, e.currentTarget)));
    return row([[named(o)], [waiting(o) + (o.group ? " · lié" : "")], [sum(o.amount)], [fpct(o.gap_pct, 1)], [o.stop ? fpx(o.stop) : "aucun", o.stop ? "" : "down"],
      [o.target ? fpx(o.target) : "–"], [o.until ? ftime(o.until) : "jusqu'à annulation"], [session(o)[1]], [both]], () => rework(o), "o" + o.id);
  }), "Aucun ordre en attente. Une limite, un stop d'achat ou un stop-limite attendent ici leur cours.");
}

// ---------- Journal ----------
function log(v) {
  const lines = [...v.log].reverse().map((e) => {
    const [cls, text] = ACTED[e.what] || ["muted", e.what];
    return row([[ftime(e.at)], [named(e)], [el("span", "tag " + cls, text)], [e.price ? fpx(e.price) : "–"], [e.pnl == null ? "–" : gain(e.pnl), tone(e.pnl)], [detail(e) || "–"]]);
  });
  return grid(["Quand", "Valeur", "Quoi", "Cours", "Résultat", "Pourquoi"], lines, "Rien encore : vos ordres et vos ventes s'écriront ici.");
}

// ---------- Assemblage ----------
const PARTS = { positions, orders, log };
export function draw(force = false) {
  const v = B.view;
  if (!v || !box) return;
  const now = JSON.stringify([tab, opened, v.positions, v.orders, v.log.length]);
  if (!force && (now === drawn || editing())) return;    // jamais sous vos doigts
  drawn = now;
  tabs.querySelector('[data-pick="positions"]').textContent = `Positions (${v.positions.length})`;
  tabs.querySelector('[data-pick="orders"]').textContent = `Ordres en attente (${v.orders.length})`;
  box.replaceChildren(PARTS[tab](v));
}
export function start(host) {
  const c = el("div", "card tr-lines");
  tabs = choice("Vos lignes", [["positions", "Positions"], ["orders", "Ordres en attente"], ["log", "Journal"]], tab, (k) => { tab = k; opened = null; draw(true); });
  box = el("div", "tr-lines-box");
  c.append(tabs, box);
  host.append(c);
}
follow("bourse", () => draw());
