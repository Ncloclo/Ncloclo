// Panneau TrendGuard : chercher une valeur parmi toutes, d'après son nom, son
// symbole ou son pays (tableau de bord, graphiques). Une ligne par valeur
// trouvée : sa section, son cours, sa variation et ce que la règle en ferait.

import { el, fpct, fpx, icon, verbatim } from "./core.js";
import { named, precise, readValues, ruleTag, search, sectionOf, tone } from "./valeurs.js";

const FOUND = 8;                           // valeurs proposées, au plus

function hit(r, onPick) {
  const li = el("li"), b = el("button", "found-row"), name = el("span", "v-name"), price = el("span", "num");
  b.type = "button";
  name.append(named(r), verbatim("span", "sub", precise(r)));
  price.append(fpx(r.close) + " ", el("span", "sub unit", r.unit));
  b.append(icon(sectionOf(r.section).icon), name, price, el("span", "num " + tone(r.d1), fpct(r.d1)), ruleTag(r));
  b.addEventListener("click", () => onPick(r));
  li.append(b);
  return li;
}
// `input` : le champ ; `found` : la liste à remplir ; `keep` : les valeurs que
// l'on peut choisir ici.
export function finder(input, found, onPick, keep = () => true) {
  let asked = 0;
  const close = () => { found.hidden = true; found.replaceChildren(); };
  async function look() {
    const mine = asked += 1, q = input.value;
    if (!q.trim()) { close(); return; }
    const d = await readValues();
    if (mine !== asked) return;            // une lettre de plus a été tapée pendant la lecture
    const rows = search(d.rows.filter(keep), q);
    found.replaceChildren(...(rows.length ? rows.slice(0, FOUND).map((r) => hit(r, onPick)) : [el("li", "empty", "Aucune valeur ne correspond.")]));
    if (rows.length > FOUND) {
      const more = el("li"), a = el("a", "link", `${rows.length} valeurs trouvées : les chercher dans la liste complète`);
      a.href = "#values";
      more.append(a);
      found.append(more);
    }
    found.hidden = false;
  }
  input.addEventListener("input", () => look().catch(() => { /* réseau : la prochaine lettre réessaie */ }));
  return () => { asked += 1; input.value = ""; close(); };        // vider et refermer
}
