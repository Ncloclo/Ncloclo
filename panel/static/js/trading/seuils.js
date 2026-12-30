// Panneau TrendGuard, « Trading manuel » : les niveaux posés sur un graphique.
// Achat, stop, objectif d'une position ; cours d'un ordre en attente ; alertes ;
// et l'ordre que l'on prépare. Un niveau se déplace à la souris ou au doigt ; sa
// croix le retire.

import { cssVar, fpx } from "../core.js";
import { Place } from "./place.js";
import { ink, wash } from "./traits.js";

const TALL = 20, GAP = 6;                                // hauteur d'une étiquette, écart entre deux
const NARROW = 430;                                      // sous cette largeur (téléphone, quatre graphiques), l'étiquette se réduit à un mot
const NEAR = 1.5;                                        // un niveau à plus de 1,5 fois la hauteur visible n'écrase pas les bougies

export class Levels {
  constructor(view) {
    this.view = view;
    this.place = new Place(view);
    this.rows = [];                                      // { id, price, text ou say(cours), brief, ink, dashed, drag, drop }
    this.live = null;                                    // { id, price } : celui que l'on déplace
    this.boxes = [];
    this.panes = [{ zOrder: () => "top", renderer: () => ({ draw: (target) => target.useMediaCoordinateSpace((s) => this.paint(s.context, s.mediaSize)) }) }];
  }
  attached({ requestUpdate }) { this.ask = requestUpdate; }
  detached() { this.ask = null; }
  updateAllViews() { /* tout se calcule au moment de peindre */ }
  paneViews() { return this.panes; }
  priceAxisViews() {
    return this.rows.map((r) => ({ coordinate: () => this.place.y(this.priceOf(r)) ?? -100, text: () => fpx(this.priceOf(r)), textColor: () => "#fff",
      backColor: () => ink(r.ink), visible: () => true }));
  }
  // L'échelle s'élargit pour montrer un stop ou un objectif proche.
  autoscaleInfo(from, to) {
    const bars = (this.view.ctx ? this.view.ctx.rows : []).slice(Math.max(0, Math.floor(from)), Math.ceil(to) + 1);
    if (!bars.length || !this.rows.length) return null;
    const low = Math.min(...bars.map((b) => b.low)), high = Math.max(...bars.map((b) => b.high)), far = NEAR * ((high - low) || high * 0.01);
    const near = this.rows.map((r) => this.priceOf(r)).filter((p) => p > low - far && p < high + far);
    return near.length ? { priceRange: { minValue: Math.min(low, ...near), maxValue: Math.max(high, ...near) } } : null;
  }
  priceOf(r) { return this.live && this.live.id === r.id ? this.live.price : r.price; }
  redraw() { if (this.ask) this.ask(); }
  set(rows) { this.rows = rows.filter((r) => r.price > 0); this.redraw(); }

  paint(g, size) {
    g.save();
    g.font = `600 12px ${cssVar("--sans")}`;
    g.textBaseline = "middle";
    this.boxes = [];
    // De bas en haut : deux étiquettes trop proches se décalent vers la gauche.
    this.rows.map((r) => ({ r, y: this.place.y(this.priceOf(r)) })).filter((x) => x.y != null && x.y > -TALL && x.y < size.height + TALL)
      .sort((a, b) => b.y - a.y).forEach(({ r, y }) => this.one(g, size, r, y));
    g.restore();
  }
  one(g, size, r, y) {
    const moving = this.live && this.live.id === r.id, brief = size.width < NARROW && r.brief && !moving;
    const color = ink(r.ink), text = brief ? r.brief : r.say ? r.say(this.priceOf(r)) : r.text, wide = g.measureText(text).width + 16, cross = r.drop ? TALL : 0;
    let x = size.width - wide - cross - GAP;
    const met = () => this.boxes.find((b) => Math.abs(b.y - y) < TALL + 2 && x < b.x + b.w && x + wide + cross > b.x);
    for (let b = met(); b && x > 0; b = met()) x = b.x - wide - cross - GAP;
    g.strokeStyle = color;
    g.lineWidth = moving ? 2 : 1;
    g.setLineDash(r.dashed ? [6, 4] : []);
    g.beginPath();
    g.moveTo(0, y);
    g.lineTo(size.width, y);
    g.stroke();
    g.setLineDash([]);
    g.fillStyle = cssVar("--surface");
    g.beginPath();
    g.roundRect(x, y - TALL / 2, wide + cross, TALL, 5);
    g.fill();
    g.fillStyle = wash(color, 0.16);
    g.fill();
    g.stroke();
    g.fillStyle = color;
    g.fillText(text, x + 8, y + 1);
    if (r.drop) {
      const cx = x + wide + TALL / 2 - 4;
      g.lineWidth = 1.6;
      g.beginPath();
      g.moveTo(cx - 4, y - 4); g.lineTo(cx + 4, y + 4);
      g.moveTo(cx + 4, y - 4); g.lineTo(cx - 4, y + 4);
      g.stroke();
    }
    this.boxes.push({ id: r.id, x, y, w: wide + cross, cross: cross ? x + wide - 4 : null });
  }

  // Ce que touche le pointeur : le niveau, et s'il s'agit de sa croix.
  hit(x, y, reach) {
    const box = this.boxes.find((b) => x >= b.x && x <= b.x + b.w && Math.abs(y - b.y) <= TALL / 2 + 1);
    if (box) {
      const row = this.rows.find((r) => r.id === box.id);
      if (row) return { row, cross: box.cross != null && x >= box.cross };
    }
    const near = this.rows.filter((r) => r.drag).map((r) => [Math.abs((this.place.y(r.price) ?? 1e9) - y), r]).sort((a, b) => a[0] - b[0])[0];
    return near && near[0] <= reach ? { row: near[1], cross: false } : null;
  }
  hitTest(x, y) {
    const h = this.hit(x, y, 5);
    return h ? { cursorStyle: h.cross ? "pointer" : h.row.drag ? "ns-resize" : "default", externalId: h.row.id, zOrder: "top" } : null;
  }
}
