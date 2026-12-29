// Panneau TrendGuard, page « Tableau de bord » : les six sections au même titre
// (six.js), vos deux portefeuilles côte à côte (celui de vos sections, fictif, et
// le capital du bot sur ses cryptos ; période et zoom de sa courbe : zoom.js), les
// chiffres clés, l'anticipation de la prochaine clôture pour toutes les valeurs,
// ce que pense le bot, les positions des deux portefeuilles et les alertes.

import { $, api, countUp, el, fage, fdate, fdur, flocal, fmax2, fpct, fpx, ftime, fusd, LWC, nf, prefs, up } from "../core.js";
import { buyMarkersOn, COLORS, LIVE, makeChart, trialChart, uniq } from "../charts.js";
import { refreshStatus, S } from "../etat.js";
import { register } from "../navigation.js";
import { openValue } from "../detail.js";
import { drawSix, thought } from "../six.js";
import { money, own } from "../somme.js";
import { coin, mixed, named, names, NOT_YET, readOverview, sectionOf, tone, UNREAD } from "../valeurs.js";
import { loadNews, renderTicker } from "./actualites.js";
import { showValues } from "./valeurs.js";
import { daysFor, TimeZoom, zoomBar } from "../zoom.js";

let dashChart = null, dashSeries = null, dashZoom = null;
let dashWin = prefs.get("window:dash", "1m");

// Courbe du capital : la période choisie (24 h… Tout) glisse avec le temps.
const equityDays = () => daysFor(dashWin, 30);
function mountDashChart() {
  dashChart = makeChart($("#d-equity-chart"), { handleScroll: false, handleScale: false, rightPriceScale: { visible: false }, timeScale: { visible: true } }, false, false);
  const c = COLORS();
  dashSeries = dashChart.addAreaSeries({ lineColor: c.accent, topColor: c.accent + "55", bottomColor: c.accent + "05", lineWidth: 2, priceLineVisible: false, ...LIVE });
  const bar = zoomBar(["1d", "7d", "1m", "3m", "all"]);
  $("#d-equity-side").append(bar.root);
  dashZoom = new TimeZoom(dashChart, bar.parts, {
    keys: ["1d", "7d", "1m", "3m", "all"], extend: true, interactive: false, win: dashWin,
    onWindow: (key) => {
      dashWin = key;
      prefs.set("window:dash", key);
      api(`/api/equity?days=${equityDays()}`).then(drawDashEquity).catch(() => { /* réessai au prochain rafraîchissement */ });
      return true;
    },
  });
  dashChart.timeScale().subscribeSizeChange(() => { if (!dashZoom.free) dashZoom.apply(); });
}
function drawDashEquity(eq) {
  if (!dashSeries) return;
  const pts = uniq(eq.points.map((p) => ({ time: p.t, value: p.v })));
  dashSeries.setData(pts);
  dashSeries.setMarkers(buyMarkersOn(pts, eq.buys, COLORS(), false, eq.sells));
  dashZoom.data(pts.map((p) => p.time));
}

// Capital dans votre monnaie (trendguard/devise.py), quelle qu'elle soit, et
// ce qu'un retrait complet donnerait, frais de change et impôt déduits.
function renderLocalMoney(d) {
  const node = $("#d-equity-local");
  if (!node) return;
  if (!d || !d.code || d.code === "USDT" || d.equity == null) { node.hidden = true; return; }
  const money = (v) => flocal(d, v);
  node.textContent = `≈ ${money(d.equity)} · retrait complet : ${money(d.withdraw_net)} nets `
    + `(${fpct(d.gain_net_pct, 1)}, frais de change ${nf(1).format(d.change_cost * 100)} %, `
    + `impôt ${nf(0).format(d.tax_rate * 100)} %)`;
  node.className = "sub " + (d.gain_net_pct >= 0 ? "up" : "down");
  node.hidden = false;
}

// ---------- Toutes les valeurs : chiffres et portefeuille de vos sections ----------
const drawTrial = trialChart($("#d-trial-chart"));
function facts(node, rows) {                 // libellé → valeur
  node.replaceChildren(...rows.flatMap(([k, v, cls]) => [el("dt", "", k), el("dd", cls || "", v)]));
}
function renderFictional(o) {
  const t = o.trial, d = own(), sub = $("#d-trial-sub"), local = $("#d-trial-local"), on = o.sections.filter((s) => s.on), entry = on.map((s) => s.entry);
  countUp($("#d-trial"), t ? t.equity : null, (v) => (v == null ? "—" : fusd(v)));
  sub.textContent = !t ? (on.length ? "S'ouvre à la prochaine lecture, bot en marche" : "Toutes les sections sont fermées")
    : !t.until ? `Ouvert le ${fdate(t.start)} : première décision à la clôture de minuit UTC` : `${fpct(t.return_pct)} depuis le ${fdate(t.start)}`;
  sub.className = "sub " + (t && t.until ? tone(t.return_pct) : "");
  local.hidden = !(t && d);
  if (t && d) local.textContent = "≈ " + flocal(d, t.equity * d.rate);
  drawTrial(t);
  const rows = t ? [["Positions", `${t.positions.length} (${t.trades} trade${t.trades > 1 ? "s" : ""} clos)`], ["Pire baisse", t.until ? fpct(t.drawdown_pct) : "–"],
    ["BTC conservé, même période", fpct(t.btc_pct), tone(t.btc_pct)]] : [];
  // Une poche égale par section ouverte : la plus exigeante fixe leur taille.
  if (entry.length && !entry.includes(null)) rows.push(["Somme minimale pour ces sections", money(Math.max(...entry) * entry.length)]);
  facts($("#d-trial-facts"), rows);
}
function renderValues(o) {
  const sum = (key) => o.sections.reduce((n, s) => n + s[key], 0), signals = mixed(o.sections.map((s) => s.signals)), rising = sum("rising"), falling = sum("falling"), held = (o.trial || {}).positions || [], bot = (S && S.positions) || 0;
  $("#d-all-sub").textContent = o.day ? `${nf(0).format(o.count)} valeurs · clôtures du ${fdate(o.day)}` : NOT_YET;
  drawSix(o);
  $("#d-up").textContent = o.day ? String(rising) : "—";
  $("#d-up").className = "num " + (rising > falling ? "up" : "");
  $("#d-up-sub").textContent = o.day ? `${falling} en baisse` : NOT_YET;
  $("#d-signals").textContent = o.day ? String(signals.length) : "—";
  $("#d-signals").className = "num " + (signals.length ? "up" : "");
  $("#d-signals-sub").replaceChildren(...(signals.length ? names(signals) : [document.createTextNode(o.day ? "aucun aujourd'hui" : NOT_YET)]));
  countUp($("#d-pos"), held.length + bot, (v) => String(Math.round(v)));
  $("#d-pos-sub").textContent = `${held.length} dans vos sections · ${bot} dans le capital du bot`;
  renderFictional(o);
}
$("#d-signals-card").addEventListener("click", () => showValues("signal"));
$("#d-up-card").addEventListener("click", () => showValues("up"));

// ---------- La page ----------
const NOTHING = { sections: [], trial: null, stake: [], error: "" };
async function renderDash() {
  if (!S) await refreshStatus();
  const newsP = loadNews().then((n) => { renderTicker(n); newsAlerts(n); }).catch(() => { /* bandeau : réessai au prochain rafraîchissement */ });
  const every = readOverview().then((o) => { renderValues(o); return o; }).catch(() => NOTHING);
  Promise.all([api("/api/anticipation"), every]).then(([f, o]) => renderAnticipation(f, o)).catch(() => { /* réessai au prochain rafraîchissement */ });
  if (!S) return;                       // état illisible : dit en haut de la page
  const [pos, eq, mind, all] = await Promise.all([api("/api/positions"), api(`/api/equity?days=${equityDays()}`), api("/api/reasoning"), every]);
  renderMind(mind, all);
  countUp($("#d-equity"), S.equity, fusd);
  const sub = $("#d-equity-sub");
  if (S.equity && S.start_equity) {
    const ch = (S.equity / S.start_equity - 1) * 100;
    sub.textContent = `${fpct(ch)} depuis le départ (${fusd(S.start_equity)})`;
    sub.className = "sub " + (ch >= 0 ? "up" : "down");
  } else sub.textContent = "Aucune décision encore prise";
  renderLocalMoney(S.devise);
  if (!dashChart && LWC) mountDashChart();
  drawDashEquity(eq);
  const account = $("#d-account");
  account.textContent = S.mode === "live" ? "LIVE" : "DÉMO";
  account.className = "badge " + (S.mode === "live" ? "live" : "paper");
  $("#d-universe").textContent = `${S.universe.length} cryptos`;
  $("#d-slots").textContent = `${S.positions} / ${S.max_positions} au plus, ${fmax2.format(S.risk_now_pct ?? S.risk_pct)} % du capital risqué par achat`;
  const reg = $("#d-regime");
  reg.textContent = S.regime_bull == null ? "—" : S.regime_bull ? "Haussier" : "Baissier";
  reg.className = S.regime_bull ? "up" : S.regime_bull === false ? "down" : "";
  const rd = (S.regime_detail || {}).texte;
  $("#d-regime-sub").textContent = (S.regime_bull ? "achats autorisés" : S.regime_bull === false ? "aucun achat, stops resserrés" : "") + (rd ? ` · ${rd}` : "");
  const dd = $("#d-dd");
  dd.textContent = S.drawdown_pct == null ? "—" : S.drawdown_pct < 0 ? fpct(S.drawdown_pct) : "Aucune";
  dd.className = "num " + (S.drawdown_pct < -10 ? "down" : "");
  $("#d-dd-sub").textContent = `arrêt d'urgence à −${nf(0).format(S.kill_drawdown_pct)} %`;
  $("#d-cycle").textContent = S.last_cycle_age_s == null ? "—" : "il y a " + fage(S.last_cycle_age_s);
  $("#d-cycle-sub").textContent = S.last_decision_day ? `décision : bougie du ${fdate(S.last_decision_day)}` : "";
  // Fraîcheur (étape 21) : une donnée ancienne n'est jamais montrée comme en direct.
  const fresh = (S.freshness || {}).cycle, badge = $("#d-fresh");
  if (badge) {
    badge.hidden = !fresh;
    if (fresh) {
      badge.textContent = fresh.label;
      badge.className = "badge fresh " + String(fresh.state).toLowerCase();
    }
  }
  const w = S.watch, wd = $("#d-watch");
  wd.textContent = !w ? "—" : w.sentiment > 0.2 ? "Positive" : w.sentiment < -0.2 ? "Négative" : "Neutre";
  wd.className = !w ? "" : w.sentiment > 0.2 ? "up" : w.sentiment < -0.2 ? "down" : "";
  $("#d-watch-sub").textContent = w ? (w.providers_total ? `${w.providers}/${w.providers_total} IA · ${fdate(w.day)}` : `mots-clés · ${fdate(w.day)}`) : "pas encore de rapport";

  renderHeld(all, pos.positions);

  await Promise.race([newsP, new Promise((r) => setTimeout(r, 800))]);
  const alerts = [];
  if (S.halted) alerts.push(["crit", `Arrêt d'urgence : ${S.halt_reason || ""}`]);
  if (S.state === "stopped") alerts.push(["warn", "Le bot est arrêté : cliquez sur AUTO pour reprendre l'automatisation."]);
  if (S.safe_mode && S.safe_mode.active) alerts.push(["warn", `Mode sûr : aucun achat (${S.safe_mode.reason || "demandé"}) ; les positions restent protégées et peuvent être vendues. Pour le lever : python trendguard_bot.py mode-sur off`]);
  const sup = (S.autonomy && S.autonomy.supervisor) || {};
  if (S.state === "restarting") alerts.push(["warn", "Le bot s'est arrêté sur une erreur : relance automatique en cours."]);
  else if (S.state === "running" && !sup.running && !S.demo) alerts.push(["warn", "Relance automatique inactive (bot lancé hors du panneau) : ARRÊTER puis AUTO pour l'activer."]);
  if (sup.running && sup.restarts > 0 && sup.last_exit) alerts.push(["warn", `Le bot s'est relancé seul ${sup.restarts} fois (dernière erreur le ${fdate(sup.last_exit.at)}).`]);
  const power = S.autonomy && S.autonomy.power;
  if (power && power.ac === false && power.battery_pct != null) alerts.push(["crit", `PC sur batterie (${power.battery_pct} %) : branchez le chargeur. Sur batterie, le PC se met en veille capot fermé, puis s'éteint, et le bot s'arrête.`]);
  const gap = S.uptime && S.uptime.recent;
  if (gap) alerts.push(["warn", `Le bot a été arrêté ${fdur(gap.end - gap.start)} (du ${ftime(gap.start)} au ${ftime(gap.end)}) : ${gap.text}. Il a repris et rattrapé les contrôles manqués.`]);
  S.alerts.filter((c) => c.enabled && c.last && !c.last.ok).forEach((c) => alerts.push(["warn", `Les alertes ${c.label} n'arrivent pas (dernier envoi raté le ${ftime(c.last.at)}) : voir Réglages ▸ Sécurité.`]));
  S.vetoes.forEach((v) => alerts.push(["crit", `${v.reason} : achats bloqués jusqu'au ${fdate(v.until)}`]));
  ((S.watch && S.watch.alerts) || []).forEach((a) => alerts.push(["warn", a]));
  if (all.error) alerts.push(["warn", `Marchés : dernière lecture ratée (${all.error}), derniers cours gardés.`]);
  if (pos.stale) alerts.push(["warn", "Cours Binance momentanément indisponibles : dernières valeurs affichées."]);
  NEWS_ALERTS.forEach(([i, held]) => alerts.push(["warn", el("span", "", "Actualité sensible sur"), " ", ...names(held), " ", el("span", "", held.length > 1 ? "(détenues) :" : "(détenue) :"), " ", el("span", "t-title", i.title)]));
  if (!alerts.length) alerts.push(["ok", "Aucune alerte. Tout est normal."]);
  $("#d-alerts").replaceChildren(...alerts.map(([k, ...said]) => {
    const li = el("li", k);
    li.append(...said);
    return li;
  }));
}

// ---------- Positions des deux portefeuilles, la plus gagnante d'abord ----------
const SHOWN = 12;
function heldRow({ r, pnl, whose }) {
  const node = el("div", "pos-row"), bar = el("div", "bar"), b = el("b"), k = Math.max(-1, Math.min(1, (pnl || 0) / 15)), name = el("span", "v-name");
  node.tabIndex = 0;
  node.setAttribute("role", "button");
  Object.assign(b.style, { left: k >= 0 ? "50%" : (50 + k * 50) + "%", width: Math.abs(k) * 50 + "%", background: k >= 0 ? "var(--up)" : "var(--down)" });
  bar.append(b);
  name.append(named(r), el("span", "sub", whose));
  node.append(name, bar, el("span", "num " + ((pnl || 0) >= 0 ? "up" : "down"), fpct(pnl, 1)));
  const open = () => openValue(r);
  node.addEventListener("click", open);
  node.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
  return node;
}
function renderHeld(o, bot) {
  const rows = [...((o.trial || {}).positions || []).map((p) => ({ r: p, pnl: p.pnl_pct, whose: sectionOf(p.section).name })),
    ...bot.map((p) => ({ r: coin(p.asset), pnl: p.pnl_pct, whose: "capital du bot" }))].sort((a, b) => (b.pnl || 0) - (a.pnl || 0));
  $("#d-positions").replaceChildren(...(rows.length ? rows.slice(0, SHOWN).map(heldRow) : [el("p", "empty", "Aucune position : tout est en USDT.")]));
  if (rows.length > SHOWN) $("#d-positions").append(el("p", "sub", `et ${rows.length - SHOWN} de plus dans la page Positions`));
}

// ---------- Anticipation : ventes et achats probables à la prochaine clôture ----------
let anticipKey = "";
const LISTED = 8;
const pctRound = (p) => (p == null ? "–" : `${Math.round(p * 100)} %`);
function probRow(cls, r, text, prob, chips, blocked = false) {
  const li = el("li", "a-row");
  const b = named(r, "button", "a-asset");
  b.type = "button";
  b.addEventListener("click", () => openValue(r));
  const bar = el("span", "a-bar " + (blocked ? "muted" : cls));
  const fill = el("i");
  requestAnimationFrame(() => { fill.style.width = Math.max(2, Math.round((prob || 0) * 100)) + "%"; });
  bar.append(fill);
  const info = el("span", "a-info");
  info.append(el("span", "", text));
  (chips || []).forEach((c) => info.append(el("span", "tag muted", c)));
  li.append(b, info, bar, el("strong", "a-prob " + (prob >= 0.5 && !blocked ? cls : ""), pctRound(prob)));
  return li;
}
const locked = (v) => (v == null ? [] : [`${v >= 0 ? "gain verrouillé" : "perte verrouillée"} ${fpct(v, 1)}`]);
// Les ventes possibles : positions de vos sections et du capital du bot, la plus menacée d'abord.
function sales(f, o) {
  return [...o.stake.map((p) => ({ r: p, stop: p.stop, left: p.left, prob: p.chance, chips: [sectionOf(p.section).name, ...locked(p.locked)] })),
    ...(f.ready ? f.sells : []).map((s) => ({ r: coin(s.asset), stop: s.stop, left: s.dist_pct, prob: s.prob, chips: ["capital du bot", ...locked(s.locked_pct)] }))]
    .sort((a, b) => (b.prob || 0) - (a.prob || 0)).slice(0, LISTED);
}
// Les achats possibles : la valeur la plus proche de chaque section ; pour les
// cryptos, celle que suit le bot, au cours du moment.
function purchases(f, o) {
  const out = [], none = [];
  o.sections.forEach((s) => {
    const b = s.id === "crypto" && f.ready ? f.buys[0] : null, near = s.near[0];
    if (b) out.push({ r: coin(b.asset), level: b.trigger, left: b.dist_pct, prob: b.prob, chips: [s.name, ...b.blocked], blocked: b.blocked.length > 0 });
    else if (near) out.push({ r: near, level: near.level, left: near.missing, prob: near.chance, chips: [s.name], blocked: false });
    else if (s.followed) none.push(s.name);
  });
  return [out.sort((a, b) => (b.prob || 0) - (a.prob || 0)), none];
}
function renderAnticipation(f, o) {
  $("#a-when").textContent = f.ready ? `dans ${fdur(f.hours_left * 3600)}` : "";
  $("#a-note").textContent = f.calibrated
    ? "Probabilités corrigées par l'expérience du bot : chaque prévision passée a été comparée à la clôture. Les règles ne changent pas : c'est la clôture qui décide."
    : "Probabilités indicatives, calculées avec l'agitation habituelle de chaque valeur. Les règles ne changent pas : c'est la clôture qui décide.";
  // Places : la limite de risque (budget / risque par achat) peut en laisser
  // moins que le plafond de positions ; on montre les deux, sans contradiction.
  const r = f.risk, g = f.ready ? f.regime : null;
  $("#a-risk").textContent = !f.ready ? "" : `Capital du bot : risque engagé ${nf(1).format(r.open_risk_pct || 0)} % / ${fmax2.format(r.budget_pct)} % · budget pour ${r.slots} position${r.slots > 1 ? "s" : ""} de plus (${r.max_positions} au plus)`;
  $("#a-regime").textContent = !g ? "" : g.bull_now
    ? `Cryptos, marché haussier : plus aucun achat si le bitcoin clôturait sous ${fpx(g.threshold)} $ (${fpct(g.dist_pct, 1)}, probabilité ${pctRound(g.prob_bear)}).`
    : `Cryptos, marché baissier : aucun achat tant que le bitcoin reste sous ${fpx(g.threshold)} $ (${fpct(g.dist_pct, 1)}).`;
  // Rafraîchissement sans changement visible : pas de nouvelle animation.
  // Le conseil sur le régime est déjà la ligne « Cryptos, marché… » ci-dessus : pas deux fois.
  const advice = (f.advice || []).filter((t) => t !== f.regime_tip), sells = sales(f, o), [buys, none] = purchases(f, o);
  const told = (x) => [x.r.key, Math.round((x.prob || 0) * 100), x.stop ?? x.level, Math.round(x.left * 10), x.chips];
  const key = JSON.stringify([sells.map(told), buys.map(told), none, advice]);
  if (key === anticipKey) return;
  // Première fois : entrée animée ; ensuite, mise à jour discrète.
  $("#d-anticip").classList.toggle("calm", anticipKey !== "");
  anticipKey = key;
  $("#a-sells").replaceChildren(...(sells.length ? sells.map((s) => probRow("down", s.r, `vente si < ${fpx(s.stop)} (${fpct(s.left, 1)})`, s.prob, s.chips))
    : [el("li", "empty", "Aucune position : rien à vendre.")]));
  // Achat bloqué (marché baissier, plafond…) : la cassure ne déclencherait pas d'achat.
  $("#a-buys").replaceChildren(...buys.map((b) => probRow("up", b.r, `${b.blocked ? "cassure" : "achat"} si > ${fpx(b.level)} (${fpct(b.left, 1)})`, b.prob, b.chips, b.blocked)),
    ...(none.length ? [el("li", "empty", `Rien à moins de 3 % d'un achat : ${none.join(", ")}.`)] : buys.length ? [] : [el("li", "empty", UNREAD)]));
  $("#a-advice").replaceChildren(...advice.map((t, i) => {
    const li = el("li", "", t);
    li.style.animationDelay = i * 80 + "ms";
    return li;
  }));
}
// Actualité sensible (piratage, retrait, régulation…) sur une valeur détenue, de toute section.
let NEWS_ALERTS = [];
function newsAlerts(n) {
  NEWS_ALERTS = n.items.filter((i) => i.alert).map((i) => [i, i.values.filter((v) => v.held)]).filter(([, held]) => held.length).slice(0, 3);
}

// Ce que pense le bot : une ligne par section, puis le détail de ses cryptos.
let mindKey = "", thoughtKey = "";
function renderMind(m, o) {
  const cur = m.current, held = o.stake, seen = JSON.stringify([o.sections, held.map((p) => p.key)]);
  if (seen !== thoughtKey) $("#d-thoughts").replaceChildren(...o.sections.map((s) => thought(s, held)));
  thoughtKey = seen;
  const lines = cur ? cur.lines : ["Pas encore de décision : le raisonnement s'affiche après la première clôture quotidienne (00:02 UTC)."];
  $("#d-mind-day").textContent = cur ? `bougie du ${fdate(cur.day)}` : "";
  const key = JSON.stringify([lines, m.pending, m.history.length]);
  if (key === mindKey) return;                // n'anime que ce qui change
  mindKey = key;
  $("#d-mind").replaceChildren(...lines.map((t, i) => {
    const li = el("li", "", t);
    li.style.animationDelay = i * 90 + "ms";
    return li;
  }));
  const chip = (cls, a, text, title) => {
    const b = el("button", "chip " + cls);
    b.type = "button";
    b.title = title || "";
    b.append(el("strong", "", up(a)), el("span", "", text));
    b.addEventListener("click", () => openValue(coin(a)));
    return b;
  };
  const chips = [
    ...((cur && cur.radar) || []).map((a) => {
      const x = (cur.assets && cur.assets[a]) || {};
      return chip("watch", a, `${fpct(x.breakout_gap_pct, 1)} avant la cassure`, x.text);
    }),
    ...m.pending.map((p) => chip("warn", p.asset, `achat différé · essai ${p.tries}`, p.reason)),
  ];
  $("#d-radar").replaceChildren(...chips);
  $("#d-radar").hidden = !chips.length;
  const hist = m.history.length ? m.history : [{ day: "", text: "Aucun historique pour l'instant." }];
  $("#d-mind-history").replaceChildren(...hist.map((h) => {
    const li = el("li");
    if (h.day) li.append(el("strong", "", fdate(h.day) + " · "));
    // Une phrase par nœud : chacune se traduit pour elle-même.
    h.text.split(/(?<=\.) (?=\p{Lu})/u).forEach((s, k) => li.append(...(k ? [" "] : []), document.createTextNode(s)));
    return li;
  }));
}

register("dash", renderDash, 15);
