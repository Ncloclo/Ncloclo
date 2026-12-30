// Panneau TrendGuard, « Trading auto » : la technique que suit chaque section,
// d'où elle vient, ce qu'elle a donné dans l'étude, époque par époque, et ce
// qu'elle donne depuis qu'elle est suivie. Une section se coche ou se décoche.

import { button, card, el, fR, lang, nf, verbatim } from "../core.js";
import { grid } from "../formes.js";
import { many } from "../trading/mots.js";
import { check, facts } from "../trading/pieces.js";
import { evening, EVERY, HEALTH, SECTIONS, share, signedShare, STATUS, TRIALS } from "./mots.js";

let ui = null, act = null;
export function start(host, send) {
  act = send;
  ui = { body: el("div", "au-techs"), keep: button("Garder ce choix", "btn small", (b) => save(b)), said: el("p", "sub") };
  ui.keep.hidden = true;
  const c = card("Une technique par section", el("p", "hint", "Dix-huit façons d'acheter et sept de vendre, tirées de la recherche, éprouvées sur vingt-sept ans. Une section où rien ne gagne reste en dehors : ne pas trader est aussi une décision."), ui.body, ui.keep);
  host.append(c);
}

const chosen = new Set();
let drawn = "";
async function save(b) {
  await act("choose", { sections: [...chosen] }, b);
  ui.keep.hidden = true;
}

const pct = (v) => (v == null ? "–" : signedShare(v));
function evidence(s) {                                   // les trois époques de l'étude
  const x = s.study;
  if (!x) return el("p", "sub", "Pas encore étudiée.");
  const rows = x.epochs.map((e) => [e.name, pct(e.growth), pct(e.fall), nf(0).format(e.n), fR(e.mean_r), pct(e.held)]);
  return grid(["Époque", "Par an", "Pire baisse", "Trades", "Par trade", "Gardée sans rien faire, par an"], rows);
}
const missed = (s) => ((s.study && s.study.missed) || []).map((k) => TRIALS[k] || k);
function doubts(s) {                                     // ce que l'étude lui reproche : dit, jamais caché
  const list = missed(s);
  if (!list.length) return el("p", "sub", "Elle a réussi les neuf épreuves.");
  const p = el("p", "sub", "Épreuves manquées : ");
  list.forEach((x, k) => p.append(el("span", "", x), k < list.length - 1 ? ", " : "."));
  return p;
}
function one(s) {
  const [cls, word, why] = STATUS[s.status], box = el("article", "au-tech"), head = el("header");
  const tick = check(SECTIONS[s.section], s.open, (on) => {
    if (on) chosen.add(s.section); else chosen.delete(s.section);
    ui.keep.hidden = false;
    ui.keep.disabled = !chosen.size;
  });
  tick.classList.add("au-tick");
  const tag = el("span", "tag " + cls, word);
  tag.title = why;
  head.append(tick, tag);
  box.append(head);
  if (s.status === "ecart") {
    const best = el("p", "sub", "La meilleure candidate était : ");
    best.append(el("span", "", lang() === "fr" ? s.name : s.en), ".");
    box.append(el("p", "", why), best, evidence(s), doubts(s));
    return box;
  }
  const name = el("p", "au-name");
  name.append(el("strong", "", lang() === "fr" ? s.name : s.en), verbatim("span", "sub", s.source), el("span", "sub", EVERY[s.every]));
  box.append(name, facts([["Achat", s.how], ["Vente", s.sells]], "dl au-how"));
  box.append(evidence(s), doubts(s));
  const live = s.live.n ? `Depuis le début : ${many(s.live.n, "trade")} clos, ${fR(s.live.mean_r)} par trade.` : s.held ? `Aucun trade clos encore. En cours : ${many(s.held, "position")}.` : "Aucun trade clos encore, aucune position.";
  box.append(el("p", "sub", live));
  if (s.health) box.append(el("p", "warn", HEALTH[s.health]));
  return box;
}
export function show(v) {
  const now = JSON.stringify(v.sections);
  if (now === drawn) return;                             // rien n'a changé : un choix en cours n'est pas défait
  drawn = now;
  chosen.clear();
  v.sections.filter((s) => s.open).forEach((s) => chosen.add(s.section));
  ui.keep.hidden = true;
  ui.body.replaceChildren(...v.sections.map(one));
}

// ---------- Ce que valent les conseillers ----------
let board = null;
export function startBoard(host) {
  board = el("div");
  host.append(card("Ce que valent les conseillers", el("p", "hint", "Chaque avis est noté vingt séances plus tard. Une voix ne compte que si ses « contre » tombent juste nettement plus souvent que le hasard, sur trente avis au moins ; elle peut alors réduire un achat, jamais l'agrandir."), board));
}
export function showBoard(v, adviser) {
  if (!v.board.length) { board.replaceChildren(el("p", "sub", "Aucun avis rendu pour l'instant.")); return; }
  const fell = v.board.find((r) => r.fell != null);
  board.replaceChildren(grid(["Conseiller", "Avis rendus", "Notés", "Justes", "« Contre » justes", "Voix"], v.board.map((r) => [adviser(r.by), nf(0).format(r.said), nf(0).format(r.graded), share(r.right),
    r.against ? `${share(r.against_right)} (${r.against})` : "–", el("span", "tag " + (r.voice ? "up" : "muted"), r.voice ? "comptée" : "pas encore")])),
  el("p", "sub", fell ? `Pour comparer : ${share(fell.fell)} de toutes les valeurs proposées ont baissé en vingt séances.` : `Les premiers avis seront notés vingt séances après la première réunion, tenue le ${evening(v.since)}.`));
}
export const nameOf = (v) => Object.fromEntries(v.sections.map((s) => [s.section, lang() === "fr" ? s.name : s.en]));
