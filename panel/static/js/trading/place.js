// Panneau TrendGuard, « Trading manuel » : où tombent une heure et un cours sur le
// graphique, et l'inverse. Un dessin garde des heures et des cours, pas des
// points de l'écran : il reste à sa place quand on zoome, et d'une unité de temps
// à l'autre. Une heure entre deux bougies tombe entre elles ; après la dernière,
// le temps continue au pas du graphique.

import { IV_SEC } from "../zoom.js";

export class Place {
  constructor(view) { this.view = view; }                // `view` : un AssetChart (analyse.js)
  get times() { return this.view.times || []; }
  get step() { return IV_SEC[this.view.interval] || 3600; }
  rank(t) {                                              // heure → rang de bougie, avec ses décimales
    const times = this.times, n = times.length;
    if (!n) return null;
    if (t <= times[0]) return (t - times[0]) / this.step;
    if (t >= times[n - 1]) return n - 1 + (t - times[n - 1]) / this.step;
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (times[mid] <= t) lo = mid; else hi = mid; }
    return lo + (t - times[lo]) / (times[hi] - times[lo]);
  }
  time(rank) {
    const times = this.times, n = times.length;
    if (!n) return null;
    if (rank <= 0) return times[0] + rank * this.step;
    if (rank >= n - 1) return times[n - 1] + (rank - n + 1) * this.step;
    const k = Math.floor(rank);
    return times[k] + (rank - k) * (times[k + 1] - times[k]);
  }
  // La bibliothèque ne place que des rangs entiers : le pas entre deux bougies
  // donne les autres.
  spacing() {
    const ts = this.view.chart.timeScale(), a = ts.logicalToCoordinate(0), b = ts.logicalToCoordinate(1);
    return a == null || b == null ? null : [a, b - a];
  }
  x(t) { const s = this.spacing(), r = this.rank(t); return s == null || r == null ? null : s[0] + s[1] * r; }
  rankAt(x) { const s = this.spacing(); return s == null || !s[1] ? null : (x - s[0]) / s[1]; }
  y(price) { return this.view.series ? this.view.series.priceToCoordinate(price) : null; }
  price(y) { return this.view.series ? this.view.series.coordinateToPrice(y) : null; }
  round(price) { return Number(price.toFixed(this.view.precision ?? 6)); }      // aussi fin que l'échelle, pas plus
  bar(rank) { const rows = this.view.ctx ? this.view.ctx.rows : []; return rows[Math.round(rank)] || null; }
}
