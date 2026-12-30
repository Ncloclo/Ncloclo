// Panneau TrendGuard, page « Trading auto » (docs/TRADING_AUTO.md) : une équipe
// d'agents se réunit une fois par jour et fait vivre une bourse fictive sur les
// six sections. Vous la mettez en service, vous choisissez ses sections, vous
// relisez ce qu'elle a décidé et pourquoi. Aucun ordre réel ne part d'ici.

import { $, api, button, card, el, fdur, ftime, toast } from "../core.js";
import { sure } from "../formes.js";
import { register } from "../navigation.js";
import { adviser, working } from "../auto/mots.js";
import * as reunion from "../auto/reunion.js";
import * as suivi from "../auto/suivi.js";
import * as techniques from "../auto/techniques.js";
import { entry, field } from "../trading/pieces.js";

const BEAT = 10;
const ui = {};
let V = null, turn = 0;                                  // `turn` : une lecture partie avant un clic n'en efface pas le résultat

// ---------- Construction ----------
(function build() {
  const sec = el("section", "page trading-page auto-page");
  sec.id = "page-auto";
  sec.dataset.title = "Trading auto";
  ui.state = el("p", "au-state");
  ui.next = el("p", "sub");
  ui.toggle = button("Mettre en service", "btn", (b) => act("switch", { on: !(V && V.on) }, b));
  const words = el("div", "au-words"), head = el("div", "card au-head");
  words.append(ui.state, ui.next);
  head.append(words, ui.toggle);
  ui.news = el("ul", "alert-list");
  ui.strip = el("div", "tr-strip");
  const columns = el("div", "au-columns"), left = el("div", "au-col"), right = el("div", "au-col"), wide = el("div", "au-col");
  columns.append(left, right);
  sec.append(head, ui.news, ui.strip, columns, wide);
  $("#pages").append(sec);
  reunion.start(left);
  suivi.start(ui.strip, right);
  techniques.start(wide, act);
  techniques.startBoard(wide);
  wide.append(agents(), purse());
})();
function agents() {                                      // qui est dans l'équipe, et ce que chacun a le droit de faire
  const who = [["Veilleur des cours", "Il vérifie que les clôtures du jour sont arrivées. Sur un cours ancien, rien ne s'achète."],
    ["Six spécialistes", "Un par section. Chacun applique la technique que l'étude a retenue pour elle : achats, stops qui montent, ventes."],
    ["Contradicteur", "Il cherche ce qui parle contre un achat : hausse précipitée, année en baisse, valeur agitée, même pari deux fois."],
    ["Modèles d'IA", "Celui de ce PC, et ceux en ligne dès qu'une clé est là. Ils lisent des faits publics et donnent leur avis ; ils ne passent aucun ordre."],
    ["Gestionnaire du risque", "1 % de la part de la section par achat, 8 positions et 25 % au plus par valeur, rien après une perte de 8 % en un jour. Il a le dernier mot."],
    ["Exécutant", "Il passe les ordres fictifs, avec les frais et les écarts de chaque marché, et un stop catastrophe."],
    ["Auditeur", "Il note chaque avis vingt séances plus tard, et suspend une technique qui déçoit."]];
  const box = el("div", "au-agents");
  box.append(...who.map(([name, role]) => { const a = el("article"); a.append(el("strong", "", name), el("p", "", role)); return a; }));
  return card("L'équipe", box);
}
function purse() {
  const amount = entry("USDT"), line = el("div", "toolbar");
  amount.value = "10000";
  line.append(field("Nouvelle bourse de", amount), sure("Recommencer", "btn danger small", "Confirmer : tout reprendre à zéro", (b) => act("restart", { capital: amount.value }, b)));
  return card("Recommencer", el("p", "hint", "L'ancienne bourse est archivée. Les avis déjà notés restent : ce que l'équipe a appris de ses conseillers ne s'efface pas."), line);
}

// ---------- Agir ----------
async function act(what, body, b) {
  if (b) b.disabled = true;
  turn += 1;
  try {
    const r = await api("/api/auto/" + what, { body });
    turn += 1;
    if (r.auto) show(r.auto);
    return r;
  } catch (e) {
    toast(e.message, "err");
    return null;
  } finally {
    if (b) b.disabled = false;
  }
}

// ---------- Montrer ----------
function status(v) {
  const doing = working(v.busy);
  ui.state.replaceChildren(el("span", "dot " + (v.on ? "on" : "off")), el("strong", "", v.on ? "L'équipe est en service" : "L'équipe est en pause"), el("span", "badge", "argent fictif"));
  ui.next.textContent = doing || (!v.on ? "Elle ne décide rien. Mise en service, elle se réunit une fois par jour, peu après minuit UTC, et fait vivre seule sa bourse fictive."
    : v.next == null ? "" : v.next <= v.now ? "Réunion dans un instant : elle attend les clôtures du jour." : `Prochaine réunion le ${ftime(v.next)} (dans ${fdur(v.next - v.now)}).`);
  ui.toggle.textContent = v.on ? "Mettre en pause" : "Mettre en service";
  ui.toggle.classList.toggle("ghost", v.on);
  const lost = Object.keys(v.pulse.troubles || {}).length;
  ui.news.replaceChildren(...[
    v.example && ["warn", "Démonstration du panneau : équipe, cours et bourse d'exemple."],
    !v.held && ["crit", "Un autre panneau tient déjà cette bourse : ici, vous pouvez seulement la lire."],
    v.trouble && ["warn", `La dernière réunion n'a pas abouti (${v.trouble}) : nouvel essai dans un quart d'heure.`],
    v.pulse.stopped && ["warn", "Les ordres de l'équipe ne sont plus suivis : relancez le panneau."],
    lost > 0 && ["warn", "Certains cours ne se lisent pas en ce moment : les ordres seront confrontés aux cours manqués dès leur retour."],
  ].filter(Boolean).map(([cls, text]) => el("li", cls, text)));
}
function show(v) {
  V = v;
  const names = techniques.nameOf(v);
  status(v);
  suivi.strip(v);
  suivi.curve(v);
  suivi.lines(v, names);
  reunion.show(v, names);
  techniques.show(v);
  techniques.showBoard(v, adviser);
}
async function render() {
  const mine = turn, v = await api("/api/auto");
  if (mine === turn) show(v);
}
register("auto", render, BEAT);
export function restyleAuto() { suivi.restyle(); }
