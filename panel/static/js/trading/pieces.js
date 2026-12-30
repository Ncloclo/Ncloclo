// Panneau TrendGuard, « Trading manuel » : les petites pièces de la page (champ
// et son étiquette, choix unique, volet qui s'ouvre sous un bouton, faits en deux
// colonnes). Rien ici ne connaît la bourse fictive.

import { button, el, icon } from "../core.js";

let fields = 0;
export function field(text, input, ...more) {            // une étiquette reliée à son champ
  const box = el("div", "tr-field"), lab = el("label", "tool-label", text);
  input.id = input.id || `tr-f${fields += 1}`;
  lab.htmlFor = input.id;
  box.append(lab, input, ...more);
  return box;
}
export function entry(placeholder = "", mode = "decimal") {
  const input = el("input", "ac-sum");
  input.type = "text";
  input.inputMode = mode;
  input.autocomplete = "off";
  input.placeholder = placeholder;
  return input;
}
export function pick(items, value, onPick) {             // une liste déroulante : [[clé, texte], …]
  const s = el("select");
  items.forEach(([key, text]) => { const o = el("option", "", text); o.value = key; s.append(o); });
  s.value = value;
  s.addEventListener("change", () => onPick(s.value));
  return s;
}
// Un choix unique en boutons : [[clé, texte, info-bulle], …] ; `.choose(clé)`
// l'accorde à un choix fait ailleurs.
export function choice(label, items, value, onPick, cls = "") {
  const seg = el("div", "seg " + cls);
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", label);
  seg.choose = (key) => seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.pick === String(key))));
  items.forEach(([key, text, title]) => {
    const b = button(text, "", () => { seg.choose(key); onPick(key); });
    b.dataset.pick = key;
    if (title) b.title = title;
    seg.append(b);
  });
  seg.choose(value);
  return seg;
}
export function iconButton(name, title, onClick, cls = "") {
  const b = el("button", "icon-btn small " + cls);
  b.type = "button";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.append(icon(name));
  b.addEventListener("click", onClick);
  return b;
}
export function check(text, on, onChange) {
  const lab = el("label", "tr-check"), box = el("input");
  box.type = "checkbox";
  box.checked = on;
  box.addEventListener("change", () => onChange(box.checked));
  lab.append(box, el("span", "", text));
  lab.box = box;
  return lab;
}

// Un volet sous son bouton. `fill(boîte)` le remplit à chaque ouverture. Un clic
// ailleurs ou Échap le referme.
const opened = new Set();
document.addEventListener("click", (e) => {
  const path = e.composedPath();                         // la ligne cliquée a pu disparaître entre-temps
  opened.forEach((d) => { if (!path.includes(d.root)) d.close(); });
});
export function drop(face, fill, cls = "") {
  const root = el("div", "tr-drop"), box = el("div", "tr-drop-box " + cls), d = { root, box, button: face };
  box.hidden = true;
  face.setAttribute("aria-expanded", "false");
  d.close = () => { box.hidden = true; face.setAttribute("aria-expanded", "false"); opened.delete(d); };
  d.open = () => {
    box.hidden = false;
    face.setAttribute("aria-expanded", "true");
    opened.add(d);
    fill(box, d);
    const first = box.querySelector("input, button, select");
    if (first) first.focus({ preventScroll: true });
  };
  face.addEventListener("click", () => (box.hidden ? d.open() : d.close()));
  root.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || box.hidden) return;
    e.stopPropagation();
    d.close();
    face.focus();
  });
  root.append(face, box);
  return d;
}

export function facts(rows, cls = "dl") {                // [libellé, valeur, classe], les vides en moins
  const dl = el("dl", cls);
  rows.filter(Boolean).forEach(([name, value, tone]) => {
    const dd = el("dd", tone || "");
    dd.append(value);
    dl.append(el("dt", "", name), dd);
  });
  return dl;
}
export function figure(label, value, sub = "", cls = "") {      // un chiffre et ce qu'il est
  const box = el("div", "tr-fig"), main = el("strong", "num " + cls);
  main.append(value);
  box.append(el("span", "label", label), main);
  if (sub) box.append(el("span", "sub", sub));
  return box;
}
