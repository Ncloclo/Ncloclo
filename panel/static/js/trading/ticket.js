// Panneau TrendGuard, « Trading manuel » : le ticket d'ordre. Vous choisissez la
// valeur, le type d'ordre, la somme (ou le risque), le stop et l'objectif. À chaque
// changement, le serveur dit d'avance ce que l'ordre représente, ce qui l'empêche
// et ce qui mérite attention (trendguard/manuel_controle.py) : le même contrôle
// que lorsqu'il sera posé. Les niveaux se voient et se déplacent sur le graphique.

import { api, button, card, el, fpct, fpx, fusd, nf, toast, tone, typed, writePx } from "../core.js";
import { openValue } from "../detail.js";
import { fold } from "../formes.js";
import { money } from "../somme.js";
import { isCrypto, precise, RULE, sectionOf, short, why } from "../valeurs.js";
import { act, B, follow, tell } from "./bureau.js";
import { aim } from "./graphiques.js";
import { bare, gain, KINDS, LIVES, move, part, refusals, session, sum, warnings } from "./mots.js";
import { check, choice, entry, facts, field, iconButton, pick } from "./pieces.js";

const WAIT_MS = 250;                                     // le temps de finir d'écrire un nombre
const SHARES = [10, 25, 50, 100], RISKS = [0.5, 1, 2], REWARDS = ["1.5", "2", "3"];
// Ce qui est écrit dans le ticket. Stop et objectif : un cours, une distance
// (« 5 % »), ou pour l'objectif un multiple du risque (« 2R »).
const T = { kind: "marche", limit: "", trigger: "", by: "amount", amount: "", risk: "1", stop: "", target: "", trail: "", life: "", linked: false, tag: "", note: "" };
const ui = {};
let timer = 0, asked = 0, seen = null;                   // seen : dernière réponse du serveur

// ---------- Lire ce qui est écrit ----------
function level(text, base, down, stop) {
  const s = String(text).trim().toLowerCase(), v = Math.abs(typed(s.replace(/[%r]/g, "")) ?? NaN);
  if (!s) return null;
  if (!isFinite(v) || !v || !base) return NaN;
  const near = (price) => Number(price.toPrecision(7));  // une distance ne donne pas quinze décimales
  if (s.includes("%")) return near(base * (1 + (down ? -v : v) / 100));
  if (s.endsWith("r")) return stop > 0 && stop < base ? near(base + v * (base - stop)) : NaN;
  return v;
}
// Le cours d'achat attendu : le vôtre, ou celui du moment.
const base = () => (T.kind === "limite" || T.kind === "stop_limite" ? typed(T.limit) : T.kind === "stop" ? typed(T.trigger) : null) || (B.sheet && B.sheet.price) || null;
function levels() {
  const from = base(), stop = level(T.stop, from, true);
  return { limit: T.kind.includes("limite") ? typed(T.limit) : null, trigger: T.kind.startsWith("stop") ? typed(T.trigger) : null,
    stop, target: level(T.target, from, false, stop), entry: from };
}
function body() {
  const x = levels(), fine = (v) => (v == null || !isFinite(v) ? "" : v);
  return { key: B.key, kind: T.kind, limit: fine(x.limit), trigger: fine(x.trigger), stop: fine(x.stop), target: fine(x.target), trail_pct: typed(T.trail) ?? "",
    ...(T.by === "risk" ? { risk_pct: typed(T.risk) ?? "" } : { amount: typed(T.amount) ?? "" }), life: T.life, linked: T.linked, tag: T.tag, note: T.note };
}

// ---------- Demander au serveur ----------
function touch(at = WAIT_MS) {                           // quelque chose a changé
  const x = levels();
  B.draft = B.sheet && (T.stop || T.target || x.limit || x.trigger) ? { key: B.key, ...x } : null;
  tell("ordre", B.draft);
  accord();
  clearTimeout(timer);
  timer = setTimeout(ask, at);
}
async function ask() {
  const mine = asked += 1;
  if (!B.sheet) return;
  try {
    const r = await api("/api/trading/check", { body: body() });
    if (mine === asked) { seen = r; answer(r); }
  } catch (e) {
    if (mine === asked) { seen = null; ui.recap.replaceChildren(el("p", "tr-refused", e.message)); ui.go.disabled = true; }
  }
}
function answer(r) {
  const f = r.figures, no = refusals(r), take = warnings(r), row = B.sheet.row, list = (items, cls) => items.map((x) => el("li", cls, x));
  const rows = [
    ["Vous achetez", `${nf(f.qty >= 100 ? 0 : f.qty >= 1 ? 2 : 5).format(f.qty)} × ${fpx(r.entry)} ${row.unit || ""}`],
    f.lots && ["En lots", nf(0).format(f.lots)], ["Somme engagée", `${sum(r.amount)} (${part((f.share || 0) * 100)})`],
    f.risk == null ? ["Risque", "toute la somme", "down"] : ["Risque au stop", `−${fusd(f.risk)} (${part((f.risk_share || 0) * 100, 2)})`, "down"],
    f.gain != null && ["Gain à l'objectif", gain(f.gain), "up"], f.ratio != null && ["Gain pour 1 risqué", nf(2).format(f.ratio)],
    ["Frais aller-retour", fusd(f.fees)], ["Seuil de rentabilité", fpx(f.even)]];
  ui.recap.replaceChildren(...(r.amount > 0 ? [facts(rows)] : []), el("ul", "alert-list tr-said"));
  ui.recap.lastChild.append(...list(no, "crit"), ...list(take, "warn"));
  ui.go.disabled = no.length > 0;
  ui.go.textContent = no.length ? "Acheter" : T.kind === "marche" ? (r.open ? `Acheter pour ${sum(r.amount)}` : `Acheter à l'ouverture : ${sum(r.amount)}`) : `Poser l'ordre : ${sum(r.amount)}`;
}
async function send() {
  const r = await act("order", { do: "place", ...body() }, ui.go);
  if (!r) return;
  if (!r.ok) { answer({ ...seen, ...r.review }); return; }
  Object.assign(T, { stop: "", target: "", trail: "", limit: "", trigger: "", linked: false, note: "" });
  fill();
  touch(0);
}

// ---------- Accorder l'écran ----------
function fill() {                                        // les champs redisent T (sauf celui où l'on écrit)
  [["limit", ui.limit], ["trigger", ui.trigger], ["amount", ui.amount], ["risk", ui.risk], ["stop", ui.stop], ["target", ui.target], ["trail", ui.trail], ["tag", ui.tag], ["note", ui.note]]
    .forEach(([k, input]) => { if (input !== document.activeElement) input.value = T[k]; });
  ui.kind.choose(T.kind);
  ui.by.choose(T.by);
  ui.linked.box.checked = T.linked;
}
function accord() {
  const x = levels(), show = (node, on) => { node.closest(".tr-field").hidden = !on; }, far = (v) => (v && x.entry && isFinite(v) ? fpct((v / x.entry - 1) * 100) : "");
  show(ui.limit, T.kind.includes("limite"));
  show(ui.trigger, T.kind.startsWith("stop"));
  ui.byAmount.hidden = T.by !== "amount";
  ui.byRisk.hidden = T.by !== "risk";
  ui.help.textContent = KINDS.find((k) => k.id === T.kind).help;
  ui.stopFar.textContent = [x.stop && isFinite(x.stop) ? fpx(x.stop) : "", far(x.stop)].filter(Boolean).join(" · ");
  ui.targetFar.textContent = [x.target && isFinite(x.target) ? fpx(x.target) : "", far(x.target)].filter(Boolean).join(" · ");
  const waits = B.view ? B.view.orders.filter((o) => o.key === B.key).length : 0;
  ui.linked.hidden = !waits;
}
const put = (name, value, input) => { T[name] = value; if (input) input.value = value; touch(); };

// ---------- La fiche de la valeur ----------
function sheet(s) {
  const r = s.row, [cls, text] = session(s), head = el("div", "tr-quote"), rule = RULE[r.buying];
  const name = el("strong", "tr-quote-name", short(r));
  const [change, over] = move(s, isCrypto(s)), moved = el("span", "num " + tone(change), fpct(change));
  moved.title = over;
  name.setAttribute("translate", "no");
  head.append(name, el("span", "sub", precise(r) || sectionOf(r.section).name), el("strong", "num tr-quote-price", fpx(s.price)), el("span", "sub", r.unit),
    moved, el("span", "tag " + cls, text));
  ui.quote.replaceChildren(head);
  ui.about.replaceChildren(facts([
    ["Avis de la règle du bot", rule[1], rule[0]], r.level && ["Cours à dépasser", fpx(r.level)], r.stop && ["Stop de la règle", `${fpx(r.stop)} (−${part(r.stop_pct)})`],
    ["Frais et écart par ordre", part(s.cost_pct, 2) + (s.known ? "" : " (estimé)")], ["Plus petit achat", sum(s.least)], s.lot > 0 && ["Lot", sum(s.lot)],
    ["Où l'acheter pour de vrai", s.access], r.need != null && ["Somme minimale au risque de 1 %", money(r.need)]]), el("p", "sub", why(r)), button("Ouvrir sa fiche", "btn ghost small", () => openValue(r)));
  ui.bot.hidden = !r.stop_pct;
  ui.bot.textContent = r.stop_pct ? `3 × volatilité : ${part(r.stop_pct)}` : "";
  if (s.stale) ui.about.append(el("p", "tr-refused", "Cours en retard : la source ne répond pas."));
}

// ---------- Vendre ----------
function sales() {
  const mine = B.view ? B.view.positions.filter((p) => p.key === B.key) : [];
  ui.sell.replaceChildren(...(mine.length ? mine.map((p) => {
    const box = el("div", "tr-sell"), tools = el("div", "toolbar");
    box.append(facts([["Achetée à", fpx(p.entry)], ["Vaut", fusd(p.value)], ["Résultat", `${gain(p.gain)} (${fpct(p.gain_pct, 1)})`, tone(p.gain)]]));
    tools.append(...[25, 50, 100].map((n) => button(n === 100 ? "Tout vendre" : `Vendre ${n} %`, "btn small" + (n === 100 ? " danger" : " ghost"),
      (e) => act("position", { do: "sell", id: p.id, share: n }, e.currentTarget))));
    box.append(tools);
    return box;
  }) : [el("p", "hint", "Vous ne tenez pas cette valeur. Vendre sans la tenir (à découvert) demande un compte sur marge : cette plateforme reste au comptant, sans dette.")]));
}

// ---------- Construction ----------
function build(host) {
  const input = (name, placeholder, mode) => { const x = entry(placeholder, mode); x.addEventListener("input", () => { T[name] = x.value; touch(); }); return x; };
  const target = (name) => iconButton("i-aim", "Viser ce cours sur le graphique", () => { toast("Touchez le graphique au cours voulu.", ""); aim((price) => { put(name, writePx(price)); fill(); }); });
  ui.quote = el("div", "tr-quote-box");
  ui.about = el("div", "tr-about");
  ui.buy = el("form", "tr-form");
  ui.sell = el("div", "tr-form");
  ui.sell.hidden = true;
  const side = choice("Sens", [["buy", "Acheter"], ["sell", "Vendre"]], "buy", (k) => { ui.buy.hidden = k !== "buy"; ui.sell.hidden = k !== "sell"; }, "tr-side");
  ui.kind = choice("Type d'ordre", KINDS.map((k) => [k.id, k.name, k.help]), T.kind, (k) => {
    T.kind = k;
    const now = B.sheet && B.sheet.price;                // un cours de départ, à corriger
    if (now && k.includes("limite") && !T.limit) T.limit = writePx(now * (k === "limite" ? 0.99 : 1.012));
    if (now && k.startsWith("stop") && !T.trigger) T.trigger = writePx(now * 1.01);
    fill();
    touch();
  }, "tr-kinds");
  ui.help = el("p", "sub", "");
  ui.limit = input("limit", "Cours");
  ui.trigger = input("trigger", "Cours");
  ui.by = choice("Calculer la somme", [["amount", "Somme"], ["risk", "Risque"]], T.by, (k) => { T.by = k; touch(); });
  ui.amount = input("amount", "USDT");
  ui.risk = input("risk", "%");
  ui.stop = input("stop", "Cours, ou 5 %", "text");
  ui.target = input("target", "Cours, 10 % ou 2R", "text");
  ui.trail = input("trail", "%");
  ui.stopFar = el("span", "sub num");
  ui.targetFar = el("span", "sub num");
  ui.tag = input("tag", "ex. cassure", "text");
  ui.tag.maxLength = 24;
  ui.note = el("textarea", "tr-text");
  ui.note.rows = 2;
  ui.note.maxLength = 500;
  ui.note.placeholder = "Pourquoi cet achat ? Vous le relirez dans votre bilan.";
  ui.note.addEventListener("input", () => { T.note = ui.note.value; });
  ui.byAmount = el("div", "tr-row");
  ui.byAmount.append(field("Somme à engager", ui.amount), el("div", "tr-quick"));
  ui.byAmount.lastChild.append(...SHARES.map((n) => button(`${n} %`, "chip", () => put("amount", bare(Math.floor((B.view ? B.view.account.free : 0) * n) / 100), ui.amount))));
  ui.byRisk = el("div", "tr-row");
  ui.byRisk.append(field("Part de la bourse risquée au stop", ui.risk), el("div", "tr-quick"));
  ui.byRisk.lastChild.append(...RISKS.map((n) => button(`${bare(n)} %`, "chip", () => put("risk", bare(n), ui.risk))));
  ui.bot = button("", "chip", () => put("stop", `${nf(1).format(B.sheet.row.stop_pct)} %`, ui.stop));
  const stops = el("div", "tr-quick"), goals = el("div", "tr-quick");
  stops.append(ui.bot, ...["5 %", "10 %"].map((x) => button(x, "chip", () => put("stop", x, ui.stop))));
  goals.append(...REWARDS.map((x) => button(`${bare(x)}R`, "chip", () => put("target", `${bare(x)}R`, ui.target))));
  ui.linked = check("Un seul des deux : l'autre ordre de cette valeur s'annule si celui-ci s'exécute", false, (on) => { T.linked = on; });
  ui.recap = el("div", "tr-recap");
  ui.recap.setAttribute("aria-live", "polite");
  ui.go = button("Acheter", "btn tr-go", () => send());
  ui.go.disabled = true;
  ui.buy.addEventListener("submit", (e) => { e.preventDefault(); if (!ui.go.disabled) send(); });
  const life = pick(LIVES, "", (v) => { T.life = v; });
  ui.buy.append(ui.kind, ui.help, field("Seuil d'achat", ui.trigger, target("trigger")), field("Limite d'achat", ui.limit, target("limit")),
    ui.by, ui.byAmount, ui.byRisk, field("Stop : vente si le cours tombe à", ui.stop, target("stop"), ui.stopFar), stops,
    field("Objectif : vente si le cours monte à", ui.target, target("target"), ui.targetFar), goals,
    fold("tr:more", "Stop suiveur, validité, note", field("Stop suiveur, à cette distance du plus haut", ui.trail), field("Validité de l'ordre", life), field("Étiquette", ui.tag), field("Note", ui.note)),
    ui.linked, ui.recap, ui.go);
  const box = card("Passer un ordre", ui.quote, side, ui.buy, ui.sell, fold("tr:about", "Cette valeur : règle du bot, frais, accès", ui.about));
  box.classList.add("tr-ticket");
  box.querySelector(".card-head").append(el("span", "tag held", "argent fictif"));
  host.append(box);
  ui.side = side;
  fill();
  accord();
}
export function start(host) { build(host); }
export function open(kind) {                             // raccourcis : acheter, vendre
  ui.side.choose(kind);
  ui.buy.hidden = kind !== "buy";
  ui.sell.hidden = kind !== "sell";
  (kind === "buy" ? ui.amount : ui.sell).focus();
}

follow("fiche", (s) => {
  if (!ui.quote) return;
  sheet(s);
  sales();
  touch(0);
});
follow("valeur", () => {                                 // une autre valeur : ses cours ne sont pas ceux de la précédente
  if (!ui.quote) return;
  Object.assign(T, { limit: "", trigger: "", stop: T.stop.includes("%") ? T.stop : "", target: /[%rR]/.test(T.target) ? T.target : "", kind: "marche", linked: false });
  B.draft = null;
  fill();
  accord();
});
follow("bourse", () => { if (ui.quote) { sales(); accord(); } });
// Un niveau déplacé (ou choisi) sur le graphique.
follow("niveau", ({ name, price, kind }) => {
  if (kind) { T.kind = kind; ui.side.choose("buy"); ui.buy.hidden = false; ui.sell.hidden = true; }
  T[name] = writePx(price);
  if (name === "trigger" && !T.kind.startsWith("stop")) T.kind = "stop";
  if (name === "limit" && !T.kind.includes("limite")) T.kind = "limite";
  fill();
  touch();
});
