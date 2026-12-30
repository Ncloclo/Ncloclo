// Panneau TrendGuard, page « Trading manuel » (docs/TRADING_MANUEL.md) : vous
// décidez, la bourse fictive exécute. Quatre vues : trader (graphiques, ticket,
// positions, listes, alertes), les marchés (filtre, carte de chaleur), le bilan et
// le rejeu sur le passé. Chaque partie est dans js/trading/ ; ici, on les assemble,
// et l'on fait battre la page. Aucun ordre réel ne part d'ici.

import { $, $$, button, card, el, fpct, fusd, prefs, tone } from "../core.js";
import { list } from "../formes.js";
import { currentTab, register } from "../navigation.js";
import * as bilan from "../trading/bilan.js";
import { B, follow, readSheet, refresh, sheetAt } from "../trading/bureau.js";
import * as carnet from "../trading/carnet.js";
import * as graphiques from "../trading/graphiques.js";
import * as marche from "../trading/marche.js";
import { gain, many, part, sum } from "../trading/mots.js";
import { choice, drop, figure } from "../trading/pieces.js";
import * as rejeu from "../trading/rejeu.js";
import * as reperes from "../trading/reperes.js";
import * as tableaux from "../trading/tableaux.js";
import * as ticket from "../trading/ticket.js";

const VIEWS = [["trade", "Trader", "Graphiques, ordres, positions, listes et alertes"], ["market", "Marchés", "Filtrer les valeurs des six sections, carte de chaleur"],
  ["review", "Bilan", "Ce que disent vos trades clos"], ["replay", "Rejeu", "S'exercer sur le passé, bougie par bougie"]];
const BEAT = 5, SHEET_MS = 10000, NAMES_MS = 60000;      // la page, la fiche de la valeur, le catalogue
let view = prefs.get("trade:view", "trade"), real = false, ready = null, namesAt = 0;
const ui = { panes: {} };

// ---------- Construction ----------
(function build() {
  const sec = el("section", "page trading-page"), head = el("div", "tr-head");
  sec.id = "page-trading";
  sec.dataset.title = "Trading manuel";
  ui.account = choice("Compte du trading manuel", [["demo", "Démo : argent fictif"], ["live", "Live : argent réel"]], "demo", (k) => { real = k === "live"; arrange(); }, "tr-account");
  ui.view = choice("Vue", VIEWS, view, show);
  ui.strip = el("div", "tr-strip");
  ui.news = el("ul", "alert-list");
  ui.keys = shortcuts();
  head.append(ui.account, ui.view, ui.keys);
  VIEWS.forEach(([id]) => { ui.panes[id] = el("div", "tr-pane"); ui.panes[id].dataset.view = id; });
  ui.live = liveCard();
  sec.append(head, ui.news, ui.strip, ui.live, ...Object.values(ui.panes));
  $("#pages").append(sec);
  arrange();
})();
function shortcuts() {
  const keys = [["/", "chercher une valeur"], ["A", "acheter"], ["V", "vendre"], ["1 à 7", "unité de temps, de 1 minute à 1 semaine"], ["Échap", "lâcher un outil, un dessin"], ["Suppr", "supprimer le dessin choisi"],
    ["Clic droit", "ordre, stop, objectif ou alerte à ce cours"], ["Espace, →", "rejeu : lecture, bougie suivante"]];
  const d = drop(button("Raccourcis", "btn ghost small", () => { /* le volet s'en charge */ }), (box) => box.replaceChildren(list(keys, ([k, said]) => [el("kbd", "", k), " ", el("span", "", said)], "plain tr-keys")));
  return d.root;
}
// Le trading manuel réel n'existe pas encore : la page le dit, et ce qu'il faudra.
function liveCard() {
  const c = card("Trading manuel en Live", el("p", "hint", "Cette plateforme n'envoie encore aucun ordre réel : tout s'y joue en argent fictif. Vos ordres réels demanderont les mêmes garanties que ceux du bot, plus une confirmation à chaque ordre."),
    list(["Le compte Live en service, après ses cinq étapes (clé sans droit de retrait, verrous, conditions du réel).", "L'ordinateur où tourne le bot : jamais d'ordre réel depuis le téléphone.",
      "Un récapitulatif à confirmer pour chaque ordre, avec sa somme, son risque et ses frais.", "Seulement ce que Binance vend au comptant ; les autres sections se tradent chez un courtier."], (x) => [x], "tr-list-dots"));
  c.append(button("Voir les étapes du compte Live", "btn small", () => { location.hash = "#accounts"; }));
  c.hidden = true;
  return c;
}
function arrange() {
  ui.live.hidden = !real;
  [ui.strip, ui.view, ui.keys].forEach((x) => { x.hidden = real; });
  Object.entries(ui.panes).forEach(([id, pane]) => { pane.hidden = real || id !== view; });
  if (view !== "replay" || real) rejeu.leave();
}
function show(id) {
  view = id;
  prefs.set("trade:view", id);
  ui.view.choose(id);
  arrange();
  if (ready) render().catch(() => { /* dit au prochain battement */ });
}

// ---------- Le compte ----------
function strip(v) {
  const a = v.account, open = v.positions.length;
  ui.strip.replaceChildren(
    figure("Votre bourse fictive", fusd(a.value), `${gain(a.gain)} (${fpct(a.gain_pct)})`, tone(a.gain)),
    figure("Libre", fusd(a.free), a.reserved > 0 ? `${sum(a.reserved)} réservés par vos ordres` : ""),
    figure("Investi", fusd(a.invested), `${many(open, "position")} · ${many(v.orders.length, "ordre")}`),
    figure("Gains en cours", gain(a.running), `${gain(a.closed)} encaissés`, tone(a.running)),
    figure("Risque ouvert", fusd(a.risk), `${part(a.risk_pct)} si tous vos stops sont touchés`, a.risk_pct > 6 ? "down" : ""),
    figure("Bitcoin conservé", fpct(a.bitcoin_pct), "sur la même période", tone(a.bitcoin_pct)));
  const lost = Object.keys(v.pulse.troubles || {}).length;
  ui.news.replaceChildren(...[
    v.example && ["warn", "Démonstration du panneau : cours et bourse d'exemple."],
    !v.pulse.held && ["crit", "Un autre panneau tient déjà cette bourse : ici, vous pouvez seulement la lire."],
    v.pulse.stopped && ["warn", "Vos ordres ne sont plus suivis : relancez le panneau."],
    lost > 0 && ["warn", `Cours illisibles en ce moment (${many(lost, "valeur")}) : vos ordres seront confrontés aux cours manqués dès leur retour.`],
  ].filter(Boolean).map(([cls, text]) => el("li", cls, text)));
}
follow("bourse", strip);
follow("vue", (id) => { real = false; ui.account.choose("demo"); show(id); });

// ---------- Battre ----------
async function begin() {
  const { trade, market, review, replay } = ui.panes, left = el("div", "tr-left"), center = el("div", "tr-center"), right = el("div", "tr-right");
  trade.append(left, center, right);
  ticket.start(right);
  const stage = el("div", "card tr-stage-card");
  center.append(stage);
  tableaux.start(center);
  carnet.start(right);
  await graphiques.start(stage);
  await reperes.start(left).catch(() => { /* catalogue muet : relu dans une minute */ });
  marche.start(market);
  bilan.start(review);
  rejeu.start(replay);
}
async function render() {
  if (!ready) ready = begin();
  await ready;
  await refresh();
  if (real) return;
  const now = Date.now();
  if (now - sheetAt > SHEET_MS) await readSheet();
  if (view === "trade") {
    if (now - namesAt > NAMES_MS) { namesAt = now; await Promise.all([graphiques.rename(), reperes.reread()]).catch(() => { /* catalogue muet : relu dans une minute */ }); }
    await Promise.all([graphiques.beat(), carnet.read()]);
  } else if (view === "market") await marche.render();
  else if (view === "review") await bilan.render();
}
register("trading", render, BEAT);
export function restyleTrading() { if (ready) [graphiques, bilan, rejeu].forEach((x) => x.restyle()); }

// ---------- Boutons du haut, clavier ----------
const buttons = $$("#trade-seg button"), PAGE = { manual: "#trading", auto: "#auto" };
buttons.forEach((b) => b.addEventListener("click", () => { location.hash = PAGE[b.dataset.trade]; }));
const mark = () => buttons.forEach((b) => { if (location.hash === PAGE[b.dataset.trade]) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
window.addEventListener("hashchange", mark);
mark();
const INTERVALS = ["1m", "5m", "15m", "1h", "4h", "1d", "1w"];
document.addEventListener("keydown", (e) => {
  if (currentTab() !== "trading" || !B.view || real || e.ctrlKey || e.metaKey || e.altKey || e.target.matches("input, textarea, select") || document.querySelector("dialog[open]")) return;
  const k = e.key.toLowerCase();
  let used = true;
  if (view === "replay" && (e.key === " " || e.key === "ArrowRight")) { if (e.key === " ") rejeu.space(); else rejeu.forward(); }
  else if (view !== "trade") used = false;
  else if (k === "/") graphiques.search();
  else if (k === "a") ticket.open("buy");
  else if (k === "v") ticket.open("sell");
  else if (/^[1-7]$/.test(k)) graphiques.interval(INTERVALS[k - 1]);
  else used = graphiques.key(e.key);
  if (used) e.preventDefault();
});
