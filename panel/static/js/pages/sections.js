// Panneau TrendGuard, page « Sections » (docs/SECTIONS.md) : cryptos, devises,
// matières premières, indices, actions et obligations au même titre. La somme
// minimale selon le nombre de marchés (somme.js), votre choix (sections
// ouvertes, marchés, capital fictif), le portefeuille fictif qui le suit, et ce
// qu'il faut savoir avant d'acheter. L'essai du bot n'est jamais touché ici.

import { $, $$, api, button, card, el, fdate, flocal, fpct, fpx, fR, fusd, icon, nf, segGroup, table, toast, withLoader } from "../core.js";
import { baseline, COLORS, LIVE, makeChart, uniq } from "../charts.js";
import { register } from "../navigation.js";
import { openDetail } from "../detail.js";
import { buildSum, drawSum, estimate, held, ICONS, money, other, own, usable } from "../somme.js";

let D = null, draft = null;                // dernière lecture ; choix modifié, pas encore enregistré
let shown = "", series = null;             // marchés des cartes ; courbe du portefeuille fictif
const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`;
const nameOf = (id) => D.sections.find((s) => s.id === id).name;

// ---------- Choix ----------
const saved = () => ({ capital: D.capital, sections: Object.fromEntries(D.sections.map((s) => [s.id, { on: s.on, mode: s.mode, codes: s.codes }])) });
const wanted = () => draft || saved();
const opened = (c) => D.sections.map((s) => s.id).filter((id) => c.sections[id].on);
const allowed = (c, r) => c.sections[r.section].mode === "auto" || c.sections[r.section].codes.includes(r.code);
function edit(change) {
  const next = structuredClone(wanted());
  change(next);
  draft = JSON.stringify(next) === JSON.stringify(saved()) ? null : next;
  drawChoice();
}
// Ce que demande un choix : un marché dans chaque section ouverte, puis tous.
function minimum(c) {
  const ids = opened(c), rows = D.rows.filter((r) => allowed(c, r));
  return [1, Infinity].map((n) => {
    const got = estimate(rows, Object.fromEntries(ids.map((id) => [id, n])));
    return { total: got.pocket * ids.length, limit: got.limit };
  });
}
// « Prendre ce choix » du calcul : les marchés les moins exigeants de chaque section.
function take(got, capital) {
  edit((c) => {
    D.sections.forEach((s) => { c.sections[s.id].on = false; });
    got.parts.forEach((p) => {
      const every = p.codes.length === usable(D.rows.filter((r) => r.section === p.id)).length;
      c.sections[p.id] = { on: true, mode: every ? "auto" : "manual", codes: every ? [] : D.known[p.id].filter((k) => p.codes.includes(k)) };
    });
    c.capital = Math.max(D.bounds[0], capital);
  });
  $("#sx-choice").scrollIntoView({ behavior: "smooth" });
}

// ---------- Construction ----------
const line = (cls) => el("p", cls);
function kpi(key, label) {
  const box = el("div", "kpi");
  box.dataset.sx = key;
  box.append(el("span", "label", label), el("strong", "num", "—"), el("span", "sub"));
  return box;
}
function framed(id) {
  const wrap = el("div", "table-wrap"), node = el("table");
  node.id = id;
  wrap.tabIndex = 0;
  wrap.append(node);
  return wrap;
}
function listed(id, cls) {
  const ul = el("ul", cls);
  ul.id = id;
  return ul;
}
function part(id, title, ...cards) {
  const box = el("div", "page-part");
  box.id = id;
  box.append(el("h2", "page-section", title), ...cards);
  return box;
}

function choiceCard() {
  const tools = el("div", "toolbar"), group = el("div", "tool-group"), label = el("label", "tool-label", "Capital fictif, en USDT"), input = el("input", "sx-capital");
  input.type = "number";
  input.id = "sx-capital";
  label.htmlFor = input.id;
  input.addEventListener("input", () => { if (Number(input.value) > 0) edit((c) => { c.capital = Number(input.value); }); });
  input.addEventListener("blur", () => { input.value = wanted().capital; });
  group.append(label, input, el("span", "sub sx-capital-own"));
  tools.append(group, el("span", "sub sx-pockets"));
  const grid = el("div", "exchange-grid");
  grid.id = "sx-cards";
  const bar = el("div", "sx-bar"), acts = el("div", "sx-acts");
  bar.id = "sx-bar";
  bar.hidden = true;
  acts.append(button("Appliquer", "btn", apply), button("Annuler", "btn ghost", () => { draft = null; drawChoice(); }));
  bar.append(acts, line("sx-effect"));
  return card("Vos sections, au même titre",
    el("p", "hint", "Chaque section ouverte reçoit la même poche et suit la même règle. Ouvrez ou fermez une section, gardez tous ses marchés ou choisissez les vôtres. Argent fictif : l'essai du bot continue sur ses cryptos, à part."),
    tools, listed("sx-warnings", "alert-list"), grid, bar);
}

(function build() {
  const sec = el("section", "page sections-page"), kpis = el("div", "kpis market-kpis"), chart = el("div", "sx-chart");
  sec.id = "page-sections";
  sec.dataset.title = "Sections et somme minimale";
  chart.id = "sx-chart";
  kpis.append(kpi("equity", "Portefeuille fictif"), kpi("return", "Depuis le départ"), kpi("positions", "Positions"), kpi("minimum", "Somme minimale de votre choix"));
  const head = card("Toutes les sections, au même titre",
    el("p", "hint", "Cryptos, devises, matières premières, indices, actions et obligations : la même règle, une poche égale pour chacune, et votre choix. Argent fictif seulement."),
    listed("sx-messages", "alert-list"), kpis);
  head.querySelector(".card-head").append(el("span", "sub sx-day"));
  const wallet = card("Portefeuille fictif de vos sections", line("hint sx-trial"), chart, framed("sx-pockets"));
  const positions = card("Ses positions", framed("sx-positions"));
  const past = card("Essais terminés", framed("sx-past"));
  past.id = "sx-archives";
  sec.append(head, buildSum(take, () => { if (D) drawAll(); }), part("sx-choice", "Votre choix", choiceCard()),
    part("sx-wallet", "Portefeuille fictif", wallet, positions, past),
    part("sx-know", "Avant d'acheter pour de vrai", card("Où acheter chaque section", listed("sx-where", "ex-guide")), card("Ce que dit l'étude", listed("sx-study", "ex-guide"))));
  $("#pages").append(sec);
})();

// ---------- Une carte par section ----------
function marketRow(s, r) {
  const li = el("li"), pick = el("label", "check"), box = el("input"), top = el("div", "sx-mrow");
  box.type = "checkbox";
  box.dataset.code = r.code;
  box.disabled = !D.known[s.id].includes(r.code);
  box.addEventListener("change", () => edit((c) => {
    const row = c.sections[s.id], kept = new Set(row.mode === "auto" ? D.known[s.id] : row.codes);
    if (box.checked) kept.add(r.code); else kept.delete(r.code);
    c.sections[s.id] = { on: row.on, mode: "manual", codes: D.known[s.id].filter((k) => kept.has(k)) };
  }));
  pick.append(box, el("span", "", r.name));
  top.append(pick);
  if (r.signal) top.append(el("span", "tag watch", "signal"));
  else if (r.up) top.append(el("span", "tag up", "tendance"));
  top.append(el("strong", "num", r.need == null ? "–" : money(r.need)));
  li.append(top, el("span", "sub", r.need == null ? r.why
    : `${r.where} · stop à ${nf(1).format(r.stop_pct)} % · frais : ${nf(0).format(r.fees_pct)} % du risque`));
  return li;
}
function sectionCard(s) {
  const box = el("article", "exchange"), head = el("div", "ex-head"), title = el("h3", "sx-name"), sw = el("label", "switch"), check = el("input"), track = el("span", "track");
  box.dataset.section = s.id;
  title.append(icon(ICONS[s.id]), el("span", "", s.name));
  check.type = "checkbox";
  check.setAttribute("role", "switch");
  check.setAttribute("aria-label", `Ouvrir la section : ${s.name}`);
  check.addEventListener("change", () => edit((c) => { c.sections[s.id].on = check.checked; }));
  track.append(el("i"));
  sw.append(check, track);
  head.append(title, sw);
  const mode = segGroup("Marchés", [["auto", "Tous"], ["manual", "Je choisis"]], "sxmode", s.mode);
  $$("button", mode).forEach((b) => b.addEventListener("click", () => edit((c) => {
    const row = c.sections[s.id], before = saved().sections[s.id].codes;
    c.sections[s.id] = { on: row.on, mode: b.dataset.sxmode, codes: b.dataset.sxmode === "auto" ? before : row.codes.length ? row.codes : D.known[s.id].slice() };
    if (b.dataset.sxmode === "manual") fold.open = true;
  })));
  const fold = el("details", "vs-fold"), list = el("ul", "sx-markets");
  const none = button("Tout décocher", "btn ghost small", () => edit((c) => { c.sections[s.id] = { on: c.sections[s.id].on, mode: "manual", codes: [] }; }));
  list.append(...D.rows.filter((r) => r.section === s.id).map((r) => marketRow(s, r)));
  fold.append(el("summary", "", `Voir les ${s.followed} marchés`), none, list);
  box.append(head, mode, line("sx-fit"), line("sub sx-alone"), line("sub sx-today"), line("sub sx-study"), fold);
  const [then, since] = s.study, n = D.rows.filter((r) => r.section === s.id && r.signal).length;
  const signals = n ? plural(n, "signal d'achat", "signaux d'achat") : "aucun signal d'achat";
  box.querySelector(".sx-today").textContent = s.id !== "crypto" ? `Aujourd'hui : ${s.up} en tendance haussière, ${signals}.`
    : s.up ? `Aujourd'hui : achats ouverts, BTC au-dessus de sa moyenne de 150 jours ; ${signals}.` : "Aujourd'hui : achats fermés, BTC est sous sa moyenne de 150 jours.";
  box.querySelector(".sx-study").textContent = `Dans l'étude, par trade : ${fR(then)} en 2018-2022, ${fR(since)} depuis 2023.`;
  if (then < 0 && since < 0) box.querySelector(".sx-study").after(el("span", "tag warn note", "A perdu sur les deux périodes"));
  return box;
}

function drawCard(s, c, pocket) {
  const box = $(`[data-section="${s.id}"]`), row = c.sections[s.id];
  const mine = usable(D.rows.filter((r) => r.section === s.id && allowed(c, r))), last = mine[mine.length - 1];
  const can = mine.filter((r) => r.need <= pocket).length, fit = box.querySelector(".sx-fit");
  box.classList.toggle("off", !row.on);
  box.querySelector(".switch input").checked = row.on;
  $$("[data-sxmode]", box).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.sxmode === row.mode)));
  $$("[data-code]", box).forEach((x) => { x.checked = !x.disabled && (row.mode === "auto" || row.codes.includes(x.dataset.code)); });
  fit.textContent = !row.on ? "Section fermée : aucun achat." : !mine.length ? "Aucun marché achetable parmi ceux que vous avez cochés."
    : `Avec sa poche de ${held(pocket)} : ${can} ${can > 1 ? "marchés achetables" : "marché achetable"} sur ${mine.length}.`;
  fit.className = "sx-fit " + (!row.on ? "" : !can ? "down" : can < mine.length ? "warn" : "up");
  const [least, most] = mine.length ? [money(mine[0].need), money(last.need)] : [];
  box.querySelector(".sx-alone").textContent = !mine.length ? "" : least === most ? `Il lui faut ${least}, pour un marché ou pour tous.`
    : `Il lui faut ${least} pour un marché, ${most} pour tous ; le plus exigeant : ${last.name}.`;
}

function drawChoice() {
  const c = wanted(), ids = opened(c), pocket = ids.length ? c.capital / ids.length : 0, input = $("#sx-capital");
  [input.min, input.max] = D.bounds;
  if (document.activeElement !== input) input.value = c.capital;
  $(".sx-capital-own").textContent = other(c.capital, held);
  $(".sx-pockets").textContent = ids.length ? `${plural(ids.length, "poche", "poches égales")} de ${held(pocket)}` : "Aucune section ouverte";
  D.sections.forEach((s) => drawCard(s, c, pocket));
  const [one, all] = minimum(c), warnings = [];
  if (!ids.length) warnings.push(["warn", "Toutes les sections sont fermées : aucun portefeuille fictif ne tournera."]);
  else if (!one.total) warnings.push(["warn", "Aucun marché achetable dans ce choix."]);
  else if (c.capital < one.total) warnings.push(["crit", `Ce capital est trop petit : il faut au moins ${money(one.total)} pour pouvoir acheter dans chaque section ouverte.`]);
  else if (c.capital < all.total) warnings.push(["", `Assez pour acheter dans chaque section. Pour rendre tous vos marchés achetables, il faudrait ${money(all.total)} ; le plus exigeant : ${all.limit}.`]);
  else warnings.push(["ok", "Assez pour tous les marchés choisis, aux stops du jour."]);
  $("#sx-warnings").replaceChildren(...warnings.map(([cls, text]) => el("li", cls, text)));
  const fresh = c.capital !== D.capital || opened(c).join() !== opened(saved()).join();
  $("#sx-bar").hidden = !draft;
  $(".sx-effect").textContent = !ids.length ? "Le portefeuille fictif s'arrêtera ; son résultat est gardé."
    : fresh ? `Un nouvel essai s'ouvrira avec ${fusd(c.capital)} fictifs ; l'essai en cours est gardé avec son résultat.`
      : "L'essai en cours continue avec ces marchés, à partir de la prochaine clôture.";
  const box = $('[data-sx="minimum"]');
  box.querySelector("strong").textContent = one.total ? money(one.total) : "—";
  box.querySelector(".sub").textContent = one.total ? `${money(all.total)} pour tous vos marchés` : "";
}
async function apply() {
  const c = wanted();
  await withLoader("Enregistrement de votre choix…", async () => {
    try {
      D = await api("/api/sections", { body: { sections: c.sections, capital: c.capital } });
      draft = null;
      drawAll();
      toast("Choix enregistré.", "ok");
    } catch (e) {
      toast(e.message, "err");
    }
  });
}

// ---------- Portefeuille fictif ----------
function drawCurve(t) {
  const box = $("#sx-chart"), points = t ? t.curve : [];
  box.hidden = points.length < 2;
  if (box.hidden) return;
  if (!series) {
    const chart = makeChart(box, { handleScroll: false, handleScale: false, timeScale: { timeVisible: false } }, false), c = COLORS();
    if (!chart) return;
    series = chart.addBaselineSeries({ ...baseline(c.up, c.down), priceLineVisible: false, ...LIVE });
  }
  series.applyOptions({ baseValue: { type: "price", price: t.capital } });          // vert au-dessus du départ, rouge en dessous
  series.setData(uniq(points.map(([day, value]) => ({ time: day, value }))));
}
const tone = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");
function drawWallet() {
  const t = D.trial, d = own(), named = (ids) => ids.map(nameOf).join(", ");
  const told = (key, value, sub, cls = "") => {
    const box = $(`[data-sx="${key}"]`);
    box.querySelector("strong").textContent = value;
    box.querySelector("strong").className = "num " + cls;
    box.querySelector(".sub").textContent = sub;
  };
  told("equity", t ? fusd(t.equity) : "—", !t ? "" : d ? "≈ " + flocal(d, t.equity * d.rate) : `départ : ${fusd(t.capital)}`);
  told("return", t && t.until ? fpct(t.return_pct) : "—", t && t.btc_pct != null ? `BTC conservé : ${fpct(t.btc_pct)}` : "", t ? tone(t.return_pct) : "");
  told("positions", t ? String(t.positions.length) : "—", t ? plural(t.trades, "trade clos", "trades clos") : "");
  $(".sx-trial").textContent = !t ? "Aucune section ouverte : pas de portefeuille fictif en cours."
    : !t.until ? `Ouvert le ${fdate(t.start)} avec ${fusd(t.capital)} : première décision à la clôture de minuit UTC.`
      : `Ouvert le ${fdate(t.start)} avec ${fusd(t.capital)}, valeur au ${fdate(t.until)}. Pire baisse : ${fpct(t.drawdown_pct)}.`;
  drawCurve(t);
  table($("#sx-pockets"), ["Section", "Valeur", "Depuis le départ", "Positions", "Trades clos", "Somme des R"], (t ? t.pockets : []).map((p) => ({
    cells: [nameOf(p.section), fusd(p.equity), fpct(p.return_pct), String(p.positions), String(p.trades), fR(p.r)],
    cls: { 2: tone(p.return_pct), 5: tone(p.r) } })), null, "Pas encore de poche.", false);
  const positions = t ? t.positions : [];
  table($("#sx-positions"), ["Marché", "Section", "Achat", "Prix d'achat", "Cours", "Stop", "Résultat", "Part du capital"], positions.map((p) => ({
    key: p.key, cells: [p.name, nameOf(p.section), fdate(p.since), fpx(p.entry), fpx(p.price), fpx(p.stop), fpct(p.pnl_pct), `${nf(1).format(p.weight_pct)} %`],
    cls: { 6: tone(p.pnl_pct) } })), (key) => {
    const p = positions.find((x) => x.key === key);
    openDetail(p.section === "crypto" ? { kind: "asset", asset: p.code } : { kind: "market", code: p.code, title: p.name, label: p.name });
  }, "Aucune position : tout est en USDT.", false);
  $("#sx-archives").hidden = !D.archives.length;
  table($("#sx-past"), ["Période", "Sections", "Capital", "Résultat", "BTC conservé", "Trades clos"], D.archives.slice().reverse().map((a) => ({
    cells: [`${fdate(a.start)} → ${fdate(a.until)}`, named(a.sections), fusd(a.capital), fpct(a.return_pct), fpct(a.btc_pct), String(a.trades)],
    cls: { 3: tone(a.return_pct) } })), null, "", false);
}

// ---------- Ce qu'il faut savoir ----------
const WHERE = [
  "Cryptos : Binance, dès 5 USDT l'ordre, 0,1 % de frais à l'achat et à la vente.",
  "Or et la plupart des actions : des jetons de Binance (PAXG, bStocks), aux mêmes conditions. Les actions en jetons ne sont ouvertes que dans certains pays : à vérifier dans votre compte Binance.",
  "Indices, obligations, la plupart des matières premières, euro, livre et dollar australien : des fonds cotés à New York, achetés par fractions chez un courtier (de 1 à 5 $ l'ordre).",
  "Yen, franc suisse, dollars canadien et néo-zélandais : 0,01 lot au moins (1 000 unités) chez un courtier MetaTrader 5, sans levier. C'est ce qui demande le plus d'argent.",
  "Attention aux frais fixes : Binance Stocks prend au moins 0,35 $ par ordre. Sur un achat de 5 $, c'est 7 % à l'aller et autant au retour ; ils ne sont pas comptés ici.",
];
function drawKnow() {
  const [mine, crypto, btc] = ["pockets", "crypto", "btc"].map((k) => D.study_total[k].map(([year, drop]) => `${fpct(year, 1)} par an (pire baisse ${fpct(drop, 1)})`));
  $("#sx-where").replaceChildren(...WHERE.map((x) => el("li", "", x)));
  $("#sx-study").replaceChildren(...[
    `Une poche égale par section, sans les actions : ${mine[0]} en 2018-2022, ${mine[1]} depuis 2023.`,
    `Cryptos seules, la règle du bot : ${crypto[0]} en 2018-2022, ${crypto[1]} depuis 2023.`,
    `BTC conservé sans rien faire : ${btc[0]} en 2018-2022, ${btc[1]} depuis 2023.`,
    "Tout réunir n'a donc pas rapporté plus que les cryptos seules : les baisses ont été bien plus petites, le gain aussi. Les devises ont perdu sur les deux périodes.",
    `Étude jusqu'au ${fdate(D.study_end)} (docs/SECTIONS_ETUDE.md). Le passé ne garantit rien, et celui des actions est flatté : elles sont choisies parmi les plus grandes d'aujourd'hui.`,
  ].map((x) => el("li", "", x)));
}

// ---------- Affichage ----------
function messages() {
  const out = [];
  if (!D.rows.length && !D.error) out.push(["", "Pas encore de lecture : la première se fait dans le quart d'heure, bot en marche."]);
  if (D.error) out.push(["warn", `Dernière lecture ratée : ${D.error}.`]);
  if (D.unreadable) out.push(["warn", "Votre choix enregistré ne se lit pas : le dernier choix connu continue."]);
  if (D.pending) out.push(["", "Choix enregistré : le portefeuille fictif le suivra à la prochaine lecture, dans le quart d'heure, bot en marche."]);
  if (D.unread.length) out.push(["warn", `Cours non relus, le dernier connu est gardé : ${D.unread.join(", ")}.`]);
  if (D.minimum_error) out.push(["warn", `Ordres minimums de Binance non relus, les derniers connus servent : ${D.minimum_error}.`]);
  return out;
}
function drawAll() {
  const told = messages(), list = $("#sx-messages");
  list.hidden = !told.length;
  list.replaceChildren(...told.map(([cls, text]) => el("li", cls, text)));
  $(".sx-day").textContent = D.day ? `clôtures du ${fdate(D.day)}` : "";
  ["#sx-sum", "#sx-choice", "#sx-wallet"].forEach((id) => { $(id).hidden = !D.rows.length; });
  drawKnow();
  if (!D.rows.length) return;
  drawSum(D);
  drawWallet();
  // Les cartes ne se refont que si les marchés ont changé : une liste ouverte le reste.
  const now = JSON.stringify([D.rows, D.known, money(1000)]);
  if (now !== shown) $("#sx-cards").replaceChildren(...D.sections.map(sectionCard));
  shown = now;
  drawChoice();
}
register("sections", async () => { D = await api("/api/sections"); drawAll(); }, 300);
