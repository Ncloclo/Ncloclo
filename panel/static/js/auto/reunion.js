// Panneau TrendGuard, « Trading auto » : le compte rendu d'une réunion. Qui a dit
// quoi, ce qui a été acheté, refusé, vendu, et pourquoi. Le jour le plus récent
// d'abord ; un choix montre les précédents.

import { card, el, fpct, fpx, ftime, nf, verbatim } from "../core.js";
import { many, sum } from "../trading/mots.js";
import { pick } from "../trading/pieces.js";
import { short } from "../valeurs.js";
import { adviser, evening, LEFT, objection, refusal, SECTIONS, STATUS, TROUBLE, VIEW } from "./mots.js";

let ui = null, shown = "";
export function start(host) {
  ui = { which: el("div", "au-which"), body: el("div", "au-minutes") };
  const c = card("Compte rendu", ui.body);
  c.querySelector(".card-head").append(ui.which);
  c.classList.add("au-report");
  host.append(c);
}

function line(who, ...said) {                            // un agent, et ce qu'il a dit
  const li = el("li", "au-line"), text = el("p", "au-said");
  text.append(...said.map((x) => (typeof x === "string" ? el("span", "", x) : x)));
  li.append(el("strong", "au-who", who), text);
  return li;
}
function watcher(m) {
  const read = m.sections.filter((s) => s.values), days = [...new Set(read.map((s) => s.day))].sort();
  const missing = m.sections.filter((s) => s.trouble === "donnees" || s.trouble === "vieux");
  const said = [read.length ? `${many(read.reduce((n, s) => n + s.values, 0), "valeur")} lues, clôtures du ${evening(days[days.length - 1])}.` : "Aucune clôture lue."];
  missing.forEach((s) => said.push(el("span", "warn", ` ${SECTIONS[s.section]} : ${TROUBLE[s.trouble]}.`)));
  return line("Veilleur des cours", ...said);
}
function specialist(s, names) {
  const who = `Spécialiste : ${SECTIONS[s.section]}`;
  if (s.status === "ecart") return line(who, el("span", "muted", "À l'écart : aucune technique ne gagne ici."));
  const said = [el("span", "sub", names[s.section] || STATUS[s.status][1]), " "], blind = s.trouble === "donnees" || s.trouble === "vieux";
  if (blind) said.push("En attente de ses cours.");
  else said.push(s.ideas ? (s.ideas > 1 ? `${s.ideas} achats proposés.` : "1 achat proposé.") : "Rien à acheter.", " ", s.sold ? (s.sold > 1 ? `${s.sold} ventes.` : "1 vente.") : "Aucune vente.");
  if (s.trouble && !blind) said.push(" ", el("span", "warn", TROUBLE[s.trouble]));
  return line(who, ...said);
}

function opinion(i, o) {
  const [cls, text] = VIEW[o.view] || VIEW.sans_avis, chip = el("li", "au-opinion"), critic = o.by === "contradicteur";
  chip.append(el("strong", "", adviser(o.by)), el("span", "tag " + cls, critic && o.view === "pour" ? "rien à redire" : text));
  if (o.sure && !critic) chip.append(el("span", "sub", `sûr à ${nf(0).format(o.sure)} %`));
  const why = critic ? objection(i, o.why) : o.why;
  if (why) chip.append(critic ? el("span", "au-why", why) : verbatim("span", "au-why", why));      // les mots d'une IA : cités tels quels
  return chip;
}
function idea(i) {
  const box = el("article", "au-idea " + (i.id ? "yes" : "no")), head = el("header"), risk = (i.stop / i.close - 1) * 100;
  head.append(verbatim("strong", "", short(i)), el("span", "sub", SECTIONS[i.section]), el("span", "num", fpx(i.close)), el("span", "sub num", `stop ${fpx(i.stop)} (${fpct(risk, 1)})`));
  const views = el("ul", "au-opinions");
  views.append(...i.opinions.map((o) => opinion(i, o)));
  const end = el("p", "au-decision");
  if (i.id) end.append(el("span", "tag up", "Acheté"), " ", el("span", "", `${sum(Math.round(i.amount))}.`), i.waits ? el("span", "sub", " À l'ouverture de sa place.") : "");
  else end.append(el("span", "tag muted", "Refusé"), " ", el("span", "", refusal(i)));
  if (i.halved.length) end.append(el("span", "warn", ` Somme réduite de moitié : ${i.halved.map(adviser).join(", ")} parle contre, et sa voix compte.`));
  box.append(head, views, end);
  return box;
}
function sale(r) {
  const how = r.trouble ? "à vendre dès que son cours se lira" : r.waits ? "vendue à l'ouverture de sa place" : "vendue";
  return line("Exécutant", verbatim("strong", "", short(r)), " ", el("span", "", how), " (", el("span", "", LEFT[r.why] || r.why), ").");
}

export function show(v, names) {
  if (!v.meetings.length) {
    ui.which.replaceChildren();
    ui.body.replaceChildren(el("p", "hint", v.on ? "L'équipe se réunit une fois par jour, peu après minuit UTC : le premier compte rendu s'écrira ici." : "Mettez l'équipe en service : sa première réunion aura lieu dans la minute."));
    return;
  }
  const m = v.meetings.find((x) => x.day === shown) || v.meetings[0];
  if (!ui.pick || ui.pick.dataset.days !== v.meetings.map((x) => x.day).join()) {
    ui.pick = pick(v.meetings.map((x) => [x.day, evening(x.day)]), m.day, (d) => { shown = d; show(v, names); });
    ui.pick.dataset.days = v.meetings.map((x) => x.day).join();
    ui.pick.setAttribute("aria-label", "Réunion du");
    ui.which.replaceChildren(ui.pick);
  }
  ui.pick.value = m.day;
  const talk = el("ul", "au-talk"), ideas = el("div", "au-ideas");
  talk.append(watcher(m), ...m.sections.map((s) => specialist(s, names)), ...m.sold.map(sale));
  ideas.append(...m.ideas.map(idea));
  const last = el("ul", "au-talk"), heard = m.voices.length ? `Voix comptée : ${m.voices.map(adviser).join(", ")}.` : "Aucune voix ne compte encore : il faut d'abord faire ses preuves.";
  last.append(line("Gestionnaire du risque", m.frozen ? "Perte du jour trop forte : aucun achat avant demain." : !m.ideas.length ? "Rien à décider ce soir." : `Ordres posés : ${m.ideas.filter((i) => i.id).length} sur ${m.ideas.length}.`),
    line("Auditeur", m.graded ? (m.graded > 1 ? `${m.graded} avis notés.` : "1 avis noté.") : "Aucun avis à noter ce soir.", " ", heard));
  ui.body.replaceChildren(el("p", "sub", `Réunion du ${ftime(m.at)}`), talk, m.ideas.length ? ideas : el("p", "hint", "Aucun achat proposé ce jour-là : attendre fait partie du métier."), last);
}
