// Panneau TrendGuard, « Trading manuel » : le carnet d'ordres d'une crypto, tel que
// Binance le publie. Combien attend à l'achat et à la vente, cours par cours, et
// l'écart entre les deux. Les autres marchés ne publient pas le leur.

import { api, card, el, fpx, nf } from "../core.js";
import { isCrypto } from "../valeurs.js";
import { B, follow } from "./bureau.js";

const LINES = 10;
let ui = null, asked = 0;

function side(rows, most, cls) {
  let total = 0;
  return rows.map(([price, qty]) => {
    total += price * qty;
    const li = el("li", cls), bar = el("i");
    bar.style.width = `${Math.min(100, (price * qty / most) * 100).toFixed(1)}%`;
    li.append(bar, el("span", "num", fpx(price)), el("span", "num", nf(0).format(price * qty)), el("span", "num sub", nf(0).format(total)));
    return li;
  });
}
function draw(d) {
  const asks = d.asks.slice(0, LINES), bids = d.bids.slice(0, LINES), most = Math.max(...[...asks, ...bids].map(([p, q]) => p * q), 1);
  if (!asks.length || !bids.length) { ui.body.replaceChildren(el("p", "hint", "Carnet vide en ce moment.")); return; }
  const gap = (asks[0][0] / bids[0][0] - 1) * 100, buy = bids.reduce((s, [p, q]) => s + p * q, 0), sell = asks.reduce((s, [p, q]) => s + p * q, 0);
  const list = el("ul", "tr-book"), middle = el("li", "tr-gap");
  middle.append(el("span", "", "Écart"), el("span", "num", `${nf(3).format(gap)} %`), el("span", "sub num", `${nf(0).format((buy / (buy + sell)) * 100)} % à l'achat`));
  list.append(...side(asks, most, "ask").reverse(), middle, ...side(bids, most, "bid"));
  ui.body.replaceChildren(list, ...(d.stale ? [el("p", "sub", "En retard : la source ne répond pas.")] : []));
}
export async function read() {                           // à chaque battement, si le carnet est ouvert
  const key = B.key, mine = asked += 1;
  if (!ui || !ui.fold.open || !isCrypto({ key })) return;
  try {
    const d = await api("/api/trading/depth?key=" + encodeURIComponent(key));
    if (mine === asked && key === B.key) draw(d);
  } catch (e) {
    if (mine === asked) ui.body.replaceChildren(el("p", "tr-refused", e.message));
  }
}
export function start(host) {
  const fold = el("details", "vs-fold"), body = el("div"), c = card("Carnet d'ordres", fold);
  c.classList.add("tr-depth");
  fold.append(el("summary", "", "Achats et ventes en attente chez Binance"), body,
    el("p", "sub", "Cours · somme en USDT · cumul. Un gros ordre peut être retiré à tout instant : ce n'est pas un mur."));
  fold.addEventListener("toggle", read);
  ui = { card: c, fold, body };
  host.append(c);
}
follow("valeur", (key) => {
  if (!ui) return;
  ui.card.hidden = !isCrypto({ key });
  ui.body.replaceChildren();
  read();
});
