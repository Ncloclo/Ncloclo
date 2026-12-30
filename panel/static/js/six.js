// Panneau TrendGuard, tableau de bord : les six sections côte à côte, avec les
// mêmes lignes pour chacune (valeurs suivies, en hausse et en baisse, achats
// possibles ou valeur la plus proche, meilleure et pire séance, votre poche), la
// recherche parmi toutes les valeurs, et ce que le bot pense de chaque section.

import { $, el, fpct, fusd, icon, tone } from "./core.js";
import { openValue } from "./detail.js";
import { finder } from "./recherche.js";
import { named, names, NOT_YET, SECTIONS, sectionOf } from "./valeurs.js";

const raw = (text) => document.createTextNode(text);
const closed = (s) => s.id === "crypto" && !s.open;      // le bitcoin sous sa moyenne ferme les achats de cryptos

// ---------- Une carte par section ----------
const CARDS = new Map(SECTIONS.map((s) => {
  const box = el("a", "six-card"), head = el("span", "six-head"), bar = el("span", "updown");
  box.href = "#" + s.tab;
  box.dataset.section = s.id;
  head.append(icon(s.icon), el("strong", "", s.name), el("span", "sub six-count"));
  bar.setAttribute("aria-hidden", "true");
  bar.append(el("i", "up"), el("i", "down"));
  box.append(head, bar, el("span", "six-moves"), el("span", "six-signal"), el("span", "sub six-day"), el("span", "six-pocket"));
  return [s.id, box];
}));
$("#d-six").append(...CARDS.values());

function drawCard(s) {
  const box = CARDS.get(s.id), put = (cls, ...nodes) => box.querySelector(cls).replaceChildren(...nodes);
  const [rising, falling] = box.querySelectorAll(".updown i");
  rising.style.flexGrow = s.rising;
  falling.style.flexGrow = s.falling;
  box.querySelector(".updown").hidden = !s.followed;
  put(".six-count", s.followed ? `${s.followed} suivies` : NOT_YET);
  put(".six-moves", ...(s.followed ? [el("span", "up", `▲ ${s.rising} en hausse`), raw(" "), el("span", "down", `▼ ${s.falling} en baisse`)] : []));
  const signal = box.querySelector(".six-signal"), near = s.near[0];
  signal.className = "six-signal " + (s.signals.length ? "up" : s.followed && closed(s) ? "warn" : "");
  if (!s.followed) put(".six-signal", el("span", "", "Première lecture dans le quart d'heure"));
  else if (closed(s)) put(".six-signal", el("span", "", "Achats fermés : bitcoin sous sa moyenne"));
  else if (s.signals.length) put(".six-signal", el("span", "", s.signals.length > 1 ? `${s.signals.length} achats possibles :` : "1 achat possible :"), raw(" "), ...names(s.signals));
  else if (near) put(".six-signal", el("span", "", "Proche d'un achat :"), raw(" "), named(near, "span"), raw(" "), el("span", "", `à ${fpct(near.missing, 1)}`));
  else put(".six-signal", el("span", "", "Aucun achat en vue"));
  const day = [["▲", s.best], ["▼", s.worst]].filter(([, r]) => r);
  put(".six-day", ...day.flatMap(([sign, r], k) => [raw((k ? " · " : "") + sign + " "), named(r, "span"), raw(` ${fpct(r.pct, 1)}`)]));
  const p = s.pocket, pocket = box.querySelector(".six-pocket");
  box.classList.toggle("off", !s.on);
  if (!s.on) pocket.textContent = "Section fermée";
  else if (p) pocket.replaceChildren(el("span", "", "Votre poche :"), raw(" "), el("strong", "num " + tone(p.return_pct, 1), `${fusd(p.equity)} (${fpct(p.return_pct, 1)})`));
  else pocket.textContent = "Votre poche s'ouvre à la prochaine lecture";
}
export function drawSix(o) {
  o.sections.forEach(drawCard);
}

// ---------- Ce que pense le bot, section par section ----------
const SAID = 6;                                          // valeurs nommées dans une phrase, au plus
const ended = (list) => [...names(list, SAID), ...(list.length > SAID ? [] : [raw(".")])];
export function thought(s, held) {
  const li = el("li"), mine = held.filter((p) => p.section === s.id), near = s.near[0];
  li.append(icon(sectionOf(s.id).icon), el("strong", "", s.name), raw(" "));
  if (s.followed) li.append(el("span", "", `${s.rising} en hausse, ${s.falling} en baisse.`), raw(" "));
  if (!s.followed) li.append(el("span", "", "Pas encore de lecture."));
  else if (closed(s)) li.append(el("span", "", "Achats fermés tant que le bitcoin est sous sa moyenne de 150 jours."));
  else if (s.signals.length) li.append(el("span", "", "La règle achète :"), raw(" "), ...ended(s.signals));
  else if (near) li.append(el("span", "", "La plus proche d'un achat :"), raw(" "), named(near, "span"), raw(", "), el("span", "", `à ${fpct(near.missing, 1)} de son niveau d'achat.`));
  else li.append(el("span", "", "Aucune valeur à moins de 3 % d'un achat."));
  if (mine.length) li.append(raw(" "), el("span", "", "Votre poche tient :"), raw(" "), ...ended(mine));
  return li;
}

finder($("#d-search"), $("#d-found"), openValue);
