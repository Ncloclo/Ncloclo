// Panneau TrendGuard, « L'École du bot » dans l'Atelier (docs/ECOLE.md) : le
// bulletin des huit matières, les notes des examens, la cadence et le
// journal ; et, sous chacun de vos contenus, son parcours entre les cinq
// agents (trendguard/parcours.py rend des codes, ce fichier en fait des
// phrases). Information seulement : rien ne change dans le bot d'ici, sauf ce
// que vous dites qu'est un contenu.

import { $, button, card, el, ftime, lang, nf, verbatim } from "./core.js";
import { VERDICT } from "./etudes.js";
import { fold, grid, link, list, said, tagged } from "./formes.js";

const LEVELS = ["Licence", "Master", "Doctorat", "Spécialités", "Approfondissements"];
const PUPILS = [["bot", "Le bot"], ["model", "Modèle local seul"], ["notes", "Modèle local, avec les cours du bot"]];
export const NATURES = { technique: "technique de trading", cours: "cours à apprendre", consignes: "consignes de construction",
  actualite: "actualité", donnees: "tableau de données", autre: "autre sujet" };
const BY = { vous: "c'est votre choix", signes: "d'après ses signes", modele: "d'après le modèle local" };
const LEARNT = ["technique", "cours"];     // ce qui s'apprend : contrôlé, exercé
// Ce que le bot fait d'un contenu : [couleur, icône, phrase], par code.
export const ADVICE = {
  a_identifier: ["muted", "·", "Le bot dira ce que c'est à son prochain cycle."],
  etude_a_venir: ["watch", "⏳", "Les treize agents l'étudieront dès que le PC s'y prête : ses règles, leurs preuves, puis un rejeu sur les données du bot."],
  etude_en_cours: ["watch", "⏳", "Les treize agents l'étudient en ce moment."],
  etude_a_reprendre: ["watch", "⏳", "Son étude a été coupée : elle reprendra."],
  proposee: ["up", "✓", "Elle a réussi toutes les épreuves : voyez la proposition du Conseiller. Rien ne change sans votre accord."],
  rien_de_testable: ["muted", "–", "Aucune de ses règles ne peut être rejouée sur les données du bot : il la garde comme un cours."],
  regle_tient: ["muted", "–", "Étudiée et essayée : la règle du bot fait mieux. Rien ne change."],
  a_lire: ["watch", "⏳", "Pas encore lu : son tour vient."],
  a_verifier: ["warn", "⚠", "Une source dit le contraire d'une de ses affirmations : lisez la citation avant de vous y fier."],
  a_exercer: ["watch", "⏳", "Compris : les exercices viennent."],
  su: ["up", "✓", "Su : le bot retrouve ce qu'il dit."],
  a_revoir: ["watch", "↻", "À revoir : le bot rate encore des questions sur ce contenu."],
  suivie: ["up", "✓", "Le bot suit déjà ces étapes. Ses documents qui le disent :"],
  a_decider: ["warn", "?", "Aucun document du bot ne dit suivre ces étapes : voyez le Conseiller. Rien n'est construit sans vous."],
  sans_numero: ["muted", "–", "Des consignes pour construire le bot : il ne les applique jamais seul. Confiez-les à Claude dans ce projet, qui propose avant de faire."],
  vieillit: ["muted", "–", "Une actualité vieillit vite : le bot peut la citer, il ne l'apprend pas."],
  consultable: ["muted", "–", "Rachelle peut y chercher un chiffre ; il n'y a rien à exercer."],
  garde: ["muted", "–", "Sans rapport avec la finance : gardé pour vos questions, rien n'est cherché sur le web."],
};
let seen = "";

// ══════════════════════════════════════════════════════════════════════
// Le bulletin
// ══════════════════════════════════════════════════════════════════════

function mark([right, asked]) {                          // les notes d'un élève aux derniers examens
  const d = el("div", "vs-cell");
  if (!asked) d.append(el("span", "sub", "—"));
  else d.append(el("strong", "", `${right} / ${asked}`), el("span", "sub", `${nf(0).format((100 * right) / asked)} %`));
  return d;
}
function progress(m) {
  const d = el("div", "vs-cell"), bar = el("progress", "ec-bar");
  bar.max = m.total;
  bar.value = m.studied;
  bar.setAttribute("aria-hidden", "true");               // les nombres le disent déjà
  d.append(el("strong", "", `${m.studied} / ${m.total}`), bar);
  return d;
}
function bulletin(C) {
  const marks = grid(["Matière", "Cours étudiés", "Niveau validé", ...PUPILS.map((p) => p[1]), "Dernier examen"], C.matters.map((m) => [
    el("strong", "", m.matter), progress(m), m.degree ? tagged("up", "🎓", m.degree) : el("span", "sub", "pas encore"),
    ...PUPILS.map(([who]) => mark(m[who])), el("span", "sub", m.at ? ftime(m.at) : "—")]));
  const names = LEVELS.filter((n) => C.matters.some((m) => m.levels.some((x) => x.level === n)));
  const levels = grid(["Matière", ...names], C.matters.map((m) => [el("strong", "", m.matter), ...names.map((n) => {
    const x = m.levels.find((y) => y.level === n);
    return el("span", "", x ? `${x.studied} / ${x.total}` : "—");
  })]));
  return [marks,
    el("p", "sub", "Un examen : retrouver le sujet caché d'une phrase, parmi quatre. Répondre au hasard donne une bonne réponse sur quatre. Un niveau est validé quand presque tous ses sujets sont étudiés et que le bot réussit au moins 70 % de ses questions."),
    fold("ec:levels", "Les cours, niveau par niveau", levels)];
}
function figures(L) {                                    // en chiffres : vos contenus, les exercices, la journée, l'équipement
  const C = L.cursus, local = !L.local ? "non" : L.down ? "arrêté : ouvrez Ollama"
    : L.guest ? "laissé à un autre programme, qui se sert d'Ollama" : L.rest ? `au repos jusqu'au ${ftime(L.rest)}` : "oui";
  const next = el("p");
  next.append(el("span", "", "Prochain cours :"), " ", verbatim("strong", "", (lang() === "fr" ? C.next : C.next_en) || "—"));
  return [
    el("p", "", `Le bot a étudié ${C.studied} sujet(s) sur ${C.total}, dont ${C.added} qu'il a découverts lui-même.`), next,
    el("p", "sub", `Vos contenus : ${L.documents}, dont ${L.understood} compris (${L.read} par le modèle local), ${L.checked} contrôlé(s), ${L.researched} cherché(s) sur le web, ${L.asked} soumis aux IA.`),
    el("p", "sub", `Exercices : ${L.questions} question(s), ${L.due} à revoir · réussite sur 7 jours : ${L.accuracy === null ? "—" : `${L.accuracy} %`}`),
    el("p", "sub", `Aujourd'hui : ${L.web_today} lecture(s) du web · ${L.usd_today} $ dépensé(s) sur ${L.budget} $ · modèle local : ${local} · YouTube : ${L.youtube ? "oui" : "clé absente"} · IA en ligne : ${L.clouds.length ? L.clouds.join(", ") : "aucune (clé et prix à déclarer)"}`)];
}

export function schoolCard(post) {
  const c = card("L'École du bot",
    el("p", "sub", "Le bot et le modèle local étudient huit matières au même titre, de la licence au doctorat, puis chaque valeur suivie. Un cours naît d'une enquête dans les sources publiques, question par question ; il est ensuite compris, exercé et relu. Chaque semaine, un examen fait de phrases jamais lues mesure ce qu'ils savent, et ce qui est raté est corrigé dans les cours. Aucun cours ne change la règle de trading."),
    el("p", "ec-pace"), el("div", "ec-bulletin"), el("div", "ec-figures"), el("div", "ec-log"));
  const acts = el("div", "row-end rep-actions");
  acts.append(button("Apprendre maintenant", "btn small", () => post("/api/atelier/cycle", {})));
  c.append(acts);
  c.id = "at-learn";
  return c;
}
export function renderSchool(L) {
  const box = $("#at-learn"), now = lang() + JSON.stringify(L);
  box.hidden = !L;
  if (!L || now === seen) return;                        // rien de neuf : la lecture n'est pas dérangée
  seen = now;
  $(".ec-pace", box).replaceChildren(el("span", "sub", "Rythme du moment :"), " ", el("span", "", L.pace || "il commence dans une minute ou deux"));
  $(".ec-bulletin", box).replaceChildren(...bulletin(L.cursus));
  $(".ec-figures", box).replaceChildren(...figures(L));
  $(".ec-log", box).replaceChildren(fold("ec:log", "Ce qu'il vient de faire", list(L.log, (x) => [el("span", "sub", ftime(x.at)), " ", el("span", "", x.text)])));
}

// ══════════════════════════════════════════════════════════════════════
// Le parcours d'un contenu
// ══════════════════════════════════════════════════════════════════════

const DONE = ["up", "✓"], LATER = ["muted", "·"], NONE = ["muted", "–"];

function identified(e, R, post) {
  const out = [el("span", "", R.nature ? NATURES[R.nature] : "pas encore identifié")];
  if (R.nature) out.push(el("span", "sub", BY[R.by] || ""));
  if (R.matter) out.push(el("span", "tag muted", R.matter));
  const pick = el("select", "ec-pick");
  pick.setAttribute("aria-label", "Ce qu'est ce contenu, selon vous");
  [["", "le bot en juge"], ...Object.entries(NATURES)].forEach(([code, name]) => { const o = el("option", "", name); o.value = code; pick.append(o); });
  pick.value = R.by === "vous" ? R.nature : "";
  pick.addEventListener("change", () => post("/api/atelier/nature", { id: e.id, nature: pick.value }));
  return [R.nature ? DONE : LATER, ...out, pick];
}
function analysed({ how, notions, rules, dropped }) {
  if (!how) return [LATER, el("span", "sub", "pas encore lu")];
  const out = [DONE, el("span", "", how === "modèle local" ? "compris par le modèle local" : "compris par des extraits, le modèle local le relira")];
  if (rules || dropped) out.push(el("span", "sub", `${rules} règle(s) gardée(s), ${dropped} écartée(s)`));
  if (notions.length) out.push(verbatim("span", "sub", notions.join(", ")));
  return out;
}
function controlled(e, R) {
  const K = R.control;
  if (!LEARNT.includes(R.nature) || !R.finance) return [NONE, el("span", "sub", "sans objet : rien à contrôler ici")];
  if (!K.at) return [LATER, el("span", "sub", "ses affirmations seront comparées aux cours et aux pages publiques")];
  const out = [K.contredite ? ["warn", "⚠"] : K.confirmee ? DONE : NONE,
    el("span", "", `${K.confirmee} affirmation(s) confirmée(s), ${K.contredite} contredite(s), ${K.absente} sans source`)];
  if (!K.read) out.push(el("span", "sub", "le modèle local ne les a pas encore lues"));
  if (K.pages || K.ais) out.push(el("span", "sub", `${K.pages} page(s) du web gardée(s), ${K.ais} IA interrogée(s)`));
  if (K.said.length) out.push(fold(`${e.id}:said`, "Les preuves", list(K.said, (x) => [
    tagged(...(x.v === "contredite" ? ["warn", "⚠", "contredite"] : ["up", "✓", "confirmée"])), said(x.t, ""), said(`« ${x.quote} »`),
    x.url ? link(x.url, x.source) : verbatim("span", "sub", x.source)])));
  return out;
}
function validated(R) {
  const V = R.validation, asked = V.right + V.wrong, out = [], verdict = VERDICT[V.study];
  if (V.study && verdict) out.push(el("span", "tag " + verdict[1], verdict[0]));
  if (V.ideas) out.push(el("span", "", `${V.ideas} idée(s) essayée(s) sur la règle du bot`));
  if (asked && LEARNT.includes(R.nature)) out.push(el("span", "", `${V.right} exercice(s) réussi(s) sur ${asked}`));
  return out.length ? [DONE, ...out] : LEARNT.includes(R.nature) ? [LATER, el("span", "sub", "ni étude ni exercice pour l'instant")]
    : [NONE, el("span", "sub", "sans objet : ce contenu ne s'exerce pas")];
}

// Sous un contenu de la bibliothèque : ce que chaque agent en a fait. null :
// le bot ne suit pas ce contenu (une leçon, un fichier pas encore lu).
export function routeOf(e, R, post) {
  if (!R) return null;
  const [cls, icon, text] = ADVICE[R.advice.code] || ADVICE.garde, docs = R.advice.docs || [];
  const steps = [["Identification", ...identified(e, R, post)], ["Analyse", ...analysed(R.analysis)], ["Contrôle", ...controlled(e, R)],
    ["Validation", ...validated(R)],
    ["Conseil", [cls, icon], el("span", "", text), ...(docs.length ? [verbatim("span", "sub", docs.map((d) => `docs/${d}`).join(", "))] : [])]];
  return fold(`${e.id}:route`, "Son parcours", list(steps, ([name, [color, sign], ...rest]) => [tagged(color, sign, name), ...rest], "plain vs-steps ec-route"));
}
export function natureTag(R) {
  return R && R.nature ? el("span", "tag muted", NATURES[R.nature]) : null;
}
