// Panneau TrendGuard, page « Comptes » (docs/COMPTES.md) : le compte Démo (argent
// fictif), le compte Live relié à Binance, et le capital du bot, la somme que
// vous lui confiez dans l'un ou l'autre. Un seul des deux comptes est en service.
//
// Les boutons « Démo » et « Live » du haut ouvrent cette page sur leur compte ;
// un clic sur eux ne change jamais rien. Passer en Live demande que tout soit
// fait, puis une phrase recopiée. Les clés et les verrous de l'argent réel
// s'écrivent dans un terminal ou dans .env, jamais ici.

import { $, $$, api, button, card, countUp, el, fdate, flocal, fpct, fusd, nf, toast, verbatim } from "../core.js";
import { refreshStatus, S } from "../etat.js";
import { fold, grid, list, tagged } from "../formes.js";
import { register } from "../navigation.js";
import { own } from "../somme.js";

const NAMES = { paper: "Démo", live: "Live" };
const SURE_MS = 6000;                      // le temps de confirmer un geste qui ne se défait pas
let A = null, aimed = "", asking = null;   // dernière lecture ; compte demandé par un bouton du haut ; lecture de Binance en cours

// ---------- Petites formes ----------
const sum = (v) => (v == null ? "–" : `${nf(v === Math.round(v) ? 0 : 2).format(v)} USDT`);
const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
function facts(rows) {
  const dl = el("dl", "dl");
  rows.filter(Boolean).forEach(([name, value, cls]) => {
    const dd = el("dd", cls || "");
    dd.append(value);
    dl.append(el("dt", "", name), dd);
  });
  return dl;
}
// Un bouton dont le geste ne se défait pas : le premier clic demande confirmation, le second agit.
function sure(text, cls, question, run) {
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
async function act(path, body, btn) {
  if (btn) btn.disabled = true;
  try {
    const r = await api(path, { body });
    toast(r.message, "ok");
    if (r.accounts) { A = r.accounts; draw(); }
    await refreshStatus();
    return true;
  } catch (e) {
    toast(e.message, "err");
    return false;
  } finally {
    if (btn) btn.disabled = false;
  }
}
// Une somme à écrire et son bouton ; `question` : le bouton demande confirmation.
function sumLine(id, label, text, question, send) {
  const box = el("div", "toolbar ac-line"), lab = el("label", "tool-label", label), input = el("input", "ac-sum");
  input.id = id;
  input.type = "text";
  input.inputMode = "decimal";
  input.autocomplete = "off";
  input.placeholder = "USDT";
  lab.htmlFor = id;
  const go = question ? sure(text, "btn small", question, (b) => send(input.value, b)) : button(text, "btn small", () => send(input.value, go));
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") go.click(); });
  box.append(lab, input, go);
  return box;
}
function copyable(text) {
  const box = el("div", "ac-copy");
  box.append(verbatim("pre", "", text), button("Copier", "btn small ghost", async () => {
    try {
      await navigator.clipboard.writeText(text);
      toast("Copié.", "ok");
    } catch { toast("Copie impossible ici : sélectionnez le texte à la main.", "err"); }
  }));
  return box;
}

// ---------- Construction ----------
function wallet(id, title) {
  const c = card(title, el("strong", "big num", "—"), el("span", "sub ac-said"), el("span", "sub ac-local"), el("div", "ac-facts"));
  c.id = id;
  c.classList.add("wallet", "ac-wallet");
  c.querySelector(".card-head").append(el("span", "ac-badge"));
  return c;
}
(function build() {
  const sec = el("section", "page accounts-page"), three = el("div", "ac-three"), news = el("ul", "alert-list");
  sec.id = "page-accounts";
  sec.dataset.title = "Vos comptes";
  news.id = "ac-news";
  three.append(wallet("ac-demo", "Compte Démo"), wallet("ac-live", "Compte Live · Binance"), wallet("ac-bot", "Capital du bot"));
  const demo = card("Régler le compte Démo", el("div", "ac-body")), live = card("Passer en Live", el("div", "ac-body")), bot = card("Régler le capital du bot", el("div", "ac-body"));
  demo.id = "ac-demo-set";
  live.id = "ac-live-set";
  bot.id = "ac-bot-set";
  const pair = el("div", "grid-2 ac-pair");
  pair.append(demo, bot);
  sec.append(news, three, live, pair);
  $("#pages").append(sec);
})();

// ---------- Les trois comptes ----------
function fill(id, { badge, value, said, tone = "", local, rows }) {
  const c = $("#" + id), d = own();
  $(".ac-badge", c).replaceChildren(...(badge ? [badge] : []));
  if (value == null) $(".big", c).textContent = "—";
  else countUp($(".big", c), value, fusd);
  const line = $(".ac-said", c);
  line.textContent = said;
  line.className = "sub ac-said " + tone;
  const mine = $(".ac-local", c);
  mine.hidden = !(d && local != null);
  if (!mine.hidden) mine.textContent = "≈ " + flocal(d, local * d.rate);
  $(".ac-facts", c).replaceChildren(facts(rows));
}
const serving = (mode) => (A.mode === mode ? tagged(mode === "live" ? "down" : "held", "●", "en service") : null);
const gained = (x) => (x.gain == null ? "" : `${fpct(x.gain_pct)} depuis le départ (${sum(x.capital ?? x.entrusted)})`);
const toneOf = (v) => (v == null || Math.abs(v) < 0.005 ? "" : v > 0 ? "up" : "down");

function drawDemo(d) {
  if (d.unread) { fill("ac-demo", { badge: serving("paper"), said: d.unread, tone: "down", rows: [] }); return; }
  fill("ac-demo", { badge: serving("paper"), value: d.value, said: gained(d), tone: toneOf(d.gain), local: d.value, rows: [
    ["Départ", d.since ? `${sum(d.capital)}, le ${fdate(d.since)}` : sum(d.capital)],
    ["Libre", fusd(d.free)], ["Investi", `${fusd(d.invested)} · ${d.positions} position(s)`], ["Trades clos", String(d.trades)],
    ["Argent", "fictif : rien n'est acheté pour de vrai"]] });
}
function drawLive(l) {
  const a = l.account, badge = serving("live") || (l.ready ? tagged("up", "✓", "prêt") : tagged("muted", "–", "fermé"));
  if (!l.linked) { fill("ac-live", { badge, said: "Aucun compte Binance relié", rows: [["À faire d'abord", "relier votre compte, étape 1 ci-dessous"]] }); return; }
  if (!a) { fill("ac-live", { badge, said: "Lecture de votre compte Binance…", rows: [] }); return; }
  if (!a.ok) { fill("ac-live", { badge, said: a.why, tone: "down", rows: [["Lu", `à ${clock(a.at)}`]] }); return; }
  fill("ac-live", { badge, value: a.total, said: a.testnet ? "Testnet : argent fictif de Binance" : "Votre argent, chez Binance", local: a.total, rows: [
    ["Libre en USDT", fusd(a.free)],
    ...a.assets.filter((x) => x.asset !== "USDT").slice(0, 5).map((x) => [x.placed ? `${x.placed} placés (Earn)` : x.asset, fusd(x.value)]),
    a.assets.length + a.more > 6 && ["Autres monnaies", String(a.assets.length + a.more - 6)],
    a.unpriced > 0 && ["Sans cours en USDT", `${a.unpriced} monnaie(s), non comptée(s)`],
    ["Lu", `à ${clock(a.at)}`]] });
}
function drawBot() {
  const inLive = A.mode === "live", b = inLive ? A.live.bot : A.demo.bot, badge = tagged(inLive ? "down" : "held", "●", inLive ? "en Live" : "en Démo");
  if (!b) { fill("ac-bot", { badge, said: inLive ? "Connu dès que votre compte Binance est lu" : "", rows: [] }); return; }
  fill("ac-bot", { badge, value: b.value, said: gained(b), tone: toneOf(b.gain), local: b.value, rows: [
    ["Vous lui confiez", b.whole ? "tout le compte" : sum(b.cap)], ["Libre pour acheter", fusd(b.free)], ["Investi", fusd(b.invested)],
    ["Hors de sa portée", b.whole ? "rien" : fusd(b.outside)]] });
}

// ---------- Régler le compte Démo ----------
function demoSettings(d) {
  const out = [el("p", "hint", `Choisissez la somme avec laquelle vous vous entraînez : de ${sum(A.limits.demo[0])} à ${sum(A.limits.demo[1])}. Le compte habituel est de ${sum(A.limits.usual)}.`)];
  if (d.waiting) out.push(el("p", "ac-wait", `Un nouvel essai à ${sum(d.asked)} s'ouvrira dès que le bot aura redémarré.`));
  const change = sumLine("ac-demo-sum", "Somme du compte Démo", "Changer la somme", "Confirmer : nouvel essai", (v, b) => act("/api/accounts/demo", { sum: v }, b));
  $("input", change).value = String(d.asked);
  change.append(sure("Recommencer", "btn small ghost", "Confirmer : tout reprendre à zéro", (b) => act("/api/accounts/demo", { sum: d.asked, again: true }, b)));
  out.push(change, el("p", "sub", "Un nouvel essai commence à chaque fois. L'ancien est gardé ci-dessous, mais les soixante jours d'essai demandés avant le Live repartent de zéro."));
  if (A.sections != null && A.sections !== d.asked) {
    const p = el("p", "ac-sections", `Vos sections ont leur propre portefeuille fictif, de ${sum(A.sections)}.`);
    out.push(p, sure(`Lui donner ${sum(d.asked)} aussi`, "btn small ghost", "Confirmer : nouvel essai de vos sections",
      async (b) => { if (await act("/api/sections", { sections: {}, capital: d.asked }, b)) await render(); }));
  }
  if (d.past && d.past.length) {
    out.push(fold("ac:past", `Essais terminés (${d.past.length})`, grid(["Du", "Au", "Départ", "Trades", "Gains encaissés"], d.past.map((t) => [
      el("strong", "", fdate(t.start)), el("span", "", fdate(t.end)), el("span", "", sum(t.capital)), el("span", "", String(t.trades)),
      el("span", toneOf(t.realized), fusd(t.realized))]))));
  }
  return out;
}

// ---------- Régler le capital du bot ----------
function botSettings() {
  const d = A.demo, l = A.live, demo = d.unread ? null : d.bot, live = A.mode === "live";
  const out = [el("p", "hint", "Le capital du bot est la somme que vous lui confiez. Il n'achète qu'avec elle, plus ses gains et moins ses pertes ; au reste du compte, il ne touche jamais.")];
  if (demo) {
    const line = sumLine("ac-bot-demo", "En Démo", "Confier au bot", "Confirmer : nouvel essai", (v, b) => act("/api/accounts/demo", { capital: v }, b));
    $("input", line).value = demo.whole ? "" : String(demo.cap);
    line.append(sure("Tout le compte", "btn small ghost", "Confirmer : nouvel essai", (b) => act("/api/accounts/demo", { capital: 0 }, b)));
    out.push(line, el("p", "sub", demo.whole ? "En Démo, il dispose aujourd'hui de tout le compte." : `En Démo, il dispose de ${sum(demo.cap)}.`));
  }
  if (!A.here) return [...out, away()];
  const line = sumLine("ac-bot-live", "En Live", "Confier au bot", live ? "Confirmer cette somme" : "", (v, b) => act("/api/accounts/capital", { sum: v }, b));
  $("input", line).value = l.cap > 0 ? String(l.cap) : "";
  out.push(line, el("p", "sub", live && l.cap > 0 ? "Le compte Live est en service : d'ici, cette somme ne peut que baisser. Pour l'augmenter, écrivez TG_MAX_CAPITAL dans le fichier .env."
    : `En Live, ${sum(A.limits.live)} au moins. C'est de l'argent réel : ne confiez que ce que vous pouvez perdre.`));
  return out;
}
const away = () => el("p", "ac-wait", S && S.server ? "L'argent réel se règle seulement par votre tunnel SSH, depuis votre PC : d'ici, vous pouvez le voir, pas le changer."
  : "L'argent réel se règle seulement sur l'ordinateur où tourne le bot : d'ici, vous pouvez le voir, pas le changer.");

// ---------- Passer en Live ----------
const DONE = { true: ["up", "✓", "fait"], false: ["warn", "✗", "à faire"], null: ["muted", "…", "pas encore vérifié"] };
const mark = (ok) => tagged(...DONE[String(ok)]);
function stepRow(s) {
  const head = el("div", "ac-step"), out = [head];
  head.append(mark(s.ok), el("strong", "", s.label), el("span", "sub", s.detail));
  if (s.todo) out.push(el("p", "hint", s.todo));
  if (s.copy) out.push(copyable(s.copy));
  if (s.items && s.items.length) {
    out.push(fold("ac:gate", `Les ${s.items.length} conditions, une par une`, list(s.items, (x) => [mark(x.ok), " ", el("span", "", x.label), " ", el("span", "sub", x.detail)], "plain ac-gate")));
  }
  return out;
}
function liveSettings(l) {
  const live = A.mode === "live", steps = el("ol", "ac-steps");
  steps.append(...l.steps.map((s) => { const li = el("li"); li.dataset.step = s.key; li.append(...stepRow(s)); return li; }));
  const out = [el("p", "hint", live ? "Le compte Live est en service : le bot achète et vend avec votre argent, dans la limite du capital que vous lui confiez. Voici ce que le panneau vérifie."
    : "Le compte Live utilise votre argent. Il s'ouvre quand ces cinq étapes sont faites ; les deux gestes qui engagent votre argent, la clé et les verrous, restent les vôtres."), steps];
  if (!A.here) return [...out, away()];
  if (A.last && A.last.ok === null) return out;
  const box = el("div", "toolbar ac-line ac-go");
  if (live) {
    const back = sure("Revenir en Démo", "btn ghost", "Confirmer le retour en Démo", (b) => act("/api/accounts/switch", { to: "paper" }, b));
    box.append(back, el("span", "sub", l.positions ? `Le bot tient ${l.positions} position(s) réelle(s) : le retour attend qu'elles soient vendues.` : "Aucune position réelle : le retour est possible."));
    return [...out, box];
  }
  const lab = el("label", "tool-label", `Recopiez « ${l.phrase} »`), input = el("input", "ac-phrase");
  const go = button("Passer en Live", "btn danger", () => act("/api/accounts/switch", { to: "live", phrase: input.value }, go));
  input.id = "ac-phrase";
  input.type = "text";
  input.autocomplete = "off";
  lab.htmlFor = input.id;
  input.disabled = go.disabled = !l.ready;
  box.append(lab, input, go);
  return [...out, box, el("p", "sub", l.ready ? "Le bot s'arrête en Démo, puis le panneau se rouvre en Live. Le bot attend alors votre clic sur AUTO."
    : "Fermé tant qu'une étape manque.")];
}

// ---------- La page ----------
function newsRow() {                       // l'issue du dernier changement de compte
  const x = A.last;
  if (A.example) return [["warn", "Démonstration du panneau : comptes et montants d'exemple, rien n'est lu chez Binance."]];
  if (!x) return [];
  const name = NAMES[x.to] || "";
  if (x.ok === null) return [["warn", `Passage au compte ${name} en cours : le bot finit son cycle, puis le panneau se rouvre seul.`]];
  if (x.ok === false) return [["crit", `Le passage au compte ${name}, demandé le ${fdate(x.at)}, n'a pas eu lieu. ${x.why}`]];
  return [["ok", `Compte ${name} mis en service le ${fdate(x.at)}.`]];
}
const typing = () => { const n = document.activeElement; return !!n && n.matches("#page-accounts input") && !n.disabled; };
let drawn = "";
function draw() {
  $("#ac-news").replaceChildren(...newsRow().map(([cls, text]) => el("li", cls, text)));
  drawDemo(A.demo);
  drawLive(A.live);
  drawBot();
  // Les réglages ne se redessinent que s'ils ont changé, jamais sous vos doigts.
  const now = JSON.stringify([A.mode, A.here, A.last, A.sections, A.limits, A.demo.asked, A.demo.waiting, A.demo.past, A.demo.unread, A.demo.bot && A.demo.bot.cap,
    A.live.steps, A.live.ready, A.live.cap, A.live.positions]);
  if (now === drawn || typing()) return;
  drawn = now;
  $("#ac-demo-set .ac-body").replaceChildren(...(A.demo.unread ? [el("p", "hint", A.demo.unread)] : demoSettings(A.demo)));
  $("#ac-live-set h2").textContent = A.mode === "live" ? "Votre compte Live" : "Passer en Live";
  $("#ac-live-set .ac-body").replaceChildren(...liveSettings(A.live));
  $("#ac-bot-set .ac-body").replaceChildren(...botSettings());
}
async function askBinance() {              // votre compte réel : une lecture chez Binance, par le serveur
  if (!A.live.linked || asking) return;
  asking = api("/api/accounts?real=1").then((a) => { A = a; draw(); }).catch(() => { /* la page reste lisible ; relu au prochain rafraîchissement */ });
  await asking;
  asking = null;
}
async function render() {
  A = await api("/api/accounts");
  draw();
  aim();
  askBinance();
}

// Les boutons du haut : ouvrir cette page sur leur compte.
function aim() {
  if (!aimed || !A) return;
  const target = $(aimed === "paper" ? "#ac-demo" : A.mode === "live" ? "#ac-live" : "#ac-live-set");
  aimed = "";
  target.scrollIntoView({ block: "start" });
  target.classList.add("aimed");
  setTimeout(() => target.classList.remove("aimed"), 2400);
}
$$("#mode-seg button").forEach((b) => b.addEventListener("click", () => {
  aimed = b.dataset.account;
  if (location.hash === "#accounts") aim(); else location.hash = "#accounts";
}));

register("accounts", render, 30);
