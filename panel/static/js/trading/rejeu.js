// Panneau TrendGuard, « Trading manuel » : s'exercer sur le passé, bougie par
// bougie, la suite du graphique cachée. Vos décisions sont rejouées par le serveur
// (trendguard/manuel_rejeu.py) avec les coûts et le moteur de la bourse fictive :
// rien n'est gardé, et votre bourse ne bouge pas.

import { api, button, card, el, fdate, fpct, fpx, fR, fusd, t, toast, tone, typed } from "../core.js";
import { AssetChart } from "../analyse.js";
import { readValues, SECTIONS, short } from "../valeurs.js";
import { IV_NAME, TimeZoom, zoomBar } from "../zoom.js";
import { B, follow } from "./bureau.js";
import { gain, HOW, many } from "./mots.js";
import { check, choice, entry, facts, field, iconButton } from "./pieces.js";
import { Levels } from "./seuils.js";

const DAY = 86400, SEEN = 120;                           // bougies montrées
const BACK = { "15m": 50, "1h": 600, "4h": 650, "1d": 2500, "1w": 5000 };       // jours remontés, au plus, par « Au hasard »
const SPEEDS = [["1", "×1"], ["3", "×3"], ["10", "×10"]];
let ui = {}, P = null, timer = 0, speed = 1, iv = "1d", asked = false, rows = [];

const at = () => P.rows[P.shown][0];
const over = () => !P || P.shown >= P.rows.length - 1;

// ---------- Avancer ----------
function pause() { clearInterval(timer); timer = 0; if (ui.play) { ui.play.title = "Lecture"; ui.play.querySelector("use").setAttribute("href", "#i-play"); } }
function play() {
  if (timer) { pause(); return; }
  if (over()) return;
  ui.play.title = "Pause";
  ui.play.querySelector("use").setAttribute("href", "#i-pause");
  timer = setInterval(step, 1000 / speed);
}
function step() {
  if (over()) { pause(); toast("Fin du rejeu : les cours connus s'arrêtent ici.", ""); reveal(); return; }
  P.shown += 1;
  draw();
  if (P.actions.length) replay();
}
// Le serveur rejoue tout depuis le départ ; une seule demande à la fois, la
// dernière bougie affichée l'emporte.
async function replay() {
  if (asked) { P.again = true; return; }
  asked = true;
  const mine = P;
  try {
    const r = await api("/api/trading/rehearse", { body: { key: P.key, interval: P.iv, from: P.from, start: P.rows[P.start][0], shown: at(), actions: P.actions } });
    if (mine === P) { P.result = r; draw(); told(); }
  } catch (e) {
    if (mine === P) { P.actions.pop(); pause(); toast(e.message, "err"); }
  } finally {
    asked = false;
    if (mine === P && P.again) { P.again = false; replay(); }
  }
}

// ---------- Afficher ----------
const barOf = (time) => { let k = P.shown; while (k > 0 && P.rows[k][0] > time) k -= 1; return P.rows[k][0]; };
function draw() {
  const r = P.result, step = P.rows[1][0] - P.rows[0][0], marks = [];
  if (r) {                                               // une vente se date à la fin de sa bougie
    [...r.positions, ...r.trades].forEach((x) => marks.push({ t: barOf(x.at - 1), type: "buy", text: t("Achat"), price: x.entry }));
    r.trades.forEach((x) => marks.push({ t: barOf(Math.max(x.left - 1, x.at - step)), type: "sell", text: [t(HOW[x.why] || ""), x.r == null ? "" : fR(x.r)].filter(Boolean).join(" ") }));
  }
  ui.view.update({ candles: P.rows.slice(0, P.shown + 1), interval: P.iv, strategy: null, closes: P.closes, markers: marks.sort((a, b) => a.t - b.t) });
  ui.levels.set(r ? r.positions.flatMap((p) => [{ id: `e${p.id}`, price: p.entry, ink: "accent", dashed: true, text: `${t("Achat")} · ${gain(p.gain)}` },
    ...(p.stop ? [{ id: `s${p.id}`, price: p.stop, ink: "down", text: "Stop" }] : []), ...(p.target ? [{ id: `t${p.id}`, price: p.target, ink: "up", text: t("Objectif") }] : [])]) : []);
  const times = ui.view.times;
  ui.zoom.fixed = times.length > SEEN ? times[times.length - 1] - times[times.length - SEEN] : 0;
  ui.zoom.data(...ui.view.zoomData());
  ui.when.textContent = P.blind ? `Bougie ${P.shown - P.start} sur ${P.rows.length - 1 - P.start}` : `${fdate(at() * 1000)} · bougie ${P.shown - P.start} sur ${P.rows.length - 1 - P.start}`;
  if (!r) result(null);
}
function result(r) {
  const a = r && r.account, s = r && r.stats;
  ui.result.replaceChildren(facts([["Bourse d'exercice", fusd(a ? a.value : 10000)], a && ["Votre résultat", fpct(a.gain_pct), tone(a.gain_pct)],
    ["Valeur gardée sans rien faire", fpct(P ? (P.rows[P.shown][4] / P.rows[P.start][4] - 1) * 100 : 0)], s && s.n > 0 && ["Trades clos", `${s.n}, dont ${many(s.won, "gagnant")}`],
    s && s.mean_r != null && ["Par trade", fR(s.mean_r), tone(s.mean_r)]]), ...(r ? r.positions.map(held) : []));
}
function held(p) {
  const box = el("div", "toolbar tr-tight");
  box.append(el("span", "num " + tone(p.gain), `${gain(p.gain)} · ${fR(p.r)}`), ...[50, 100].map((n) => button(n === 100 ? "Tout vendre" : `Vendre ${n} %`, "btn small" + (n === 100 ? " danger" : " ghost"), () => decide({ do: "sell", id: p.id, share: n }))));
  return box;
}
function told() {
  result(P.result);
  const log = P.result.log, last = log[log.length - 1];
  if (last && P.said !== log.length && last.what === "vente") toast(`Vendu à ${fpx(last.price)} : ${gain(last.pnl)} (${HOW[last.why] || last.why}).`, last.pnl >= 0 ? "ok" : "");
  P.said = log.length;
}
function decide(a) { P.actions.push({ at: at(), ...a }); replay(); }
function buy() {
  if (!P) { toast("Commencez d'abord un rejeu.", ""); return; }
  const price = P.rows[P.shown][4], far = typed(ui.stop.value), goal = typed(ui.goal.value), risk = typed(ui.risk.value);
  if (!far || !risk) { toast("Donnez un stop et une part de risque.", "err"); return; }
  const stop = price * (1 - far / 100);
  decide({ do: "buy", kind: "marche", risk_pct: risk, stop, target: goal ? price + goal * (price - stop) : "" });
}

// ---------- Commencer ----------
async function begin(key, when) {
  pause();
  const blind = ui.blind.box.checked;
  try {
    const d = await api(`/api/trading/past?key=${encodeURIComponent(key)}&interval=${iv}&at=${Math.floor(when)}`);
    if (d.candles.length - d.start < 20 || d.start < 10) throw new Error("Trop peu de cours autour de cette date : essayez-en une autre.");
    P = { key, iv, from: Math.floor(when), rows: d.candles, start: d.start, shown: d.start, closes: d.closes, actions: [], result: null, blind, name: short(d) };
  } catch (e) { toast(e.message, "err"); return; }
  ui.name.textContent = blind ? "Valeur cachée" : P.name;
  if (blind) ui.name.removeAttribute("translate"); else ui.name.setAttribute("translate", "no");
  ui.unveil.hidden = !blind;
  hide(blind);
  ui.zoom.resume();
  ui.view.setType(P.closes ? "line" : "candles");       // la BRVM ne publie que des clôtures
  draw();
  ui.board.hidden = false;
}
const hide = (on) => ui.view.chart && ui.view.chart.applyOptions({ timeScale: { visible: !on }, crosshair: { vertLine: { labelVisible: !on } } });
function reveal() {
  if (!P || !P.blind) return;
  P.blind = false;
  ui.unveil.hidden = true;
  ui.name.textContent = P.name;
  ui.name.setAttribute("translate", "no");
  hide(false);
  draw();
}
function chance() {                                      // une valeur et une date au hasard
  const list = ui.blind.box.checked && rows.length ? rows.filter((r) => SECTIONS.some((s) => s.id === r.section) && !r.key.startsWith("brvm_") && !r.pegged) : null;
  const key = list && list.length ? list[Math.floor(Math.random() * list.length)].key : B.key;
  return begin(key, Date.now() / 1000 - DAY * (30 + Math.random() * (BACK[iv] - 30)));
}
export function start(host) {
  const bar = zoomBar(), date = el("input", "ac-sum"), controls = el("div", "toolbar"), order = el("div", "toolbar"), stage = el("div", "detail-chart tr-replay"), readout = el("div", "readout"), head = el("div", "toolbar tr-seen"), below = el("div", "tr-below");
  date.type = "date";
  date.value = new Date(Date.now() - 365 * DAY * 1000).toISOString().slice(0, 10);
  date.max = new Date(Date.now() - 5 * DAY * 1000).toISOString().slice(0, 10);
  ui = { stop: entry("%"), goal: entry("R"), risk: entry("%"), when: el("span", "sub num"), name: el("strong", "", ""), result: el("div", "tr-recap"), board: el("div"), unveil: button("Révéler la valeur", "btn ghost small", reveal) };
  ui.stop.value = "8";
  ui.goal.value = "3";
  ui.risk.value = "1";
  ui.unveil.hidden = ui.board.hidden = true;
  ui.blind = check("À l'aveugle : cacher la valeur et la date", false, () => { /* lu au départ */ });
  ui.play = iconButton("i-play", "Lecture", play);
  controls.append(choice("Unité de temps", ["15m", "1h", "4h", "1d", "1w"].map((k) => [k, IV_NAME[k]]), iv, (k) => { iv = k; }), field("Départ", date),
    button("Commencer", "btn small", () => begin(B.key, Date.parse(date.value) / 1000)), button("Au hasard", "btn ghost small", chance), ui.blind);
  head.append(ui.name, ui.when, ui.play, iconButton("i-next", "Bougie suivante", () => { pause(); if (P) step(); }),
    choice("Vitesse", SPEEDS, "1", (k) => { speed = Number(k); if (timer) { pause(); play(); } }), ui.unveil, bar.root);
  stage.append(readout);
  ui.view = new AssetChart(stage, readout, { ids: ["sma50", "sma200", "volume"], edge: true });
  ui.levels = new Levels(ui.view);
  ui.view.attach(ui.levels);
  ui.zoom = new TimeZoom(ui.view.chart, bar.parts, { win: "auto", before: () => { ui.view.stack.leader = null; } });
  order.append(field("Risque, en % de la bourse", ui.risk), field("Stop, en % sous l'achat", ui.stop), field("Objectif, en R", ui.goal), button("Acheter", "btn small", buy));
  below.append(order, ui.result);
  ui.board.append(head, stage, below);
  const said = el("p", "sub tr-replay-of");
  ui.of = said;
  host.append(card("Rejeu : s'exercer sur le passé", el("p", "hint", "Le graphique s'arrête à la date choisie ; vous avancez bougie par bougie et vous décidez, sans connaître la suite. Les frais et l'écart d'achat sont comptés comme dans votre bourse. Rien n'est gardé."), said, controls, ui.board));
  naming();
  readValues().then((d) => { rows = d.rows; naming(); }).catch(() => { /* sans le catalogue : la valeur choisie seulement */ });
}
function naming() {
  if (!ui.of) return;
  const r = rows.find((x) => x.key === B.key), b = el("strong", "", r ? short(r) : B.key);
  b.setAttribute("translate", "no");
  ui.of.replaceChildren(el("span", "", "Valeur du rejeu, celle choisie dans « Trader » :"), " ", b);
}
export function restyle() { if (ui.view) { ui.view.makeMain(); ui.view.draw(); } }      // autre thème : les couleurs changent
export const leave = pause;                              // une autre vue : la lecture s'arrête
export const space = () => { if (P) play(); };
export const forward = () => { if (P) { pause(); step(); } };
follow("valeur", naming);
