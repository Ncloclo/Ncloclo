// Panneau TrendGuard, page « Toutes les valeurs » : cryptos, devises, matières
// premières, indices, actions et obligations dans une seule liste, avec les
// mêmes informations, les mêmes filtres et le même tri (liste.js).

import { $, card, el, fdate, nf } from "../core.js";
import { browser } from "../liste.js";
import { register } from "../navigation.js";
import { money } from "../somme.js";
import { mixed, names, readValues } from "../valeurs.js";
import { kpis, tell, UNREAD } from "./marches.js";

const figures = kpis([["followed", "Valeurs suivies"], ["rising", "En hausse"], ["signals", "Achats possibles"], ["near", "Proches d'un achat"], ["held", "Détenues, en fictif"], ["least", "Somme minimale"]]);
const list = browser({ name: "values", label: "Rechercher parmi toutes les valeurs", placeholder: "Rechercher (bitcoin, or, yen, Toyota…)", view: "list", mixed: true });

(function build() {
  const sec = el("section", "page market-page"), missing = el("p", "sub v-missing");
  sec.id = "page-values";
  sec.dataset.title = "Toutes les valeurs";
  const head = card("Toutes les valeurs, au même titre",
    el("p", "hint", "Six sections, une seule liste : chaque valeur a son cours, ses variations, sa tendance, ce que la règle du bot en ferait et la somme qu'elle demande. Touchez-en une pour son graphique et sa fiche."), figures);
  head.querySelector(".card-head").append(el("span", "sub market-sub"));
  sec.append(head, list.root, missing);
  $("#pages").append(sec);
})();

register("values", async () => {
  const d = await readValues(), sum = (key) => d.sections.reduce((n, s) => n + s[key], 0), signals = mixed(d.sections.map((s) => s.signals));
  const near = d.sections.flatMap((s) => s.near).sort((a, b) => a.missing - b.missing), opened = d.sections.filter((s) => s.on), entry = opened.map((s) => s.entry);
  tell(figures, "followed", nf(0).format(d.rows.length), `${sum("usable")} achetables`);
  tell(figures, "rising", String(sum("rising")), `${sum("falling")} en baisse`, sum("rising") > sum("falling") ? "up" : "");
  tell(figures, "signals", String(signals.length), signals.length ? names(signals) : "aucun aujourd'hui", signals.length ? "up" : "");
  tell(figures, "near", String(sum("near_count")), near.length ? names(near) : "à moins de 3 % : aucune");
  tell(figures, "held", String(d.stake.length), "par vos sections");
  // Une poche égale par section ouverte : la plus exigeante fixe leur taille.
  tell(figures, "least", entry.length && !entry.includes(null) ? money(Math.max(...entry) * entry.length) : "—", `un achat possible dans ${opened.length} section${opened.length > 1 ? "s" : ""}`);
  $("#page-values .market-sub").textContent = d.day ? `clôtures du ${fdate(d.day)}` : "pas encore lues";
  $("#page-values .v-missing").textContent = d.missing.length ? `Pas encore lues : ${d.missing.join(", ")}.` : "";
  list.update(d.rows, d.error ? `Lecture ratée : ${d.error}.` : UNREAD);
}, 60);

// Ouvrir la page sur un filtre : « Achats possibles » du tableau de bord.
export function showValues(filter) {
  location.hash = "#values";
  if (filter) list.filter(filter);
}
