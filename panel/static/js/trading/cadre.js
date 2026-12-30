// Panneau TrendGuard, « Trading manuel » : un graphique de la page. Ses bougies
// (/api/trading/candles, de toute valeur), vos achats et vos ventes, vos dessins,
// les niveaux de vos ordres, son zoom. Le graphique lui-même et ses indicateurs
// sont ceux de la fenêtre d'analyse (analyse.js).

import { api, button, el, fpct, fpx, fR, t, tone } from "../core.js";
import { AssetChart } from "../analyse.js";
import { isCrypto, isRegional, short } from "../valeurs.js";
import { IV_NAME, IV_SEC, TimeZoom, zoomBar } from "../zoom.js";
import { Gestures } from "./gestes.js";
import { HOW, lasting, move, session } from "./mots.js";
import { Levels } from "./seuils.js";
import { Drawings } from "./traits.js";

const READ = 700, SHOWN = 130;                           // bougies lues ; montrées à l'ouverture
const QUIET = 520;                                       // largeur sous laquelle les flèches d'achat et de vente n'ont plus de texte
const FRESH = { "1m": 10e3, "5m": 15e3, "15m": 20e3 }, CALM = 30e3, SHUT = 120e3;      // âge auquel un graphique se relit

export class Frame {
  // `saved` : { key, iv, type, scale, ids, vs } ; `on` : ce que la page fait de ce
  // graphique ({ touched, drew, moved, crossed, menu, tool, chosen, name }).
  constructor(saved, on) {
    Object.assign(this, { key: "btc/usdt", iv: "1d", type: "candles", scale: "normal", ids: [], vs: "", ...saved });
    this.on = on;
    this.asked = this.readAt = 0;
    this.wanted = "";                                    // la valeur en cours de lecture
    this.data = null;
    this.build();
  }
  saved() { const { key, iv, type, scale, ids, vs } = this; return { key, iv, type, scale, ids, vs }; }

  // ---------- Construction ----------
  build() {
    const bar = zoomBar(), head = el("header", "tr-frame-head");
    this.root = el("section", "tr-frame");
    this.name = button("…", "tr-name", () => this.on.name());
    this.name.title = "Changer de valeur";
    this.price = el("strong", "num");
    this.move = el("span", "num");
    this.state = el("span", "tag muted");
    head.append(this.name, this.price, this.move, this.state, bar.root);
    this.host = el("div", "detail-chart tr-chart");
    this.readout = el("div", "readout");
    this.note = el("p", "tr-note");
    this.measure = el("p", "tr-measure");
    this.writing = el("input", "tr-writing");
    this.measure.hidden = this.writing.hidden = true;
    this.writing.type = "text";
    this.writing.maxLength = 160;
    this.writing.placeholder = "Votre texte, puis Entrée";
    this.host.append(this.readout, this.note, this.measure, this.writing);
    this.root.append(head, this.host);
    this.view = new AssetChart(this.host, this.readout, { ids: this.ids, ctype: this.type, scale: this.scale, edge: true });
    if (!this.view.chart) return;                        // bibliothèque introuvable : le graphique le dit lui-même
    this.drawings = new Drawings(this.view);
    this.levels = new Levels(this.view);
    this.view.attach(this.drawings);
    this.view.attach(this.levels);
    this.zoom = new TimeZoom(this.view.chart, bar.parts, { win: "auto", before: () => { this.view.stack.leader = null; } });
    this.hands = new Gestures(this.view, this.drawings, this.levels, {
      touched: () => this.on.touched(this), drew: () => this.on.drew(this), moved: (row, price) => this.on.moved(row, price), crossed: (row) => this.on.crossed(row),
      tool: (tool) => this.on.tool(tool), chosen: (k) => this.on.chosen(this, k), write: (text, done) => this.write(text, done), measured: (rule) => this.measured(rule) });
    this.view.chart.chartElement().addEventListener("contextmenu", (e) => {
      const p = this.hands.at(e), s = p.inside && this.hands.spot(p, true);
      if (!s) return;
      e.preventDefault();
      this.on.touched(this);
      this.on.menu(this, s[1], e.clientX, e.clientY);
    });
  }
  destroy() { this.dead = true; this.view.destroy(); this.root.remove(); }
  say(text) { this.note.textContent = text; this.note.hidden = !text; }

  // Écrire un texte sur le graphique : un champ, Entrée pour garder.
  write(text, done) {
    const w = this.writing;
    const end = (keep) => { w.hidden = true; w.onkeydown = w.onblur = null; done(keep ? w.value.trim() : text); };
    w.value = text;
    w.hidden = false;
    w.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") end(true); if (e.key === "Escape") end(false); };
    w.onblur = () => end(true);
    setTimeout(() => w.focus(), 0);                      // après le clic qui a posé le texte
  }
  measured(rule) {
    this.measure.hidden = !rule;
    if (!rule) return;
    const [[t1, p1], [t2, p2]] = rule, bars = Math.round(Math.abs(this.drawings.place.rank(t2) - this.drawings.place.rank(t1)));
    this.measure.textContent = `${fpct((p2 / p1 - 1) * 100)} · ${fpx(p1)} → ${fpx(p2)} · ${bars} bougies · ${lasting(Math.abs(t2 - t1))}`;
  }

  // ---------- Données ----------
  due(now) {
    if (this.data && this.data.open === false) return now - this.readAt > SHUT;
    return now - this.readAt > (FRESH[this.iv] || CALM);
  }
  async load(quiet = false) {
    const mine = this.asked += 1, { key, iv } = this;
    this.wanted = key;
    this.readAt = Date.now();                            // demandé : pas deux lectures à la fois
    if (!quiet) this.say("Chargement…");
    try {
      const d = await api(`/api/trading/candles?key=${encodeURIComponent(key)}&interval=${iv}&limit=${READ}&rule=1`);
      if (mine !== this.asked || this.dead || !this.view.chart) return;
      this.fresh(d);
      if (this.vs) await this.versus();
    } catch (e) {
      if (mine === this.asked && !this.dead) this.say(e.message);
    }
  }
  fresh(d) {
    const last = d.candles[d.candles.length - 1];
    this.data = d;
    // La BRVM ne publie que des clôtures : une courbe, pas des bougies.
    const type = d.closes && !["line", "area"].includes(this.type) ? "line" : this.type;
    if (this.view.ctype !== type) this.view.setType(type);
    this.view.update({ ...d, markers: this.markers(d) });
    const times = this.view.times, n = d.candles.length;
    this.zoom.fixed = n > SHOWN ? times[n - 1] - times[n - SHOWN] : 0;
    this.zoom.data(...this.view.zoomData());
    this.price.textContent = fpx(d.price ?? (last && last[4]));
    const [change, over] = move(d, isCrypto(this));
    this.move.textContent = change == null ? "" : fpct(change);
    this.move.className = "num " + tone(change);
    this.move.title = over;
    this.state.className = "tag " + session(d)[0];
    this.state.textContent = session(d)[1];
    this.say(n ? "" : "Aucune bougie pour cette unité de temps.");
  }
  // Vos achats et vos ventes, chacun sur la bougie de son heure.
  markers(d) {
    const starts = d.candles.map((r) => r[0]), step = IV_SEC[d.interval], quiet = this.host.clientWidth < QUIET;
    return d.markers.map((m) => {
      let k = starts.length - 1;
      while (k >= 0 && starts[k] > m.t) k -= 1;
      if (k < 0 || m.t - starts[k] > step * 40) return null;      // avant la première bougie lue
      if (quiet) return { ...m, t: starts[k], text: "", price: null };
      const how = [t(HOW[m.why] || ""), m.r == null ? "" : fR(m.r)].filter(Boolean).join(" ");
      return { ...m, t: starts[k], text: m.type === "buy" ? t("Achat") : how };
    }).filter(Boolean);
  }
  named(r) {                                             // `r` : la ligne du catalogue
    this.name.textContent = short(r);
    this.name.setAttribute("translate", "no");
    this.root.setAttribute("aria-label", `Graphique : ${short(r)}`);
    this.regional = isRegional(r);
  }

  // ---------- Réglages ----------
  show(key) {
    if (key === this.key && (this.data || this.wanted === key)) return;
    this.key = key;
    this.data = null;
    this.zoom.resume();
    this.hands.stop();
    this.drawings.set([]);
    this.load();
  }
  setInterval(iv) { this.iv = iv; this.zoom.resume(); this.load(); }
  setType(type) { this.type = type; if (this.data) this.fresh(this.data); }
  setScale(scale) { this.scale = scale; this.view.setScale(scale); }
  // Une autre valeur en regard, sur la même période.
  async versus(row) {
    if (row !== undefined) { this.vs = row ? row.key : ""; this.vsName = row ? short(row) : ""; }
    if (!this.vs) { this.view.compare(null); return; }
    const key = this.vs, d = await api(`/api/trading/candles?key=${encodeURIComponent(key)}&interval=${this.iv}&limit=${READ}`);
    if (this.dead || key !== this.vs) return;
    this.view.compare({ label: this.vsName || key, points: d.candles.map((r) => [r[0], r[4]]) });
  }
  picture() {                                            // le graphique en image, avec son nom et son unité
    const shot = this.view.chart.takeScreenshot(), out = document.createElement("canvas"), g = out.getContext("2d"), top = 34;
    out.width = shot.width;
    out.height = shot.height + top;
    g.fillStyle = getComputedStyle(this.root).backgroundColor;
    g.fillRect(0, 0, out.width, out.height);
    g.drawImage(shot, 0, top);
    g.fillStyle = getComputedStyle(this.root).color;
    g.font = "600 16px system-ui, sans-serif";
    g.fillText(`${this.name.textContent} · ${IV_NAME[this.iv]} · ${this.price.textContent}`, 12, 22);
    return out;
  }
}
