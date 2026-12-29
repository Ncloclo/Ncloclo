// Panneau TrendGuard, « L'entraînement du bot » dans l'Atelier
// (docs/ENTRAINEMENT.md) : le réseau de DeepMind qui lit par le sens, la couche
// de neurones que le bot entraîne par-dessus, sur ce PC, et ses notes avec et
// sans elle. Vous pouvez installer le réseau, revenir à l'origine ou reprendre
// la couche entraînée ; rien ici ne touche à la règle de trading.

import { $, button, card, el, ftime, lang, nf } from "./core.js";
import { fold, grid, list, tagged } from "./formes.js";

const MARKS = [["beginner", "Questions de débutant"], ["course", "Questions des cours"], ["exam", "Phrases d'examen"]];
let seen = "", send = null;

function net(T) {                                        // le réseau de DeepMind, et ce qu'il a lu
  if (T.installing) return [el("p", "", `Téléchargement du réseau : ${T.installing}`)];
  if (T.missing) {
    const out = [el("p", "", "Le réseau de DeepMind n'est pas installé : pour l'instant, le bot cherche par les mots seulement.")];
    if (T.tools) out.push(el("p", "sub", `Outils à installer d'abord sur ce PC : ${T.tools}`));
    if (T.failed) out.push(el("p", "sub down", `Le téléchargement a échoué (${T.failed}). Rien d'incomplet n'est gardé : vous pouvez recommencer.`));
    return out;
  }
  const L = T.library;
  return [el("p", "", `Bibliothèque lue par le sens : ${nf(0).format(L.read)} passage(s), encore ${nf(0).format(L.left)} à lire.`),
    el("p", "sub", `Exercices écrits par le modèle local : ${T.exercises} question(s) ; ${T.waiting} phrase(s) attendent les leurs.`)];
}
function layer(T) {                                      // la couche entraînée
  const [cls, icon, text] = T.off ? ["warn", "↺", "mise de côté : le bot se sert du réseau de DeepMind seul"]
    : T.in_use ? ["up", "✓", "en service : elle fait mieux que le réseau seul"]
      : T.runs.length ? ["muted", "–", "écartée : pas mieux que le réseau seul au dernier essai"] : ["muted", "·", "pas encore entraînée"];
  const p = el("p");
  p.append(el("span", "", "Couche entraînée :"), " ", tagged(cls, icon, text));
  return p;
}
const share = ([right, asked]) => (asked ? `${right} / ${asked}` : "—");
const used = (r) => r.used ?? r.asked;                   // les questions qui ont servi ; les premiers entraînements n'en tenaient qu'un compte
function exercises(r) {                                  // les questions du modèle local ont-elles aidé ?
  if (typeof r.exercises !== "boolean") return [];
  return [el("p", "sub", r.exercises ? "Les exercices du modèle local l'améliorent : ils ont servi."
    : "Les exercices du modèle local, essayés aussi, ne l'amélioraient pas : cette couche s'en passe.")];
}
function last(T) {                                       // le dernier entraînement : avec et sans la couche
  const r = T.runs[T.runs.length - 1];
  if (!r) return [];
  return [
    el("p", "sub", `Dernier entraînement : ${ftime(r.at)}, sur ${used(r)} questions et ${r.subjects} sujets. Les notes portent sur des sujets que la couche n'avait jamais vus.`),
    grid(["Bonnes réponses", "Réseau seul", "Avec la couche"], MARKS.map(([k, name]) => [
      el("strong", "", name), el("span", "", share(r.before[k])), el("span", "", share(r.after[k]))])),
    ...exercises(r),
    el("p", "sub", `Questions sans rapport avec la finance qui trouvent à tort une réponse : ${r.elsewhere[0]} sur ${r.elsewhere[1]}.`),
    fold("en:runs", "Les entraînements précédents", list([...T.runs].reverse(), (x) => [el("span", "sub", ftime(x.at)), " ",
      el("span", "", x.kept ? `${used(x)} questions : couche gardée` : `${used(x)} questions : couche écartée`)]))];
}
function acts(T) {
  const out = [], ask = (action) => () => send("/api/atelier/entrainement", { action });
  if (T.missing && !T.tools && !T.installing) out.push(button("Installer (346 Mo)", "btn small", ask("installer")));
  if (T.off) out.push(button("Reprendre la couche entraînée", "btn small", ask("reprendre")));
  else if (T.in_use) out.push(button("Revenir à l'origine", "btn small", ask("origine")));
  return out;
}

export function trainingCard(post) {
  send = post;
  const c = card("L'entraînement du bot",
    el("p", "sub", "Une couche de neurones apprend, des cours du bot, à comprendre ce que demande une question, même posée avec d'autres mots. Elle s'ajoute à un réseau de DeepMind, tourne sur ce PC, et n'est gardée que si elle fait mieux que lui sur des sujets qu'elle n'a jamais vus. Elle ne touche pas à la règle de trading."),
    el("div", "en-net"), el("div", "en-layer"), el("div", "en-last"), el("div", "row-end rep-actions en-acts"));
  c.id = "at-train";
  return c;
}
export function renderTraining(T) {
  const box = $("#at-train"), now = lang() + JSON.stringify(T || null);
  box.hidden = !T;
  if (!T || now === seen) return;                        // rien de neuf : la lecture n'est pas dérangée
  seen = now;
  $(".en-net", box).replaceChildren(...net(T));
  $(".en-layer", box).replaceChildren(layer(T));
  $(".en-last", box).replaceChildren(...last(T));
  $(".en-acts", box).replaceChildren(...acts(T));
}
