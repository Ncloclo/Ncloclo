// Panneau TrendGuard, « Trading manuel » : les gestes sur un graphique. Poser un
// dessin, le déplacer, déplacer un stop ou un ordre, mesurer, viser un cours. Tout
// le reste (glisser pour remonter le temps, molette, deux doigts) reste à la
// bibliothèque : elle s'arrête seulement le temps d'un geste d'ici.

import { prefs } from "../core.js";
import { TOOLS } from "./traits.js";

const REACH = { mouse: 6 }, FINGER = 16;                 // portée du pointeur, en pixels
const DRAGGED = 8;                                       // au-delà, « appuyer, glisser, lâcher » pose deux points
const PULL = 14;                                         // l'aimant : un cours de la bougie à moins de 14 pixels
export const magnet = () => prefs.get("trade:magnet", "1") === "1";
const pointsOf = (tool) => (tool === "regle" ? 2 : TOOLS.find((t) => t.id === tool).points);

export class Gestures {
  // `on` : ce que la page fait d'un geste ({ touched, drew, chosen, moved,
  // crossed, write, measured, tool }).
  constructor(view, drawings, levels, on) {
    Object.assign(this, { view, drawings, levels, on, place: drawings.place });
    this.tool = "";                                      // outil en main : un dessin, « regle », ou rien
    this.color = "accent";
    this.points = [];
    this.aim = null;                                     // le prochain clic donne un cours à cette fonction
    this.grab = null;                                    // ce que l'on déplace
    this.busy = this.pressed = this.owed = false;
    const box = this.box = view.chart.chartElement(), listen = (name, fn) => box.addEventListener(name, fn, { capture: true });
    listen("pointerdown", (e) => this.down(e));
    listen("pointermove", (e) => this.move(e));
    listen("pointerup", (e) => this.up(e));
    listen("pointercancel", () => { this.pressed = false; this.let(); });
    listen("dblclick", (e) => this.twice(e));
    // Un doigt qui dessine ne fait pas défiler la page.
    ["touchstart", "touchmove"].forEach((name) => box.addEventListener(name, (e) => { if (this.busy) e.preventDefault(); }, { capture: true, passive: false }));
  }

  // ---------- Où est le pointeur ----------
  // Au pixel, comme la bibliothèque, qui choisit le curseur : avec des positions à
  // virgule, un appui au bord d'une étiquette ratait ce que le curseur annonçait.
  at(e) {
    const r = this.box.getBoundingClientRect(), s = this.view.chart.paneSize(), x = Math.floor(e.clientX) - r.left, y = Math.floor(e.clientY) - r.top;
    return { x: Math.max(0, Math.min(s.width, x)), y: Math.max(0, Math.min(s.height, y)), inside: x >= 0 && y >= 0 && x <= s.width && y <= s.height };
  }
  spot({ x, y }, free = false) {                         // [heure d'une bougie, cours], ou null (graphique vide)
    const rank = this.place.rankAt(x), price = this.place.price(y);
    if (rank == null || price == null) return null;
    const bar = !free && magnet() ? this.place.bar(rank) : null;
    const near = bar && [bar.open, bar.high, bar.low, bar.close].map((v) => [Math.abs(this.place.y(v) - y), v]).sort((a, b) => a[0] - b[0])[0];
    return [this.place.time(Math.round(rank)), near && near[0] <= PULL ? near[1] : this.place.round(price)];
  }
  hold(on) {                                             // la bibliothèque ne défile plus pendant un geste, bouton relâché compris
    this.owed = !on && this.pressed;
    if (this.owed || this.busy === on) return;
    this.busy = on;
    this.view.chart.applyOptions({ handleScroll: !on, handleScale: !on });
  }

  // ---------- Outils ----------
  take(tool) {                                           // prendre un outil ; le même, ou "" : le poser
    this.stop();
    this.tool = tool;
    this.box.classList.toggle("tr-aiming", !!tool);
    this.on.tool(tool);
  }
  pick(fn) { this.stop(); this.aim = fn; this.box.classList.add("tr-aiming"); }
  stop() {
    this.points = [];
    this.aim = null;
    this.drawings.draft = this.drawings.rule = null;
    this.box.classList.remove("tr-aiming");
    this.let();
    if (this.tool) { this.tool = ""; this.on.tool(""); }
    this.on.measured(null);
    this.drawings.redraw();
  }
  put(p) {
    const s = this.spot(p);
    if (!s) return;
    this.hold(true);
    this.points.push(s);
    this.from = p;
    if (this.points.length >= pointsOf(this.tool)) this.finish(); else this.preview(p);
  }
  preview(p) {
    const s = this.spot(p);
    if (!s) return;
    if (this.tool === "regle") { this.drawings.rule = [this.points[0], s]; this.on.measured(this.drawings.rule); }
    else this.drawings.draft = { tool: this.tool, points: [...this.points, s], color: this.color, text: "" };
    this.drawings.redraw();
  }
  finish() {
    const { tool, points, color } = this;
    if (tool === "regle") {                              // la mesure reste affichée jusqu'au prochain clic
      const rule = points;
      this.stop();
      this.drawings.rule = rule;
      this.drawings.redraw();
      this.on.measured(rule);
      return;
    }
    this.stop();
    const add = (text) => {
      this.drawings.set([...this.drawings.rows, { tool, points, color, text }]);
      this.choose(this.drawings.rows.length - 1);
      this.on.drew();
    };
    if (tool === "texte") this.on.write("", (text) => { if (text) add(text); }); else add("");
  }

  // ---------- Pointeur ----------
  down(e) {
    if (e.button || !e.isPrimary) return;
    const p = this.at(e);
    if (!p.inside) return;
    this.pressed = true;
    this.on.touched();
    if (this.aim) {
      const fn = this.aim, s = this.spot(p);
      this.hold(true);
      this.stop();
      if (s) fn(s[1]);
      return;
    }
    if (this.tool) { this.put(p); return; }
    if (this.drawings.rule) { this.drawings.rule = null; this.on.measured(null); this.drawings.redraw(); }
    const reach = REACH[e.pointerType] || FINGER, level = this.levels.hit(p.x, p.y, reach);
    if (level && level.cross) { this.on.crossed(level.row); return; }
    if (level && level.row.drag) { this.seize(e, { level: level.row }); return; }
    const h = this.drawings.hit(p.x, p.y, reach);
    if (h) {
      this.choose(h.k);
      this.seize(e, { k: h.k, grip: h.grip, from: p, was: this.drawings.rows[h.k].points.map((x) => [...x]) });
    } else if (this.drawings.chosen >= 0) this.choose(-1);
  }
  seize(e, grab) {
    this.hold(true);
    this.grab = grab;
    this.box.setPointerCapture(e.pointerId);
  }
  move(e) {
    const p = this.at(e);
    if (this.grab) this.drag(p);
    else if (this.tool && this.points.length) this.preview(p);
  }
  drag(p) {
    const g = this.grab, s = this.spot(p, !!g.level);
    if (!s) return;
    g.done = true;
    if (g.level) {
      this.levels.live = { id: g.level.id, price: s[1] };
      this.levels.redraw();
      return;
    }
    const d = this.drawings.rows[g.k];
    if (g.grip >= 0) d.points = g.was.map((x, i) => (i === g.grip ? s : x));
    else {                                               // tout le dessin, d'autant de bougies et de pixels
      const ranks = Math.round((this.place.rankAt(p.x) ?? 0) - (this.place.rankAt(g.from.x) ?? 0)), dy = p.y - g.from.y;
      d.points = g.was.map(([t, price]) => [this.place.time(this.place.rank(t) + ranks), this.place.round(this.place.price(this.place.y(price) + dy))]);
    }
    this.drawings.redraw();
  }
  up(e) {
    this.pressed = false;
    if (this.owed) this.hold(false);
    if (this.grab) {
      const g = this.grab, live = this.levels.live;
      this.let();
      if (g.level && g.done && live) this.on.moved(g.level, live.price);
      else if (!g.level && g.done) this.on.drew();
      return;
    }
    const p = this.at(e);
    if (this.tool && this.points.length && Math.hypot(p.x - this.from.x, p.y - this.from.y) > DRAGGED) this.put(p);
  }
  let() {                                                // lâcher : la bibliothèque reprend la main
    this.grab = null;
    this.levels.live = null;
    this.hold(false);
  }

  // ---------- Le dessin choisi ----------
  choose(k) {
    this.drawings.chosen = k;
    this.drawings.redraw();
    this.on.chosen(k);
  }
  twice(e) {
    const p = this.at(e), h = p.inside && this.drawings.hit(p.x, p.y, REACH.mouse);
    if (h) { this.choose(h.k); this.rewrite(); }
  }
  rewrite() {
    const d = this.drawings.rows[this.drawings.chosen];
    if (d) this.on.write(d.text, (text) => { d.text = text; if (d.tool === "texte" && !text) this.remove(); else { this.drawings.redraw(); this.on.drew(); } });
  }
  paint(color) {
    this.color = color;
    const d = this.drawings.rows[this.drawings.chosen];
    if (!d) return;
    d.color = color;
    this.drawings.redraw();
    this.on.drew();
  }
  remove() {
    if (this.drawings.chosen < 0) return;
    const k = this.drawings.chosen;
    this.choose(-1);
    this.drawings.set(this.drawings.rows.filter((_, i) => i !== k));
    this.on.drew();
  }
  // Une touche du clavier ; vrai si elle a servi ici.
  key(name) {
    if (name === "Escape" && (this.tool || this.aim || this.drawings.rule || this.drawings.chosen >= 0)) { this.stop(); this.choose(-1); return true; }
    if ((name === "Delete" || name === "Backspace") && this.drawings.chosen >= 0) { this.remove(); return true; }
    return false;
  }
}
