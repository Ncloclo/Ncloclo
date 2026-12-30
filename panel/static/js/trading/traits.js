// Panneau TrendGuard, « Trading manuel » : les dessins posés sur un graphique
// (lignes, rayon, canal, rectangle, Fibonacci, texte). Ils sont tracés par la
// bibliothèque elle-même, au-dessus des bougies (une « primitive » de série), et
// gardés par le serveur (trendguard/reperes.py), valeur par valeur.

import { cssVar, fpct, fpx, nf } from "../core.js";
import { Place } from "./place.js";

// Outils : points à poser, icône, et ce qu'ils font.
export const TOOLS = [
  { id: "tendance", points: 2, icon: "i-line", name: "Ligne de tendance" },
  { id: "rayon", points: 2, icon: "i-ray", name: "Rayon : une ligne prolongée" },
  { id: "horizontale", points: 1, icon: "i-hline", name: "Ligne horizontale : support ou résistance" },
  { id: "verticale", points: 1, icon: "i-vline", name: "Ligne verticale : une date" },
  { id: "canal", points: 3, icon: "i-channel", name: "Canal : deux lignes parallèles" },
  { id: "rectangle", points: 2, icon: "i-rect", name: "Rectangle : une zone" },
  { id: "fibonacci", points: 2, icon: "i-fib", name: "Retracements de Fibonacci" },
  { id: "texte", points: 1, icon: "i-text", name: "Texte" },
];
export const INKS = [["accent", "Bleu"], ["up", "Vert"], ["down", "Rouge"], ["gold", "Or"], ["violet", "Violet"], ["grey", "Gris"]];
const VARS = { accent: "--accent", up: "--up", down: "--down", gold: "--s4", violet: "--s6", grey: "--muted" };
export const ink = (name) => cssVar(VARS[name] || VARS.accent);
const FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
const FAR = 20000;                                       // un rayon sort toujours de l'écran

// ---------- La forme d'un dessin ----------
// Lignes [x1, y1, x2, y2], surface, mots [x, y, texte], poignées [x, y]. null :
// il ne se place pas encore (graphique vide).
function shape(d, place, size) {
  const at = d.points.map(([t, p]) => [place.x(t), place.y(p)]);
  if (!at.length || at.some(([x, y]) => x == null || y == null)) return null;
  const out = { lines: [], area: null, words: [], grips: at }, [a, b, c] = at, { width: W, height: H } = size;
  if (d.tool === "horizontale") {
    out.lines.push([0, a[1], W, a[1]]);
    if (d.text) out.words.push([8, a[1] - 6, d.text]);
  } else if (d.tool === "verticale") {
    out.lines.push([a[0], 0, a[0], H]);
    if (d.text) out.words.push([a[0] + 6, H - 10, d.text]);
  } else if (d.tool === "texte") {
    out.words.push([a[0], a[1], d.text || "…"]);
  } else if (!b) {
    return out;                                          // le premier point seulement : pas encore de forme
  } else if (d.tool === "tendance" || d.tool === "rayon") {
    const long = d.tool === "rayon" ? FAR / (Math.hypot(b[0] - a[0], b[1] - a[1]) || 1) : 1;
    out.lines.push([a[0], a[1], a[0] + (b[0] - a[0]) * long, a[1] + (b[1] - a[1]) * long]);
    if (d.text) out.words.push([Math.min(a[0], b[0]) + 6, (a[0] < b[0] ? a : b)[1] - 8, d.text]);
  } else if (d.tool === "rectangle") {
    const [x1, x2] = [Math.min(a[0], b[0]), Math.max(a[0], b[0])], [y1, y2] = [Math.min(a[1], b[1]), Math.max(a[1], b[1])];
    out.lines.push([x1, y1, x2, y1], [x2, y1, x2, y2], [x2, y2, x1, y2], [x1, y2, x1, y1]);
    out.area = [[x1, y1], [x2, y1], [x2, y2], [x1, y2]];
    if (d.text) out.words.push([x1 + 6, y1 + 14, d.text]);
  } else if (d.tool === "canal") {
    const slope = (b[1] - a[1]) / ((b[0] - a[0]) || 1), gap = c ? c[1] - (a[1] + slope * (c[0] - a[0])) : 0;
    out.lines.push([a[0], a[1], b[0], b[1]]);
    if (c) {
      out.lines.push([a[0], a[1] + gap, b[0], b[1] + gap]);
      out.area = [a, b, [b[0], b[1] + gap], [a[0], a[1] + gap]];
    }
    if (d.text) out.words.push([Math.min(a[0], b[0]) + 6, (a[0] < b[0] ? a : b)[1] - 8, d.text]);
  } else if (d.tool === "fibonacci") {
    const [from, to] = [d.points[0][1], d.points[1][1]], left = Math.min(a[0], b[0]), right = Math.max(a[0], b[0], left + 160);
    out.lines.push([a[0], a[1], b[0], b[1]]);
    FIB.forEach((r) => {                                 // 0 % à la fin du mouvement, 100 % à son départ
      const price = to + (from - to) * r, y = place.y(price);
      if (y == null) return;
      out.lines.push([left, y, right, y]);
      out.words.push([right + 6, y + 4, `${nf(1).format(r * 100)} % · ${fpx(price)}`]);
    });
    const [top, low] = [Math.min(a[1], b[1]), Math.max(a[1], b[1])];
    out.area = [[left, top], [right, top], [right, low], [left, low]];
  }
  return out;
}
const toLine = (x, y, [x1, y1, x2, y2]) => {             // distance d'un point à un segment
  const dx = x2 - x1, dy = y2 - y1, k = Math.max(0, Math.min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(x - x1 - k * dx, y - y1 - k * dy);
};
export function wash(color, alpha) {                     // la même teinte, transparente
  const m = /^#([0-9a-f]{6})$/i.exec(color);
  return m ? color + Math.round(alpha * 255).toString(16).padStart(2, "0") : color;
}

// ---------- Les dessins d'un graphique ----------
export class Drawings {
  constructor(view) {
    this.place = new Place(view);
    this.rows = [];                                      // dessins gardés
    this.draft = null;                                   // celui que l'on est en train de poser
    this.rule = null;                                    // la règle : [[heure, cours], [heure, cours]]
    this.chosen = -1;                                    // rang du dessin choisi
    this.shown = true;
    this.size = { width: 0, height: 0 };
    this.panes = [{ zOrder: () => "top", renderer: () => ({ draw: (target) => target.useMediaCoordinateSpace((s) => this.paint(s.context, s.mediaSize)) }) }];
  }
  // Interface de la bibliothèque (ISeriesPrimitive).
  attached({ requestUpdate }) { this.ask = requestUpdate; }
  detached() { this.ask = null; }
  updateAllViews() { /* tout se calcule au moment de peindre */ }
  paneViews() { return this.panes; }
  priceAxisViews() {                                     // le cours d'une ligne horizontale, sur l'échelle
    return this.shown ? this.rows.filter((d) => d.tool === "horizontale").map((d) => ({
      coordinate: () => this.place.y(d.points[0][1]) ?? -100, text: () => fpx(d.points[0][1]), textColor: () => "#fff", backColor: () => ink(d.color), visible: () => true })) : [];
  }
  redraw() { if (this.ask) this.ask(); }
  set(rows) {
    this.rows = rows;
    if (this.chosen >= rows.length) this.chosen = -1;
    this.redraw();
  }

  paint(g, size) {
    this.size = size;
    if (!this.shown) return;
    g.save();
    g.lineJoin = "round";
    [...this.rows, ...(this.draft ? [this.draft] : [])].forEach((d, k) => this.one(g, d, k === this.chosen || d === this.draft));
    if (this.rule) this.ruler(g);
    g.restore();
  }
  one(g, d, chosen) {
    const s = shape(d, this.place, this.size), color = ink(d.color);
    if (!s) return;
    if (s.area) {
      g.fillStyle = wash(color, 0.1);
      g.beginPath();
      s.area.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
      g.closePath();
      g.fill();
    }
    g.strokeStyle = color;
    g.lineWidth = chosen ? 2.5 : 1.5;
    s.lines.forEach(([x1, y1, x2, y2], i) => {
      g.setLineDash(d.tool === "fibonacci" && !i ? [4, 4] : []);
      g.beginPath();
      g.moveTo(x1, y1);
      g.lineTo(x2, y2);
      g.stroke();
    });
    g.setLineDash([]);
    g.font = `${d.tool === "texte" ? 14 : 12}px ${cssVar("--sans")}`;
    g.textBaseline = "alphabetic";
    g.fillStyle = color;
    d.boxes = s.words.map(([x, y, text]) => {
      g.fillText(text, x, y);
      return [x - 4, y - 14, g.measureText(text).width + 8, 20];
    });
    if (!chosen) return;
    g.fillStyle = cssVar("--surface");
    g.lineWidth = 2;
    s.grips.forEach(([x, y]) => { g.beginPath(); g.arc(x, y, 5, 0, 2 * Math.PI); g.fill(); g.stroke(); });
  }
  // La règle : la zone mesurée, sa variation au milieu. Le détail (bougies,
  // durée) s'écrit sous le graphique, où il se traduit.
  ruler(g) {
    const [[t1, p1], [t2, p2]] = this.rule, x1 = this.place.x(t1), x2 = this.place.x(t2), y1 = this.place.y(p1), y2 = this.place.y(p2);
    if ([x1, x2, y1, y2].some((v) => v == null)) return;
    const color = ink(p2 >= p1 ? "up" : "down"), text = fpct((p2 / p1 - 1) * 100);
    g.fillStyle = wash(color, 0.14);
    g.fillRect(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1));
    g.strokeStyle = color;
    g.lineWidth = 1.5;
    g.strokeRect(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1));
    g.font = `600 13px ${cssVar("--sans")}`;
    g.textAlign = "center";
    g.fillStyle = color;
    g.fillText(text, (x1 + x2) / 2, Math.min(y1, y2) - 8);
    g.textAlign = "start";
  }

  // Ce que touche le pointeur : { k : rang du dessin, grip : sa poignée ou -1 }.
  hit(x, y, reach) {
    if (!this.shown) return null;
    for (let k = this.rows.length - 1; k >= 0; k -= 1) {
      const d = this.rows[k], s = shape(d, this.place, this.size);
      if (!s) continue;
      const grip = k === this.chosen ? s.grips.findIndex(([a, b]) => Math.hypot(x - a, y - b) <= reach + 4) : -1;
      if (grip >= 0) return { k, grip };
      const word = (d.boxes || []).some(([a, b, w, h]) => x >= a && x <= a + w && y >= b && y <= b + h);
      if (word || s.lines.some((l) => toLine(x, y, l) <= reach)) return { k, grip: -1 };
    }
    return null;
  }
  hitTest(x, y) {                                        // la main au-dessus d'un dessin
    const h = this.hit(x, y, 6);
    return h ? { cursorStyle: h.grip >= 0 ? "grab" : "pointer", externalId: `d${h.k}`, zOrder: "top" } : null;
  }
}
