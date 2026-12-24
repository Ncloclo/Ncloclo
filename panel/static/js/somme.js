// Panneau TrendGuard, page « Vos sections » : la somme minimale pour trader, selon
// le nombre de cryptos, de devises, de matières premières, d'indices, d'actions
// et d'obligations. Le calcul est celui de trendguard/capital_minimum.py, refait
// ici sur les mêmes lignes pour répondre à chaque chiffre saisi ;
// tests/web/sections.spec.js compare les deux.

import { $, $$, button, card, el, icon, nf, prefs, segGroup, table } from "./core.js";
import { S } from "./etat.js";
import { sectionOf, short } from "./valeurs.js";

const PRESETS = [1, 2, 5, 10, 20];
const counts = {};                         // section → nombre de valeurs demandées
let D = null, days = "need", unit = prefs.get("sections:unit", "usdt");

// ---------- Calcul ----------
// Les valeurs qui comptent, de la moins à la plus exigeante ; `by` : « need » (stops
// du jour) ou « rough » (jours agités).
export const usable = (rows, by = "need") => rows.filter((r) => r[by] != null).sort((a, b) => a[by] - b[by]);
const inside = (rows, id, by) => usable(rows.filter((r) => r.section === id), by);

// Une poche égale par section demandée : la plus exigeante fixe leur taille.
export function estimate(rows, wanted, by = "need") {
  const parts = Object.entries(wanted).map(([id, n]) => {
    const list = inside(rows, id, by).slice(0, n), last = list[list.length - 1];
    return last && { id, need: last[by], limit: short(last), codes: list.map((r) => r.code) };
  }).filter(Boolean);
  const worst = parts.reduce((a, b) => (a && a.need >= b.need ? a : b), null);
  return { parts, pocket: worst ? worst.need : 0, total: worst ? worst.need * parts.length : 0, limit: worst ? worst.limit : "", id: worst ? worst.id : "" };
}

// Quand quelques valeurs d'une section coûtent bien plus que le reste : combien
// en garder pour diviser la somme par deux au moins, ou null.
export function cheaper(rows, got) {
  const worst = got.parts.find((p) => p.id === got.id);
  if (!worst) return null;
  const others = Math.max(0, ...got.parts.filter((p) => p !== worst).map((p) => p.need)), list = inside(rows, worst.id);
  for (let n = worst.codes.length - 1; n > 0; n -= 1) {
    const pocket = Math.max(others, list[n - 1].need);
    if (pocket * 2 <= got.pocket) return { id: worst.id, n, instead: worst.codes.length, total: pocket * got.parts.length };
  }
  return null;
}

// ---------- Montants ----------
const USDT = { code: "USDT", label: "USDT", rate: 1, decimals: 0 };
export const own = () => (S && S.devise && S.devise.rate && S.devise.code !== "USDT" ? S.devise : null);      // votre monnaie
const mine = () => (unit === "local" && own()) || USDT;
// Une somme minimale s'arrondit au-dessus : arrondie en dessous, elle ne suffirait pas.
function amount(v, d) {
  const digits = d.decimals ?? 2, k = 10 ** digits;
  return nf(digits).format(Math.ceil(v * d.rate * k - 1e-6) / k);
}
export const money = (v, d = mine()) => `${amount(v, d)} ${d.label || d.code}`;
// Un montant déjà en main (capital, poche) : à l'unité la plus proche.
export const held = (v, d = mine()) => `${nf(d.decimals ?? 2).format(v * d.rate)} ${d.label || d.code}`;
// La même somme dans l'autre monnaie ; vide si son cours n'est pas connu.
export const other = (v, write = money) => (own() ? "≈ " + write(v, mine() === USDT ? own() : USDT) : "");

// ---------- Combien faut-il ? ----------
function tile(s) {
  const box = el("label", "sx-tile"), name = el("span", "sx-name"), line = el("span", "sx-count"), input = el("input");
  box.dataset.sum = s.id;
  name.append(icon(sectionOf(s.id).icon), el("span", "", s.name));
  input.type = "number";
  input.min = 0;
  input.max = s.usable;
  input.setAttribute("aria-label", `${s.name} : nombre de valeurs`);
  input.addEventListener("input", () => {
    counts[s.id] = Math.max(0, Math.min(Number(input.max), Math.floor(Number(input.value) || 0)));
    drawAnswer();
  });
  input.addEventListener("blur", () => { input.value = counts[s.id]; });       // « 99 » redevient le nombre retenu
  line.append(input, el("span", "sub"));
  box.append(name, line, el("span", "sub sx-need"));
  return box;
}

// Le même nombre partout ; 0 : toutes les valeurs.
function setAll(n) {
  D.sections.forEach((s) => { counts[s.id] = Math.min(n || s.usable, s.usable); });
  $$("#sx-tiles input").forEach((x) => { x.value = counts[x.closest("[data-sum]").dataset.sum]; });
  drawAnswer();
}

function explain(calm) {
  const n = calm.parts.length, less = cheaper(D.rows, calm);
  if (!n) return ["Dites combien de valeurs vous voulez dans au moins une section."];
  return [
    n > 1 ? `${n} poches égales de ${money(calm.pocket)}, une par section : ${calm.limit}, la valeur la plus exigeante, en fixe la taille.`
      : `Une seule poche : ${calm.limit}, la valeur la plus exigeante, en fixe la taille.`,
    less && `Bien moins cher : ${less.n} au lieu de ${less.instead} dans « ${D.sections.find((s) => s.id === less.id).name} », et ${money(less.total)} suffisent.`,
    "Jours agités : quand un cours s'agite, son stop s'éloigne et l'achat rétrécit. Cette somme suffisait 95 % des jours depuis un an.",
    "Chaque valeur devient achetable, pas toutes à la fois : une poche tient de quatre à six positions.",
  ].filter(Boolean);
}

function drawAnswer() {
  const calm = estimate(D.rows, counts), rough = estimate(D.rows, counts, "rough"), n = calm.parts.length;
  D.sections.forEach((s) => {
    const box = $(`[data-sum="${s.id}"]`), part = calm.parts.find((p) => p.id === s.id);
    box.querySelector("input").max = s.usable;
    box.querySelector(".sx-count .sub").textContent = `sur ${s.usable}`;
    box.querySelector(".sx-need").textContent = part ? `À elle seule : ${money(part.need)}` : "Aucune valeur";
    box.classList.toggle("limit", n > 1 && calm.id === s.id);
  });
  [["#sx-calm", calm], ["#sx-rough", rough]].forEach(([id, sum]) => {
    $(id + " strong").textContent = n ? money(sum.total) : "—";
    $(id + " .sub").textContent = n ? other(sum.total) : "";
  });
  $("#sx-why").replaceChildren(...explain(calm).map((t) => el("li", "", t)));
  $("#sx-take").disabled = !n;
}

function figure(id, label, cls) {
  const box = el("div", "sx-figure " + cls);
  box.id = id;
  box.append(el("span", "label", label), el("strong", "num", "—"), el("span", "sub"));
  return box;
}
function calculator(onTake) {
  const tiles = el("div", "sx-tiles"), tools = el("div", "toolbar"), sums = el("div", "sx-figures"), why = el("ul", "sx-why");
  tiles.id = "sx-tiles";
  why.id = "sx-why";
  tools.append(el("span", "tool-label", "Dans chaque section"),
    ...PRESETS.map((n) => button(n > 1 ? `${n} valeurs` : "1 valeur", "btn ghost small", () => setAll(n))),
    button("Toutes", "btn ghost small", () => setAll(0)));
  sums.setAttribute("aria-live", "polite");
  sums.append(figure("sx-calm", "Somme minimale, stops du jour", "main"), figure("sx-rough", "Pour tenir aussi les jours agités", ""));
  const take = button("Prendre ce choix", "btn", () => onTake(estimate(D.rows, counts), Math.ceil(estimate(D.rows, counts, "rough").total)));
  take.id = "sx-take";
  return card("Combien faut-il ?",
    el("p", "hint", "Écrivez combien de valeurs vous voulez dans chaque section. À chaque achat, le bot ne risque que 1 % de la poche : trop petite, elle donne un ordre que la plateforme refuse. La somme minimale est celle où l'achat passe tout juste."),
    tools, tiles, sums, why, take);
}

// ---------- Selon le nombre ----------
function drawGrid() {
  const node = $("#sx-grid"), ids = D.sections.map((s) => s.id), d = mine();
  $(".sx-gridunit").textContent = `montants en ${d.label || d.code}`;
  table(node, ["Nombre", "Les six ensemble", ...D.sections.map((s) => s.name)], D.grid.map((g) => ({
    key: g.n,
    cells: [g.n ? nf(0).format(g.n) : "Toutes", amount(days === "need" ? g.total : g.rough, d),
      ...ids.map((id) => (g.cells[id] ? amount(g.cells[id][days], d) : "–"))],
    cls: { 0: "sx-all", 1: "sx-all" },
  })), (n) => { setAll(n); $("#sx-tiles").scrollIntoView({ block: "center", behavior: "smooth" }); }, "Pas encore de lecture.", false);
  if (days !== "need") return;
  const sorted = Object.fromEntries(ids.map((id) => [id, inside(D.rows, id, days)]));
  $$("tbody tr", node).forEach((tr, k) => ids.forEach((id, j) => {
    const g = D.grid[k], all = sorted[id], last = g && all[(g.n || all.length) - 1];
    if (last) tr.children[j + 2].title = `La plus exigeante : ${short(last)}`;
  }));
}
function byNumber() {
  const tools = el("div", "toolbar"), wrap = el("div", "table-wrap"), grid = el("table");
  const group = segGroup("Stops", [["need", "Du jour"], ["rough", "Jours agités"]], "sxdays", days);
  $$("button", group).forEach((b) => b.addEventListener("click", () => {
    days = b.dataset.sxdays;
    $$("button", group).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    drawGrid();
  }));
  tools.append(group);
  grid.id = "sx-grid";
  wrap.tabIndex = 0;
  wrap.append(grid);
  const box = card("Selon le nombre de valeurs", tools, wrap,
    el("p", "sub", "Le même nombre dans chaque section. « Les six ensemble » : six poches de la taille de la plus exigeante ; les autres colonnes : une section seule. « – » : elle compte moins de valeurs achetables. Touchez une ligne pour la reprendre dans le calcul."));
  box.querySelector(".card-head").append(el("span", "sub sx-gridunit"));
  return box;
}

// ---------- Partie de la page ----------
// `onTake(calcul, capital)` : « Prendre ce choix » ; `onUnit()` : autre monnaie.
export function buildSum(onTake, onUnit) {
  const part = el("div", "page-part"), tools = el("div", "toolbar sx-unit");
  part.id = "sx-sum";
  tools.hidden = true;
  tools.addEventListener("click", (e) => {
    const b = e.target.closest("[data-sxunit]");
    if (!b) return;
    unit = b.dataset.sxunit;
    prefs.set("sections:unit", unit);
    onUnit();
  });
  part.append(el("h2", "page-section", "Somme minimale"), tools, calculator(onTake), byNumber());
  return part;
}
export function drawSum(data) {
  const first = !D, d = own(), tools = $("#sx-sum .sx-unit");
  D = data;
  tools.hidden = !d;
  if (d) tools.replaceChildren(segGroup("Montants en", [["usdt", "USDT"], ["local", d.label || d.code]], "sxunit", unit));
  if (first) $("#sx-tiles").replaceChildren(...D.sections.map(tile));
  if (first) setAll(1); else drawAnswer();
  drawGrid();
}
