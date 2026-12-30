// Panneau TrendGuard, « Trading manuel » : la grille de graphiques (un, deux ou
// quatre) et ses outils. La barre du haut règle le graphique actif, celui que l'on
// a touché en dernier ; la colonne de gauche tient les dessins. Sur chaque
// graphique : vos positions, vos ordres, vos alertes et l'ordre en préparation,
// que l'on déplace à la souris ou au doigt.

import { $, button, el, fpct, fpx, icon, prefs, t, toast } from "../core.js";
import { MAX_COLORS, MAX_PANES, PRESETS, renderIndicatorMenu } from "../analyse.js";
import { finder } from "../recherche.js";
import { readValues, short } from "../valeurs.js";
import { IV_NAME } from "../zoom.js";
import { act, B, choose, follow, tell } from "./bureau.js";
import { Frame } from "./cadre.js";
import { magnet } from "./gestes.js";
import { condition, gain, sum } from "./mots.js";
import { check, choice, drop, iconButton, pick } from "./pieces.js";
import { INKS, ink, TOOLS } from "./traits.js";

const FIRST = [{ key: "btc/usdt", iv: "1d", ids: ["volume", "sma50", "sma200", "botBreakout"] }, { key: "or", iv: "1d", ids: ["sma50", "sma200"] },
  { key: "sp500", iv: "1d", ids: ["sma50", "sma200"] }, { key: "eurusd", iv: "4h", ids: ["sma50", "sma200"] }];
const TYPES = [["candles", "Bougies"], ["heikin", "Heikin Ashi"], ["bars", "Barres"], ["line", "Ligne"], ["area", "Aire"]];
const SCALES = [["normal", "Prix"], ["log", "Log"], ["pct", "%"]];

let slots = [];                                          // les quatre réglages, montrés ou non
let frames = [], active = null, grid = null, ui = {}, rows = new Map();
let together = prefs.get("trade:together", "0") === "1";       // la même valeur partout

function recall() {
  try { slots = JSON.parse(prefs.get("trade:frames", "[]")); } catch { slots = []; }
  slots = FIRST.map((f, k) => ({ ...f, ...(Array.isArray(slots) && slots[k] && slots[k].key ? slots[k] : {}) }));
}
function keep() {
  frames.forEach((f, k) => { slots[k] = f.saved(); });
  prefs.set("trade:frames", JSON.stringify(slots));
}

// ---------- Niveaux ----------
const away = (price, from) => fpct((price / from - 1) * 100, 1);
function levelsOf(f) {
  const v = B.view, out = [], d = B.draft;
  if (!v) return out;
  v.positions.filter((p) => p.key === f.key).forEach((p) => {
    out.push({ id: `p:${p.id}:entry`, price: p.entry, ink: "accent", dashed: true, brief: t("Achat"), text: `${t("Achat")} · ${gain(p.gain)}` });
    if (p.own_stop) out.push({ id: `p:${p.id}:stop`, price: p.own_stop, ink: "down", drag: true, brief: "Stop", say: (x) => `Stop ${away(x, p.entry)}` });
    if (p.stop_kind === "suiveur") out.push({ id: `p:${p.id}:trail`, price: p.stop, ink: "down", dashed: true, brief: "Stop", text: `${t("Stop suiveur")} ${away(p.stop, p.entry)}` });
    if (p.target) out.push({ id: `p:${p.id}:target`, price: p.target, ink: "up", drag: true, drop: true, brief: t("Objectif"), say: (x) => `${t("Objectif")} ${away(x, p.entry)}` });
  });
  v.orders.filter((o) => o.key === f.key).forEach((o) => {
    const main = o.limit || o.trigger;
    if (o.trigger) out.push({ id: `o:${o.id}:trigger`, price: o.trigger, ink: "violet", dashed: true, drag: true, drop: main === o.trigger, brief: t("Seuil"), say: () => `${t("Seuil d'achat")} · ${sum(o.amount)}` });
    if (o.limit) out.push({ id: `o:${o.id}:limit`, price: o.limit, ink: "violet", drag: true, drop: true, brief: t("Achat"), say: () => `${t("Achat")} · ${sum(o.amount)}` });
    if (main && o.stop) out.push({ id: `o:${o.id}:stop`, price: o.stop, ink: "down", dashed: true, drag: true, brief: "Stop", say: (x) => `Stop ${away(x, main)}` });
    if (main && o.target) out.push({ id: `o:${o.id}:target`, price: o.target, ink: "up", dashed: true, drag: true, brief: t("Objectif"), say: (x) => `${t("Objectif")} ${away(x, main)}` });
  });
  v.marks.alerts.filter((a) => a.key === f.key && ["au_dessus", "en_dessous"].includes(a.kind)).forEach((a) => {
    out.push({ id: `a:${a.id}`, price: a.level, ink: "gold", dashed: true, drop: true, brief: "♪", text: `♪ ${a.text || t(condition(a))}` });
  });
  if (d && d.key === f.key) {
    const line = (name, price, color, text, base) => price && out.push({ id: `d:${name}`, price, ink: color, dashed: true, drag: name !== "entry", brief: text,
      say: (x) => (base ? `${text} ${away(x, base)}` : text) });
    line("trigger", d.trigger, "violet", t("Seuil d'achat"));
    line("limit", d.limit, "violet", t("Limite d'achat"));
    if (!d.limit && !d.trigger) line("entry", d.entry, "accent", t("Achat prévu"));
    line("stop", d.stop, "down", "Stop", d.entry);
    line("target", d.target, "up", t("Objectif"), d.entry);
  }
  return out;
}
const relevel = () => frames.forEach((f) => f.levels && f.levels.set(levelsOf(f)));
// Un niveau lâché : l'ordre en préparation se corrige, un ordre ou une position se
// modifie chez le serveur, qui peut refuser (stop au-dessus du cours…).
async function moved(row, price) {
  const [what, id, name] = row.id.split(":");
  if (what === "d") { tell("niveau", { name: id, price }); return; }
  await act(what === "p" ? "position" : "order", { do: what === "p" ? "change" : "move", key: active.key, id, [name]: price });
  relevel();
}
async function crossed(row) {
  const [what, id, name] = row.id.split(":");
  if (what === "o") await act("order", { do: "cancel", id });
  else if (what === "a") await act("mark", { do: "unalert", id });
  else if (what === "p") await act("position", { do: "change", id, [name]: "" });
}

// ---------- Un graphique ----------
async function save(f) {                                 // vos dessins, gardés par le serveur
  const r = await act("mark", { do: "draw", key: f.key, drawn: f.drawings.rows.map(({ tool, points, color, text }) => ({ tool, points, color, text })) });
  if (r) frames.filter((x) => x !== f && x.key === f.key).forEach((x) => x.drawings.set(r.drawn.map((d) => ({ ...d }))));
}
function touched(f) {
  if (f === active) return;
  active = f;
  frames.forEach((x) => x.root.classList.toggle("active", x === f && frames.length > 1));
  accord();
  if (f.key !== B.key) choose(f.key);
}
// Un clic droit (ou un appui long) sur un cours : ce que l'on peut y poser.
function menuAt(f, price, x, y) {
  const now = B.sheet && B.sheet.key === f.key ? B.sheet.price : null, box = ui.menu, at = fpx(price), said = (text, run) => button(text, "tr-menu-row", () => { box.hidden = true; run(); });
  const under = now == null || price < now;
  box.replaceChildren(
    said(under ? `Acheter à ${at} ou moins` : `Acheter si le cours atteint ${at}`, () => tell("niveau", { name: under ? "limit" : "trigger", price, kind: under ? "limite" : "stop" })),
    ...(under ? [said(`Stop à ${at}`, () => tell("niveau", { name: "stop", price }))] : [said(`Objectif à ${at}`, () => tell("niveau", { name: "target", price }))]),
    said(`Alerte à ${at}`, async () => { if (await act("mark", { do: "alert", key: f.key, kind: under ? "en_dessous" : "au_dessus", level: price })) toast("Alerte posée.", "ok"); }));
  box.hidden = false;
  const r = grid.getBoundingClientRect();
  box.style.left = Math.max(4, Math.min(x - r.left, r.width - box.offsetWidth - 4)) + "px";
  box.style.top = Math.max(4, Math.min(y - r.top, r.height - box.offsetHeight - 4)) + "px";
  box.querySelector("button").focus({ preventScroll: true });
}
const hooks = { touched, drew: save, moved, crossed, menu: menuAt, name: () => { ui.find.focus(); ui.find.scrollIntoView({ block: "center" }); },
  tool: (tool) => ui.tools.forEach((b, id) => b.setAttribute("aria-pressed", String(id === tool))), chosen: (f, k) => drawInk(f, k) };

function dress(f) {                                      // son nom, et vos dessins
  const r = rows.get(f.key), vs = f.vs && rows.get(f.vs);
  if (r) f.named(r);
  if (vs) f.vsName = short(vs);
}
async function drawn(f) {
  if (!B.sheet || B.sheet.key !== f.key || !f.drawings) return;
  if (JSON.stringify(f.drawings.rows.map((d) => d.points)) !== JSON.stringify(B.sheet.drawn.map((d) => d.points))) f.drawings.set(B.sheet.drawn.map((d) => ({ ...d })));
}
function setGrid(n) {
  if (frames.length) keep();
  frames.forEach((f) => f.destroy());
  prefs.set("trade:grid", String(n));
  grid.dataset.n = n;
  frames = slots.slice(0, n).map((s) => new Frame(together ? { ...s, key: B.key } : s, hooks));
  grid.prepend(...frames.map((f) => f.root));
  const wanted = frames.find((f) => f.key === B.key) || frames[0];
  active = null;
  if (wanted.key !== B.key) wanted.key = B.key;
  touched(wanted);
  accord();
  frames.forEach((f) => { dress(f); drawn(f); f.load(); });
  relevel();
}

// ---------- Barre du haut ----------
function indicators(box) {                               // les mêmes que dans la fenêtre d'analyse
  const v = active.view, limits = el("p", "ind-note"), list = el("div", "ind-families"), presets = el("div", "ind-presets");
  const draw = () => {
    const ids = v.ids();
    renderIndicatorMenu(list, v);
    limits.textContent = `${v.paneCount()} / ${MAX_PANES} panneaux · ${v.colorCount()} / ${MAX_COLORS} couleurs sur le prix`;
    active.ids = ids;
    ui.count.textContent = String(ids.length);
    keep();
  };
  presets.append(...PRESETS.map(([, label, ids]) => button(label, "chip", () => { v.setIds(ids); draw(); })));
  list.addEventListener("change", (e) => {
    const cb = e.target.closest("input[data-ind]");
    if (!cb) return;
    const refused = v.toggle(cb.dataset.ind, cb.checked);
    if (refused) toast(refused, "err");
    draw();
  });
  box.replaceChildren(presets, limits, list);
  draw();
}
function versus(box, d) {
  const input = el("input", "find-value"), found = el("ul", "found");
  input.type = "search";
  input.placeholder = "Comparer avec… or, dollar, S&P 500";
  input.setAttribute("aria-label", "Valeur à comparer");
  found.hidden = true;
  finder(input, found, (r) => { d.close(); active.versus(r).catch((e) => toast(e.message, "err")); keep(); accord(); });
  box.replaceChildren(input, found, ...(active.vs ? [button("Retirer la comparaison", "btn ghost small", () => { d.close(); active.versus(null); keep(); accord(); })] : []));
}
function photo() {
  const a = document.createElement("a");
  a.download = `graphique-${active.key.replace(/\W+/g, "-")}-${active.iv}.png`;
  a.href = active.picture().toDataURL("image/png");
  a.click();
}
function drawInk(f, k) {                                 // le dessin choisi : sa couleur, son texte
  const row = f.drawings.rows[k];
  ui.ink.hidden = !row;
  if (!row) return;
  ui.ink.replaceChildren(...INKS.map(([id, name]) => {
    const b = button("", "tr-ink", () => { f.hands.paint(id); drawInk(f, k); });
    b.title = name;
    b.setAttribute("aria-label", name);
    b.setAttribute("aria-pressed", String(row.color === id));
    b.style.background = ink(id);
    return b;
  }), button("Texte", "btn ghost small", () => f.hands.rewrite()), iconButton("i-trash", "Supprimer ce dessin", () => f.hands.remove()));
}
function wipe() {
  if (!active.drawings.rows.length) { toast("Aucun dessin sur ce graphique.", ""); return; }
  active.hands.choose(-1);
  active.drawings.set([]);
  save(active);
}
function accord() {                                      // la barre dit les réglages du graphique actif
  if (!active || !ui.iv) return;
  ui.iv.choose(active.iv);
  ui.type.value = active.type;
  ui.scale.choose(active.scale);
  ui.count.textContent = String(active.ids.length);
  ui.versus.setAttribute("aria-pressed", String(!!active.vs));
  ui.ink.hidden = true;
}
function build(host) {
  const bar = el("div", "tr-bar"), tools = el("div", "tr-tools"), stage = el("div", "tr-stage"), found = el("ul", "found tr-found");
  const input = el("input", "find-value");
  input.type = "search";
  input.placeholder = "Chercher : bitcoin, or, Nvidia, USD/JPY…";
  input.setAttribute("aria-label", "Chercher une valeur à trader");
  found.hidden = true;
  const clear = finder(input, found, (r) => { clear(); choose(r.key); });
  const search = el("div", "tr-search");
  search.append(input, found);
  ui = { find: input, tools: new Map() };
  ui.iv = choice("Unité de temps", Object.entries(IV_NAME).map(([k, n]) => [k, n]), "1d", (iv) => { active.setInterval(iv); keep(); }, "tr-iv");
  ui.type = pick(TYPES, "candles", (type) => { active.setType(type); keep(); });
  ui.type.setAttribute("aria-label", "Type de tracé");
  ui.scale = choice("Échelle des prix", SCALES, "normal", (s) => { active.setScale(s); keep(); });
  const ind = button("", "btn ghost small", () => { /* le volet s'en charge */ });
  ui.count = el("span", "count", "0");
  ind.append(icon("i-ind"), el("span", "", "Indicateurs"), ui.count);
  ui.versus = button("Comparer", "btn ghost small", () => { /* le volet s'en charge */ });
  const shapes = choice("Nombre de graphiques", [["1", "1"], ["2", "2"], ["4", "4"]], prefs.get("trade:grid", "1"), (n) => setGrid(Number(n)));
  const same = check("Même valeur partout", together, (on) => {
    together = on;
    prefs.set("trade:together", on ? "1" : "0");
    if (on) frames.forEach((f) => { f.show(B.key); dress(f); });
  });
  bar.append(search, ui.iv, ui.type, ui.scale, drop(ind, indicators, "tr-wide").root, drop(ui.versus, versus).root, shapes, same,
    iconButton("i-camera", "Enregistrer ce graphique en image", photo));
  TOOLS.forEach((x) => { const b = iconButton(x.icon, x.name, () => active.hands.take(active.hands.tool === x.id ? "" : x.id)); ui.tools.set(x.id, b); });
  const rule = iconButton("i-ruler", "Règle : mesurer un mouvement", () => active.hands.take(active.hands.tool === "regle" ? "" : "regle"));
  ui.tools.set("regle", rule);
  const pull = iconButton("i-magnet", "Aimant : s'accrocher aux cours de la bougie", () => { prefs.set("trade:magnet", magnet() ? "0" : "1"); pull.setAttribute("aria-pressed", String(magnet())); });
  pull.setAttribute("aria-pressed", String(magnet()));
  const hide = iconButton("i-eye", "Montrer ou cacher les dessins", () => { frames.forEach((f) => { f.drawings.shown = !f.drawings.shown; f.drawings.redraw(); }); hide.setAttribute("aria-pressed", String(active.drawings.shown)); });
  hide.setAttribute("aria-pressed", "true");
  tools.setAttribute("role", "toolbar");
  tools.setAttribute("aria-label", "Dessins");
  tools.append(...ui.tools.values(), pull, hide, iconButton("i-trash", "Effacer tous les dessins de ce graphique", wipe));
  grid = el("div", "tr-grid");
  ui.menu = el("div", "tr-menu");
  ui.menu.hidden = true;
  ui.ink = el("div", "tr-inks");
  ui.ink.hidden = true;
  grid.append(ui.menu, ui.ink);
  document.addEventListener("pointerdown", (e) => { if (!ui.menu.contains(e.target)) ui.menu.hidden = true; });
  stage.append(tools, grid);
  host.append(bar, stage);
}

// ---------- Pour la page ----------
export async function start(host) {
  recall();
  build(host);
  const d = await readValues().catch(() => ({ rows: [] }));     // sans le catalogue : les graphiques, sans leurs noms
  rows = new Map(d.rows.map((r) => [r.key, r]));
  setGrid(Number(prefs.get("trade:grid", "1")) || 1);
}
export async function beat() {                           // à chaque battement de la page : relire ce qui a vieilli
  const now = Date.now();
  await Promise.all(frames.filter((f) => f.due(now)).map((f) => f.load(true)));
}
export async function rename() {                         // le catalogue relu : cours et variations
  const d = await readValues();
  rows = new Map(d.rows.map((r) => [r.key, r]));
  frames.forEach(dress);
}
export function restyle() { if (frames.length) setGrid(frames.length); }        // autre thème : les couleurs changent
export const aim = (fn) => active.hands.pick(fn);        // le prochain clic sur le graphique donne un cours
export const key = (name) => (ui.menu && !ui.menu.hidden && name === "Escape" ? ((ui.menu.hidden = true), true) : !!active && active.hands.key(name));
export const interval = (iv) => { active.setInterval(iv); keep(); accord(); };
export const search = () => { ui.find.focus(); $("#page-trading .tr-bar").scrollIntoView({ block: "nearest" }); };

follow("valeur", (value) => {
  if (!active) return;
  (together ? frames : [active]).forEach((f) => { f.show(value); dress(f); });
  keep();
  relevel();
});
follow("fiche", () => frames.forEach(drawn));
follow("bourse", relevel);
follow("ordre", relevel);
