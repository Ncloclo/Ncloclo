// Panneau TrendGuard : les petites formes que partagent plusieurs pages (Atelier,
// comptes, trading manuel) : un volet qui reste ouvert d'un rafraîchissement à
// l'autre, une étiquette, les mots d'une source, une liste, un tableau, un bouton
// qui demande confirmation.

import { button, el, verbatim } from "./core.js";

const OPENED = new Set();                  // volets ouverts, par leur clé

export function fold(key, title, ...children) {
  const d = el("details", "vs-fold");
  d.open = OPENED.has(key);
  d.addEventListener("toggle", () => { if (d.open) OPENED.add(key); else OPENED.delete(key); });
  d.append(el("summary", "", title), ...children);
  return d;
}
export function tagged(cls, icon, text) {
  const t = el("span", "tag " + cls);
  t.append(icon + " ", el("span", "", text));
  return t;
}
export const said = (text, cls = "vs-proof") => verbatim("p", cls, text);     // mots de la source : jamais traduits
export function list(items, make, cls = "plain vs-rules") {
  const ul = el("ul", cls);
  ul.append(...items.map((x) => { const li = el("li"); li.append(...make(x)); return li; }));
  return ul;
}
export function grid(head, lines) {                      // lines : [[première cellule, autres…], …]
  const wrap = el("div", "table-wrap"), t = el("table", "vs-table"), thead = el("thead"), tr = el("tr"), body = el("tbody");
  head.forEach((h) => { const th = el("th", "", h); th.scope = "col"; tr.append(th); });
  thead.append(tr);
  lines.forEach((cells) => {
    const row = el("tr");
    cells.forEach((c) => { const td = el("td"); td.append(c); row.append(td); });
    body.append(row);
  });
  t.append(thead, body);
  wrap.append(t);
  return wrap;
}
// Un bouton dont le geste ne se défait pas : le premier clic demande confirmation, le second agit.
const SURE_MS = 6000;
export function sure(text, cls, question, run) {
  let timer = 0;
  const calm = () => { clearTimeout(timer); timer = 0; b.textContent = text; b.classList.remove("asking"); };
  const b = button(text, cls, () => {
    if (timer) { calm(); run(b); return; }
    b.textContent = question;
    b.classList.add("asking");
    timer = setTimeout(calm, SURE_MS);
  });
  return b;
}
export function link(url, text = "↗") {                  // une adresse d'Internet, dans un autre onglet
  const a = verbatim("a", "", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
