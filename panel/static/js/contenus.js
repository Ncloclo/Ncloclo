// Panneau TrendGuard, carte « Vos contenus » de l'Atelier (panel/atelier.py) :
// les fichiers, textes et leçons que vous avez donnés au bot, triés par
// nature, chacun avec son parcours entre les agents de l'École (ecole.js) et
// son étude (etudes.js) ; puis, à part, ce que le bot a appris seul.

import { $, $$, api, button, card, el, ftime, lang, nf, segGroup, toast, verbatim } from "./core.js";
import { natureTag, routeOf } from "./ecole.js";
import { ICON, studyButton } from "./etudes.js";
import { fold, link } from "./formes.js";

const STATE = { "lu": "up", "en attente": "watch", "lecture en cours": "watch", "à relire": "warn", "erreur": "down", "vide": "warn" };
const GROUPS = [["technique", "Techniques de trading"], ["cours", "Cours à apprendre"], ["consignes", "Consignes de construction"],
  ["actualite", "Actualités"], ["donnees", "Tableaux de données"], ["autre", "Autres sujets"], ["inconnu", "Pas encore identifiés"], ["lecon", "Leçons"]];
const STUDIED = ["technique", "cours", ""];      // ce qui peut dire des règles de trading (les treize agents d'etudes.js)
const STEP = 24;                           // contenus montrés d'un coup
const view = { group: "", query: "", limit: STEP };
let V = null, send = null, seen = "";      // vue du serveur ; envoi d'une demande ; dernière vue dessinée

export const size = (b) => (b >= 1e9 ? nf(1).format(b / 1e9) + " Go" : b >= 1e6 ? nf(1).format(b / 1e6) + " Mo" : nf(0).format(Math.max(1, b / 1e3)) + " ko");
const routeFor = (e) => (V.routes || {})[e.id];
const groupOf = (e) => (e.kind === "lecon" ? "lecon" : (routeFor(e) || {}).nature || "inconnu");

export function contentsCard() {
  const input = el("input", "at-name"), more = button("Afficher plus", "btn ghost value-more", () => { view.limit += STEP; draw(); });
  input.type = "search";
  input.placeholder = "Chercher un contenu par son nom";
  input.setAttribute("aria-label", "Chercher un contenu par son nom");
  input.addEventListener("input", () => { Object.assign(view, { query: input.value.trim().toLowerCase(), limit: STEP }); draw(); });
  const c = card("Vos contenus",
    el("p", "sub", "Chaque contenu passe par cinq agents : identification, analyse, contrôle, validation, conseil. Une technique de trading part à l'étude ; un cours est contrôlé puis exercé ; des consignes sont comparées à ce que le bot fait déjà."),
    el("p", "sub at-sum"), el("div", "toolbar at-filters"), input, el("ul", "plain at-list"), more, el("div", "at-learnt"));
  c.id = "at-lib";
  return c;
}

function textOf(e) {                                     // le texte retenu, lu à l'ouverture du volet
  const d = fold(`${e.id}:text`, "Voir le texte retenu");
  d.addEventListener("toggle", async () => {
    if (!d.open || $("pre", d)) return;
    try {
      const r = await api("/api/atelier/text?id=" + e.id);
      if (!$("pre", d)) d.append(verbatim("pre", "at-text", r.text + (r.truncated ? `\n…(${nf(0).format(r.chars)} caractères en tout)` : "")));
    } catch (x) { toast(x.message, "err"); }
  });
  return d;
}
function item(e, yours) {
  const li = el("li", "at-item"), top = el("div", "at-item-top"), tags = el("div", "vs-tags"), R = routeFor(e);
  const acts = el("div", "at-acts"), route = routeOf(e, R, send);
  const study = yours && STUDIED.includes(R ? R.nature : "") ? studyButton(e, V.studies, send) : null;
  tags.append(...[natureTag(R), el("span", "tag " + (STATE[e.status] || ""), e.status)].filter(Boolean));
  top.append(verbatim("strong", "", `${ICON[e.kind] || "📄"} ${e.name}`), tags);
  li.append(top, el("p", "sub", [V.library.kinds[e.kind] || e.kind, e.size ? size(e.size) : null, ftime(e.added),
    e.passages ? `${e.passages} passage(s)` : null].filter(Boolean).join(" · ")));
  if (e.note) li.append(el("p", "sub", "Note : " + e.note));
  if (e.how) li.append(el("p", "sub", "Lu : " + e.how));
  if (e.url) li.append(link(e.url, e.url));
  if (e.error) li.append(el("p", "sub down", e.error));
  if (route) li.append(route);
  if (e.status === "lu") acts.append(textOf(e));
  if (study) acts.append(study);
  if (["à relire", "erreur", "vide"].includes(e.status)) acts.append(button("Relire", "btn small ghost", () => send("/api/atelier/retry", { id: e.id })));
  acts.append(button("Retirer", "btn small ghost", () => { if (confirm(`Retirer « ${e.name} » de la bibliothèque ?`)) send("/api/atelier/remove", { id: e.id }); }));
  li.append(acts);
  return li;
}
function filters(items) {                                // un bouton par nature présente, avec son nombre
  const counts = {};
  items.forEach((e) => { counts[groupOf(e)] = (counts[groupOf(e)] || 0) + 1; });
  if (view.group && !counts[view.group]) view.group = "";
  const group = segGroup("Afficher", [["", "Tous"], ...GROUPS.filter(([g]) => counts[g])], "nature", view.group);
  $$("button", group).forEach((b) => {
    b.append(el("span", "n", String(b.dataset.nature ? counts[b.dataset.nature] : items.length)));
    b.addEventListener("click", () => { Object.assign(view, { group: b.dataset.nature, limit: STEP }); draw(); });
  });
  return group;
}

function draw() {
  const box = $("#at-lib"), L = V.library, s = L.summary;
  const found = L.items.filter((e) => (!view.group || groupOf(e) === view.group) && (!view.query || e.name.toLowerCase().includes(view.query)));
  $(".at-sum", box).textContent = !s.count ? "Bibliothèque vide : chargez un premier fichier."
    : `${s.yours} contenu(s) de vous, ${s.count - s.yours} appris par le bot · ${size(s.bytes)} · ${s.passages} passage(s) retenu(s)`;
  $(".at-filters", box).replaceChildren(...(L.items.length ? [filters(L.items)] : []));
  $(".at-name", box).hidden = L.items.length <= STEP;
  $(".at-list", box).replaceChildren(...found.slice(0, view.limit).map((e) => item(e, true)));
  $(".value-more", box).hidden = found.length <= view.limit;
  const learnt = el("ul", "plain at-list");
  learnt.append(...L.learnt.map((e) => item(e, false)));
  $(".at-learnt", box).replaceChildren(...(L.learnt.length ? [fold("at:learnt", "Ce que le bot a appris seul",
    el("p", "sub", "Ses synthèses, ses cours, ses trouvailles du web et de YouTube, les avis des IA : les plus récents. À vérifier ; rien de cela ne change la règle de trading."),
    learnt)] : []));
}
export function renderContents(state, post) {            // en démonstration : pas de bibliothèque
  const box = $("#at-lib"), now = lang() + JSON.stringify([state.library, state.routes, state.studies && state.studies.busy]);
  box.hidden = !state.library;
  [V, send] = [state, post];
  if (!state.library || now === seen) return;            // rien de neuf : la lecture n'est pas dérangée
  seen = now;
  draw();
}
