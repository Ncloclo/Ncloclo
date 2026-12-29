// Panneau TrendGuard : état du bot (lu toutes les 5 s), barre du haut,
// bouton AUTO et achat en temps réel (événement « tg:achat »).

import { $, $$, UNREACHABLE, api, fpx, fusd, ripple, toast, up } from "./core.js";

export let S = null, lastOk = 0, nextDecisionAt = 0, statusErr = false;
// La panne que dit le panneau quand l'état du bot ne se lit pas ; "" sinon.
export let lost = "";
export async function refreshStatus() {
  const before = S && S.mode;
  try {
    S = await api("/api/status");
  } catch (e) {
    statusErr = true;
    if (e.message === UNREACHABLE) $("#updated").textContent = "Panneau injoignable";
    else if (e.message !== "connexion requise") showLost(e.message);
    return;
  }
  if (before && before !== S.mode) location.reload();            // l'autre compte est en service : rien de l'ancien ne reste affiché
  lastOk = Date.now();
  statusErr = false;
  nextDecisionAt = Date.now() + S.next_decision_s * 1000;
  showLost("");
  renderStatus();
  checkNewBuy();
}
// Le panneau répond, mais la base du bot ne se lit pas : dit en haut de chaque page, avec quoi faire.
function showLost(why) {
  const box = $("#lost");
  if (lost !== why) box.textContent = why;                      // relue toutes les 5 s, annoncée une fois
  box.hidden = !why;
  lost = why;
  if (!why) return;
  $("#updated").textContent = "";
  $("#st-pill").className = "pill stopped";
  $("#st-pill span").textContent = "État illisible";
  if (!S) $("#auto-sub").textContent = "Indisponible";
}
// Achat en temps réel : annonce, puis graphiques redessinés avec sa flèche.
let lastBuyKey = null;
function checkNewBuy() {
  const b = S.last_buy, key = b ? `${b.asset}|${b.date}` : "";
  if (lastBuyKey !== null && key && key !== lastBuyKey) {
    toast(`🟢 Achat en temps réel : ${up(b.asset)} à ${fpx(b.price)} USDT${b.cost ? ` (${fusd(b.cost)})` : ""}`, "ok");
    // Les pages concernées se redessinent (app.js) : l'état ne les connaît pas.
    document.dispatchEvent(new CustomEvent("tg:achat", { detail: b }));
  }
  lastBuyKey = key;
}
function renderStatus() {
  const pill = $("#st-pill"), btn = $("#auto-btn");
  const label = { running: "En marche", stopped: "Arrêté", starting: "Démarrage…", stopping: "Arrêt en cours…", restarting: "Relance automatique…" }[S.state] || S.state;
  pill.className = "pill " + (S.state === "running" ? "running" : S.state === "stopped" ? "stopped" : "pending");
  pill.querySelector("span").textContent = S.halted ? "Arrêt d'urgence" : label;
  $$("#mode-seg button").forEach((b) => b.setAttribute("aria-current", String(b.dataset.account === S.mode)));     // cliqués : pages/comptes.js
  const badge = $("#mode-badge");
  badge.hidden = !S.demo && !S.testnet;
  badge.textContent = S.demo ? "EXEMPLE" : "TESTNET";
  $("#brand-mode").textContent = S.demo ? "Démonstration" : S.mode === "live" ? "Compte Live : argent réel" : "Compte Démo : argent fictif";
  if (S.server && $("#where-badge").hidden) {                      // dit une fois : le bot ne change pas de machine en route
    $("#where-badge").hidden = false;
    $("#side-note").firstChild.nodeValue = "Données du bot sur votre serveur · cours Binance publics · graphiques ";
  }
  const running = S.state === "running" || S.state === "restarting", busy = S.state === "starting" || S.state === "stopping";
  btn.disabled = busy;
  btn.classList.toggle("is-running", running);
  btn.querySelector("use").setAttribute("href", running ? "#i-stop" : "#i-play");
  $("#auto-label").textContent = running ? "ARRÊTER" : "AUTO";
  $("#auto-sub").textContent = busy ? label : S.state === "restarting" ? "Relance après une erreur" : running ? "Automatisation en marche" : "Démarrer l'automatisation";
  btn.setAttribute("aria-label", running ? "Arrêter l'automatisation du bot" : "Démarrer l'automatisation du bot");
  $("#logout-btn").hidden = !S.password;
  renderBadge();
}
// Onglet Positions : celles du capital du bot et celles de vos sections.
let fictional = 0;
function renderBadge() {
  const n = ((S && S.positions) || 0) + fictional;
  $$('[data-badge="pos"]').forEach((badge) => {
    badge.textContent = String(n);
    badge.hidden = !n;
    badge.title = `${n} position${n > 1 ? "s" : ""} ouverte${n > 1 ? "s" : ""}`;
  });
}
export function countFictional(n) {
  fictional = n;
  renderBadge();
}
function confirmLive() {
  const dlg = $("#confirm");
  return new Promise((resolve) => {
    const done = (v) => { dlg.close(); resolve(v); };
    $("#confirm-yes").onclick = () => done(true);
    $("#confirm-no").onclick = () => done(false);
    dlg.oncancel = () => resolve(false);
    dlg.showModal();
  });
}
$("#auto-btn").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  ripple(ev, btn);
  if (!S) return;
  const running = S.state === "running" || S.state === "restarting";
  if (!running && S.mode === "live" && !S.demo && !(await confirmLive())) return;
  btn.disabled = true;
  try {
    const r = await api(running ? "/api/bot/stop" : "/api/bot/start", { body: {} });
    toast(r.message, r.ok ? "ok" : "err");
  } catch (e) {
    toast(e.message, "err");
  }
  await refreshStatus();
});
