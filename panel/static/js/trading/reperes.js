// Panneau TrendGuard, « Trading manuel » : vos listes de valeurs et vos alertes de
// cours. Une alerte prévient, elle n'achète rien. Elle veille sur le serveur, page
// fermée comprise (trendguard/reperes.py).

import { button, card, el, fpct, fpx, ftime, prefs, toast, tone, typed, verbatim, writePx } from "../core.js";
import { sure } from "../formes.js";
import { readValues, search, short } from "../valeurs.js";
import { act, B, choose, follow } from "./bureau.js";
import { ALERTS, condition } from "./mots.js";
import { check, entry, field, iconButton, pick } from "./pieces.js";

// ---------- Listes ----------
// Celles que le panneau tient seul, puis les vôtres.
const OWN = {
  "": ["Vos positions et vos ordres", () => [...new Set([...(B.view ? [...B.view.positions, ...B.view.orders] : []).map((x) => x.key)])]],
  "=near": ["Proches d'un achat du bot", (rows) => rows.filter((r) => ["signal", "proche"].includes(r.buying)).sort((a, b) => (a.buying === b.buying ? b.high - a.high : a.buying === "signal" ? -1 : 1)).slice(0, 40).map((r) => r.key)],
  "=up": ["Plus fortes hausses du jour", (rows) => rows.filter((r) => r.d1 != null).sort((a, b) => b.d1 - a.d1).slice(0, 30).map((r) => r.key)],
  "=down": ["Plus fortes baisses du jour", (rows) => rows.filter((r) => r.d1 != null).sort((a, b) => a.d1 - b.d1).slice(0, 30).map((r) => r.key)],
};
const ui = {};
let chosen = prefs.get("trade:list", "=near"), rows = [], by = new Map(), shown = "";

const mine = () => (B.view ? B.view.marks.lists : []);
const keysOf = (id) => (OWN[id] ? OWN[id][1](rows) : (mine().find((l) => l.name === id) || { keys: [] }).keys);
function line(key) {
  const r = by.get(key), li = el("li", key === B.key ? "on" : ""), b = button("", "tr-pick", () => choose(key));
  if (!r) return li;
  b.append(verbatim("strong", "", short(r)), el("span", "num", fpx(r.close)), el("span", "num " + tone(r.d1), fpct(r.d1)));
  li.append(b);
  if (!OWN[chosen]) li.append(iconButton("i-close", "Retirer de cette liste", () => put(chosen, keysOf(chosen).filter((k) => k !== key))));
  return li;
}
function drawList() {
  if (!ui.list) return;
  const ids = [...Object.keys(OWN), ...mine().map((l) => l.name)], now = JSON.stringify([chosen, B.key, keysOf(chosen), ids, rows.length && rows[0].day]);
  if (now === shown) return;
  shown = now;
  if (!ids.includes(chosen)) chosen = "";
  ui.lists.replaceChildren(...ids.map((id) => { const o = el("option", "", OWN[id] ? OWN[id][0] : id); o.value = id; if (!OWN[id]) o.setAttribute("translate", "no"); return o; }));
  ui.lists.value = chosen;
  const lines = keysOf(chosen).map(line).filter((li) => li.childNodes.length);
  ui.list.replaceChildren(...(lines.length ? lines : [el("li", "empty", chosen ? "Aucune valeur pour l'instant." : "Aucune position ni ordre : choisissez une autre liste.")]));
  ui.own.hidden = !!OWN[chosen];
}
async function put(name, keys, was) {
  const r = await act("mark", { do: "list", name, keys, was: was || "" });
  if (r) { chosen = name; prefs.set("trade:list", chosen); drawList(); }
  return !!r;
}
// « or, bitcoin, AAPL » : la meilleure valeur pour chaque mot.
function several(text) {
  const asked = text.split(/[,;\n]+/).map((s) => s.trim()).filter(Boolean), found = asked.map((q) => search(rows, q)[0]);
  const lost = asked.filter((_, k) => !found[k]);
  if (lost.length) toast(`Introuvable : ${lost.join(", ")}`, "err");
  return found.filter(Boolean).map((r) => r.key);
}
function lists(host) {
  ui.lists = pick([], chosen, (id) => { chosen = id; prefs.set("trade:list", id); drawList(); });
  ui.lists.setAttribute("aria-label", "Liste de valeurs");
  ui.list = el("ul", "tr-list");
  ui.own = el("div", "toolbar tr-tight");
  const more = entry("or, bitcoin, AAPL…", "text"), name = entry("Nom de la liste", "text"), made = el("div", "toolbar tr-tight");
  more.classList.add("tr-wide-input");
  name.maxLength = 40;
  const add = () => { const keys = several(more.value); if (keys.length) { more.value = ""; put(chosen, [...keysOf(chosen), ...keys]); } };
  more.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
  ui.own.append(more, button("Ajouter", "btn ghost small", add), button("Ajouter la valeur affichée", "btn ghost small", () => put(chosen, [...keysOf(chosen), B.key])),
    sure("Supprimer la liste", "btn ghost small", "Confirmer", async () => { const gone = chosen; chosen = ""; if (await act("mark", { do: "unlist", name: gone })) drawList(); else chosen = gone; }));
  const create = () => { if (name.value.trim()) put(name.value.trim(), [B.key]).then((ok) => { if (ok) name.value = ""; }); };
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") create(); });
  made.append(name, button("Créer une liste", "btn ghost small", create));
  const c = card("Listes", ui.lists, ui.list, el("p", "sub", "Cours et variation de la dernière clôture ; cryptos : du moment, sur 24 heures."), ui.own, made);
  c.classList.add("tr-lists");
  host.append(c);
}

// ---------- Alertes ----------
let kind = "au_dessus", drawnAlerts = "", proposed = "";
function propose() {                                     // un niveau de départ, une fois par valeur et par condition
  const a = ALERTS.find((x) => x.id === kind), price = B.sheet && B.sheet.price, now = `${B.key}|${kind}`;
  if (now === proposed || !B.sheet) return;
  proposed = now;
  ui.unit.textContent = a.unit;
  if (price || a.unit || kind.startsWith("rsi")) ui.level.value = writePx(a.start(price || 1));
}
function drawAlerts() {
  if (!ui.alerts || !B.view) return;
  const m = B.view.marks, now = JSON.stringify([m, B.view.channels]);
  if (now === drawnAlerts) return;
  drawnAlerts = now;
  ui.alerts.replaceChildren(...m.alerts.map((a) => {
    const li = el("li"), what = el("div"), b = button("", "tr-link", () => choose(a.key)), far = ["au_dessus", "en_dessous"].includes(a.kind) && a.price ? ` (${fpct((a.level / a.price - 1) * 100, 1)})` : "";
    b.append(verbatim("strong", "", short(a)));
    what.append(b, " ", el("span", "", condition(a) + far), ...(a.text ? [" ", verbatim("span", "sub", a.text)] : []), ...(a.again ? [" ", el("span", "tag muted", "se réarme")] : []));
    li.append(what, iconButton("i-close", "Retirer cette alerte", () => act("mark", { do: "unalert", id: a.id })));
    return li;
  }), ...(m.alerts.length ? [] : [el("li", "empty", "Aucune alerte en veille.")]));
  ui.rung.replaceChildren(...m.fired.slice(0, 12).map((f) => {
    const li = el("li");
    li.append(el("span", "sub", ftime(f.at)), verbatim("strong", "", short(f)), el("span", "", condition(f)), el("span", "num", fpx(f.price)));
    return li;
  }));
  ui.rungBox.hidden = !m.fired.length;
  ui.fills.box.checked = m.fills;
  ui.noChannel.hidden = B.view.channels;
}
function alerts(host) {
  ui.level = entry("Niveau");
  ui.unit = el("span", "sub");
  const what = pick(ALERTS.map((a) => [a.id, a.name]), kind, (k) => { kind = k; propose(); }), text = entry("Votre note (facultatif)", "text");
  text.maxLength = 160;
  text.classList.add("tr-wide-input");
  const again = check("Se réarme après avoir sonné", false, () => { /* lu à l'envoi */ }), send = check("Envoyer aussi un message sur mes canaux d'alerte", false, () => { /* lu à l'envoi */ });
  const go = button("Poser l'alerte", "btn small", async () => {
    if (await act("mark", { do: "alert", key: B.key, kind, level: typed(ui.level.value) ?? "", again: again.box.checked, send: send.box.checked, text: text.value }, go)) { text.value = ""; toast("Alerte posée.", "ok"); }
  });
  ui.alerts = el("ul", "tr-alerts");
  ui.rung = el("ul", "tr-alerts");
  ui.rungBox = el("div", "tr-rung");
  ui.rungBox.append(el("h3", "", "Ont sonné"), ui.rung, button("Effacer", "btn ghost small", () => act("mark", { do: "unalert", id: "sonnees" })));
  ui.fills = check("Un message aussi quand un ordre s'exécute", false, (on) => act("mark", { do: "fills", on }));
  ui.noChannel = el("p", "sub", "Aucun canal d'alerte n'est réglé : les alertes s'affichent ici seulement. La page Réglages dit comment régler Telegram, WhatsApp ou l'e-mail.");
  const form = el("div", "tr-alert-form"), level = el("div", "tr-level");
  level.append(ui.level, ui.unit);
  form.append(field("Prévenez-moi quand", what), level, text, again, send, go);
  const c = card("Alertes", form, ui.alerts, ui.rungBox, ui.fills, ui.noChannel);
  c.classList.add("tr-alarm");
  host.append(c);
}

export async function start(host) {
  lists(host);
  alerts(host);
  await reread();
}
export async function reread() {                         // le catalogue, relu chaque minute
  const d = await readValues();
  rows = d.rows;
  by = new Map(rows.map((r) => [r.key, r]));
  shown = "";
  drawList();
}
follow("bourse", () => { drawList(); drawAlerts(); });
follow("valeur", drawList);
follow("fiche", () => { if (ui.level) propose(); });
