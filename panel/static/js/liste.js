// Panneau TrendGuard : les cartes et la liste des valeurs, les mêmes pour les
// six sections et pour « Toutes les valeurs » : filtres, tri, recherche, durée
// des courbes. Les courbes (/api/sparks) arrivent par paquets, quand leurs
// cartes apparaissent.

import { $$, api, el, fdate, flashValue, fpct, fpx, icon, locale, prefs, segGroup, verbatim, withLoader } from "./core.js";
import { fillSpark } from "./charts.js";
import { openValue } from "./detail.js";
import { money } from "./somme.js";
import { matches, named, precise, ruleTag, SECTIONS, sectionOf, short, tone, why } from "./valeurs.js";

const FILTERS = [
  ["all", "Toutes", () => true],
  ["signal", "Achat possible", (r) => r.buying === "signal"],
  ["near", "Proches", (r) => r.buying === "proche"],
  ["up", "En hausse", (r) => r.trend && !r.pegged],
  ["buyable", "Achetables", (r) => r.need != null],
  ["mine", "Votre choix", (r) => r.mine && r.need != null],
  ["held", "Détenues", (r) => r.held],
];
const WINDOWS = [["1m", "1 mois"], ["3m", "3 mois"], ["1y", "1 an"], ["5y", "5 ans"]];
// Tri : [clé, libellé, du plus petit au plus grand d'abord ?].
const SORTS = [["first", "L'essentiel d'abord", true], ["name", "Nom", true], ["d1", "Variation d'une séance", false], ["d7", "Variation sur 7 jours", false],
  ["d30", "Variation sur 30 jours", false], ["d365", "Variation sur un an", false], ["high", "Plus proche d'un achat", false],
  ["gap", "Écart à la moyenne", false], ["need", "Somme minimale", true]];
// Colonnes de la liste : [clé, titre, seulement sur grand écran ?].
const COLUMNS = [["name", "Valeur"], ["close", "Cours"], ["d1", "1 séance"], ["d7", "7 jours", true], ["d30", "30 jours", true], ["d365", "1 an", true],
  ["gap", "Écart à la moyenne", true], ["first", "Règle du bot", true], ["need", "Somme minimale", true]];
const STEP = { cards: 48, list: 100 };     // valeurs affichées d'un coup
const PER_CALL = 60, CURVE_AGE = 600000;   // courbes demandées ensemble ; gardées dix minutes

// ---------- Courbes ----------
let win = WINDOWS.some(([k]) => k === prefs.get("window:market", "1y")) ? prefs.get("window:market", "1y") : "1y";
const curves = new Map(), queue = new Set();   // « durée|valeur » → { t, v } ; cartes à tracer
let timer = 0;
const fresh = (key) => { const hit = curves.get(key); return hit && Date.now() - hit.t < CURVE_AGE; };
function trace(card) {
  const svg = card.querySelector(".spark"), got = curves.get(`${win}|${card.dataset.key}`);
  if (!got) return;
  if (svg.dataset.win !== win) {
    delete svg.dataset.drawn;                    // nouvelle durée : la courbe se retrace
    svg.classList.remove("reveal");
    svg.replaceChildren();
    void svg.getBoundingClientRect();
    svg.dataset.win = win;
  }
  fillSpark(svg, got.v);
}
async function flush() {
  const cards = [...queue], asked = win;
  queue.clear();
  const wanted = [...new Set(cards.map((c) => c.dataset.key))].filter((k) => !fresh(`${asked}|${k}`));
  for (let i = 0; i < wanted.length; i += PER_CALL) {
    const keys = wanted.slice(i, i + PER_CALL), d = await api(`/api/sparks?window=${asked}&keys=${keys.map(encodeURIComponent).join(",")}`);
    keys.forEach((k) => curves.set(`${asked}|${k}`, { t: Date.now(), v: d.sparks[k] || [] }));
  }
  if (asked === win) cards.forEach(trace);
}
function draw(card) {
  if (fresh(`${win}|${card.dataset.key}`)) { trace(card); return; }
  queue.add(card);
  clearTimeout(timer);
  timer = setTimeout(() => flush().catch(() => { /* courbes absentes : redemandées à la prochaine lecture */ }), 30);
}
const seen = new IntersectionObserver((entries) => entries.forEach((e) => {
  if (e.isIntersecting) { seen.unobserve(e.target); draw(e.target); }
}), { rootMargin: "200px" });

// ---------- Une carte ----------
const clickable = (node, r, open) => {
  node.tabIndex = 0;
  node.addEventListener("click", open);
  node.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
  node.dataset.key = r.key;
  return node;
};
const change = (node, v) => {
  node.textContent = v == null ? "–" : `${v >= 0 ? "▲" : "▼"} ${fpct(v)}`;
  node.className = "chg " + (v == null ? "" : v >= 0 ? "up" : "down");
};
export const curve = () => {                 // une courbe de carte, encore vide
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  [["class", "spark"], ["viewBox", "0 0 200 42"], ["preserveAspectRatio", "none"], ["aria-hidden", "true"]].forEach(([k, v]) => svg.setAttribute(k, v));
  return svg;
};
function makeCard(r, k, mixed) {
  const card = clickable(el("article", "card asset value"), r, () => openValue(r));
  card.style.animationDelay = Math.min(k, 24) * 25 + "ms";
  card.setAttribute("role", "button");
  card.setAttribute("aria-label", `${short(r)} : ouvrir le détail`);
  const top = el("div", "row"), bottom = el("div", "row"), name = el("span", "tk");
  if (mixed) name.append(icon(sectionOf(r.section).icon));
  name.append(verbatim("span", "", short(r)));
  top.append(name, el("span", "chg"));
  bottom.append(el("span", "tags"), el("span", "sub vol"));
  const price = el("span", "px-line");
  price.append(el("span", "px"), el("span", "sub unit"));
  card.append(top, verbatim("span", "name", precise(r)), price, curve(), el("p", "why"), bottom);
  seen.observe(card);
  return card;
}
function fillCard(card, r) {
  const px = card.querySelector(".px");
  px.textContent = fpx(r.close);
  flashValue(px, Number(px.dataset.v), r.close);
  px.dataset.v = r.close;
  card.querySelector(".unit").textContent = r.unit;
  const chg = card.querySelector(".chg");
  change(chg, r.d1);
  chg.title = r.live ? "Variation sur 24 heures" : "Variation de la dernière séance";
  card.querySelector(".why").textContent = why(r);
  card.querySelector(".tags").replaceChildren(...[ruleTag(r), r.held && el("span", "tag held", "Détenue"),
    r.need == null && el("span", "tag muted", "Suivie seulement")].filter(Boolean));
  card.querySelector(".vol").textContent = r.live ? "en direct" : fdate(r.day);
}

// ---------- Une ligne ----------
function makeRow(r, _k, mixed) {
  const tr = clickable(el("tr", "click"), r, () => openValue(r));
  COLUMNS.forEach(([key, , wide]) => {
    const td = el("td", wide ? "wide-only" : "");
    td.dataset.col = key;
    tr.append(td);
  });
  const name = tr.firstChild, words = el("span", "v-name");
  if (mixed) name.append(icon(sectionOf(r.section).icon));
  words.append(named(r), verbatim("span", "sub", precise(r)), el("span", "tags phone-only"));   // au téléphone, l'avis de la règle sous le nom
  name.append(words);
  name.className = "v-first";
  return tr;
}
function fillRow(tr, r) {
  const cell = (key) => tr.querySelector(`[data-col="${key}"]`), price = cell("close"), rule = cell("first");
  price.replaceChildren(fpx(r.close) + " ", el("span", "sub unit", r.unit));
  ["d1", "d7", "d30", "d365", "gap"].forEach((key) => {
    const td = cell(key);
    td.textContent = r[key] == null ? "–" : fpct(r[key], 1);
    td.className = (td.className.includes("wide-only") ? "wide-only " : "") + tone(r[key]);
  });
  const said = () => [ruleTag(r), ...(r.held ? [el("span", "tag held", "Détenue")] : [])];
  rule.replaceChildren(...said());
  tr.querySelector(".phone-only").replaceChildren(...said());
  rule.title = why(r);
  cell("need").textContent = r.need == null ? "–" : money(r.need);
}

// ---------- Tri ----------
const URGENT = { signal: 0, proche: 1 };
// « L'essentiel d'abord » : les achats possibles, les valeurs proches d'un achat,
// puis les plus connues ; sections mêlées, la première de chacune, la deuxième…
function sorted(rows, sort, rising) {
  if (sort === "first") {
    const place = new Map(), count = {};
    rows.forEach((r) => { count[r.section] = (count[r.section] || 0) + 1; place.set(r, count[r.section]); });
    return rows.slice().sort((a, b) => (URGENT[a.buying] ?? 2) - (URGENT[b.buying] ?? 2) || place.get(a) - place.get(b));
  }
  const way = rising ? 1 : -1;
  if (sort === "name") return rows.slice().sort((a, b) => short(a).localeCompare(short(b), locale(), { numeric: true }) * way);
  return rows.slice().sort((a, b) => (a[sort] == null) - (b[sort] == null) || (a[sort] - b[sort]) * way);
}

// ---------- Le composant ----------
// `mixed` : plusieurs sections à la fois (« Toutes les valeurs ») ; `view` : la
// vue de départ, « cards » ou « list », gardée ensuite sous `name`.
export function browser({ name, label, placeholder, view, mixed = false }) {
  const state = { view: prefs.get("view:" + name, view), filter: "all", section: "", sort: "first", rising: true, query: "", limit: 0 };
  if (!STEP[state.view]) state.view = view;
  let rows = [], nodes = new Map(), empty = "";
  const root = el("div", "browser"), tools = el("div", "toolbar"), lines = el("div", "toolbar");
  const filters = segGroup("Afficher", FILTERS, "vfilter", "all"), counts = {};
  $$("button", filters).forEach((b) => { counts[b.dataset.vfilter] = b.appendChild(el("span", "n")); });
  const sections = mixed && segGroup("Section", [["", "Toutes"], ...SECTIONS.map((s) => [s.id, s.name])], "vsection", "");
  const views = segGroup("Vue", [["cards", "Cartes"], ["list", "Liste"]], "vview", state.view);
  const windows = segGroup("Courbes", WINDOWS, "mwin", win);
  const order = el("div", "tool-group"), orderLabel = el("label", "tool-label", "Trier par"), select = el("select", "value-sort");
  select.id = "sort-" + name;
  orderLabel.htmlFor = select.id;
  SORTS.forEach(([key, text]) => { const o = el("option", "", text); o.value = key; select.append(o); });
  order.append(orderLabel, select);
  const input = el("input", "value-search");
  input.type = "search";
  input.placeholder = placeholder;
  input.setAttribute("aria-label", label);
  tools.append(...[sections, filters].filter(Boolean));
  lines.append(views, windows, order, input);
  const told = el("p", "sub value-count"), grid = el("div", "asset-grid"), frame = el("div", "scroll-x card value-list"), sheet = el("table"), body = el("tbody");
  const more = el("button", "btn ghost value-more", "Afficher plus");
  told.setAttribute("aria-live", "polite");
  more.type = "button";
  frame.tabIndex = 0;
  const heads = el("tr");
  COLUMNS.forEach(([key, text, wide]) => {
    const th = el("th", wide ? "wide-only" : "");
    th.scope = "col";
    th.dataset.col = key;
    if (key === "close") th.textContent = text;
    else {
      const b = el("button", "th-sort", text);
      b.type = "button";
      b.addEventListener("click", () => sortBy(key, state.sort === key ? !state.rising : SORTS.find((s) => s[0] === key)[2]));
      th.append(b);
    }
    heads.append(th);
  });
  sheet.append(el("thead"), body);
  sheet.tHead.append(heads);
  frame.append(sheet);
  root.append(tools, lines, told, grid, frame, more);

  const press = (group, attr, value) => $$("button", group).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset[attr] === value)));
  const again = (text) => withLoader(text, async () => { state.limit = 0; show(); });
  function sortBy(key, rising) {
    Object.assign(state, { sort: key, rising });
    select.value = key;
    again(`Tri : ${select.selectedOptions[0].textContent}…`);
  }
  select.addEventListener("change", () => sortBy(select.value, SORTS.find((s) => s[0] === select.value)[2]));
  input.addEventListener("input", () => { Object.assign(state, { query: input.value, limit: 0 }); show(); });
  more.addEventListener("click", () => { state.limit += STEP[state.view]; show(); });
  [[filters, "vfilter", "filter"], [sections, "vsection", "section"]].forEach(([group, attr, key]) => group && $$("button", group).forEach((b) => b.addEventListener("click", () => {
    state[key] = b.dataset[attr];
    press(group, attr, state[key]);
    again(`Sélection : ${b.firstChild.textContent}…`);
  })));
  $$("button", views).forEach((b) => b.addEventListener("click", () => {
    state.view = b.dataset.vview;
    prefs.set("view:" + name, state.view);
    press(views, "vview", state.view);
    nodes = new Map();
    again(`Vue : ${b.textContent}…`);
  }));
  $$("button", windows).forEach((b) => b.addEventListener("click", () => {
    win = b.dataset.mwin;
    prefs.set("window:market", win);
    $$("[data-mwin]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mwin === win)));
    withLoader(`Courbes : ${b.textContent}…`, async () => $$(".asset", grid).filter((c) => c.querySelector(".spark[data-win]")).forEach(draw));
  }));

  function show() {
    const list = state.view === "list", inside = state.section ? rows.filter((r) => r.section === state.section) : rows;
    FILTERS.forEach(([key, , keep]) => { counts[key].textContent = String(inside.filter(keep).length); });
    const keep = FILTERS.find((f) => f[0] === state.filter)[2];
    const found = sorted(inside.filter((r) => keep(r) && (!state.query.trim() || matches(r, state.query))), state.sort, state.rising);
    state.limit = Math.max(state.limit, STEP[state.view]);
    const shown = found.slice(0, state.limit), before = nodes;
    nodes = new Map(shown.map((r, k) => {
      const node = before.get(r.key) || (list ? makeRow : makeCard)(r, k, mixed);
      (list ? fillRow : fillCard)(node, r);
      return [r.key, node];
    }));
    grid.hidden = list || !found.length;
    frame.hidden = !list || !found.length;
    windows.hidden = list;
    (list ? body : grid).replaceChildren(...nodes.values());
    if (!list) $$(".asset", grid).filter((c) => c.querySelector(".spark[data-win]")).forEach(draw);      // durée changée ou courbe à relire
    $$("th", heads).forEach((th) => th.setAttribute("aria-sort", th.dataset.col !== state.sort ? "none" : state.rising ? "ascending" : "descending"));
    told.textContent = !rows.length ? empty : !found.length ? "Aucune valeur ne correspond."
      : shown.length < found.length ? `${shown.length} valeurs affichées sur ${found.length}` : `${found.length} valeur${found.length > 1 ? "s" : ""}`;
    more.hidden = shown.length >= found.length;
  }
  return {
    root,
    // `none` : la phrase quand rien n'est encore lu.
    update(next, none) { rows = next; empty = none; show(); },
    filter(key) { filters.querySelector(`[data-vfilter="${key}"]`).click(); },
  };
}
