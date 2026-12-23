// Panneau TrendGuard, carte « Ce que le bot étudie » de l'Atelier
// (trendguard/etude.py) : treize agents lisent, écoutent et regardent un
// fichier sur ce PC, vérifient chaque règle, la rejouent sur les données du
// bot et la jugent. Ici : leur parcours, les preuves, les résultats, les idées
// greffées une à une sur la règle du bot et leurs épreuves. Information
// seulement : rien ne change dans le bot depuis cette carte.

import { $, button, card, el, fdate, fpct, ftime, nf, verbatim } from "./core.js";

export const ICON = { texte: "📄", note: "📝", lecon: "🎓", document: "📃", tableur: "📊", diaporama: "📽️", pdf: "📕",
  page: "🌐", image: "🖼️", audio: "🎧", video: "🎬", autre: "📦", synthese: "🧠", web: "🌍", youtube: "▶️", avis_ia: "🤖" };
const STEP = { "fait": ["✓", "up"], "en cours": ["⏳", "watch"], "sauté": ["–", "muted"], "échec": ["✗", "down"], "en attente": ["·", "muted"] };
const RUN = { "en cours": "watch", "fini": "up", "erreur": "down", "interrompue": "warn" };
const VERDICT = { a_etudier: ["à étudier", "up"], ne_bat_pas: ["la règle du bot tient", "muted"], trop_peu: ["trop peu de trades", "warn"],
  non_testable: ["rien de testable", "warn"], hors_sujet: ["hors sujet", "muted"] };
const SIDES = [["telle_quelle", "Telle quelle"], ["avec_regime", "Avec le régime du bot"]];
const BY = { "motifs": "lue par motifs", "modèle local": "lue par le modèle local", "motifs et modèle local": "lue par motifs et par le modèle local", "bot": "stop du bot" };
const AGAINST = { "tient": ["up", "✓", "confirmée par le contradicteur"], "contestée": ["warn", "⚠", "contestée par le contradicteur"] };
const OPENED = new Set();                  // volets ouverts : gardés d'un rafraîchissement à l'autre
let seen = "";

// ---------- Petites formes ----------
function fold(key, title, ...children) {
  const d = el("details", "vs-fold");
  d.open = OPENED.has(key);
  d.addEventListener("toggle", () => { if (d.open) OPENED.add(key); else OPENED.delete(key); });
  d.append(el("summary", "", title), ...children);
  return d;
}
function tagged(cls, icon, text) {
  const t = el("span", "tag " + cls);
  t.append(icon + " ", el("span", "", text));
  return t;
}
const said = (text, cls = "vs-proof") => verbatim("p", cls, text);     // mots de la source : jamais traduits
function list(items, make, cls = "plain vs-rules") {
  const ul = el("ul", cls);
  ul.append(...items.map((x) => { const li = el("li"); li.append(...make(x)); return li; }));
  return ul;
}
function perf(row) {
  const d = el("div", "vs-cell");
  if (!row || row.cagr == null) { d.append(el("span", "sub", "—")); return d; }
  if (row.sur_un_an === false && row.total != null) {    // moins d'un an : le total, pas un rythme annuel extrapolé
    d.append(el("strong", "", fpct(row.total, 1) + " sur la période"), el("span", "sub", "baisse max " + fpct(row.baisse_max, 1)));
  } else {
    d.append(el("strong", "", "Calmar " + (row.calmar == null ? "—" : nf(2).format(row.calmar))),
      el("span", "", fpct(row.cagr, 1) + " par an"), el("span", "sub", "baisse max " + fpct(row.baisse_max, 1)));
  }
  if (row.trades != null) d.append(el("span", "sub", `${row.trades} trades`));
  return d;
}
function grid(head, lines) {                             // lines : [[première cellule, autres…], …]
  const wrap = el("div", "table-wrap"), t = el("table", "vs-table"), thead = el("thead"), tr = el("tr"), body = el("tbody");
  head.forEach((h) => { const th = el("th", "", h); th.scope = "col"; tr.append(th); });
  thead.append(tr);
  lines.forEach((cells) => {
    const row = el("tr");
    cells.forEach((c) => { const td = el("td"); td.append(c); row.append(td); });
    body.append(row);
  });
  t.append(thead, body);
  wrap.append(t);
  return wrap;
}

// ---------- Une étude ----------
function rules(items) {
  return list(items, (e) => {
    const head = el("div", "vs-rule"), out = [head], against = e.contre || {}, badge = AGAINST[against.avis];
    head.append(el("strong", "", e.texte), el("span", "sub", BY[e.par] || e.par));
    if (e.par !== "bot" && Object.values(e.dit).some((ok) => !ok)) head.append(el("span", "tag muted", "valeur usuelle"));
    if (e.fois > 1) head.append(el("span", "tag muted", `dite à ${e.fois} endroits`));
    if (badge) head.append(tagged(...badge));
    if (e.note) out.push(el("p", "sub", e.note));
    if (e.preuve) out.push(said(e.preuve));
    if (against.avis === "contestée") out.push(el("p", "sub", against.raison), said(`« ${against.citation} »`));
    (against.conditions || []).forEach((c) => out.push(el("p", "sub", "Condition que la source ajoute, non testée :"), said(c)));
    return out;
  });
}
function sheet(points) {
  const mark = (dit) => (dit === true ? ["up", "✓", "dit"] : dit ? ["warn", "~", "dit en partie"] : ["muted", "✗", "non dit"]);
  return list(points, (p) => {
    const out = [tagged(...mark(p.dit)), el("strong", "", p.nom)];
    if (p.detail) out.push(el("span", "sub", p.detail));
    return out;
  }, "plain vs-flags vs-sheet");
}
function alerts(items) {
  const ul = el("ul", "alert-list");
  items.forEach((a) => {
    const li = el("li", "warn"), title = el("strong");
    title.append("⚠ ", el("span", "", a.titre));
    li.append(title, el("p", "", a.detail));
    if (a.preuve) li.append(said(a.preuve));
    ul.append(li);
  });
  return ul;
}
function whole(r, minTrades) {                           // la stratégie entière, rejouée puis jugée
  const res = r.resultats, ref = r.reference, per = (r.periodes || []).map((p) => p.nom), out = [];
  const lines = Object.keys(res.telle_quelle.periodes).map((p) => [p, ...SIDES.map(([k]) => perf(res[k].periodes[p])), perf(ref.trendguard[p]), perf(ref.btc[p])]);
  Object.keys(res.telle_quelle.frais_doubles).forEach((p) => lines.push([`${p}, frais doublés`, ...SIDES.map(([k]) => perf(res[k].frais_doubles[p])), perf(ref.trendguard_frais_doubles[p]), perf(null)]));
  out.push(grid(["Période", ...SIDES.map((s) => s[1]), "TrendGuard", "BTC conservé"], lines));
  out.push(list(SIDES.filter(([k]) => (res[k] || {}).juge), ([k, name]) => {
    const j = res[k].juge, flag = (ok, text) => tagged(ok ? "up" : "muted", ok ? "✓" : "✗", text);
    return [el("strong", "", name), flag(j.assez_de_trades, `au moins ${minTrades} trades par période`),
      flag(j.bat_trendguard, `bat TrendGuard sur ${per[0]} et ${per[1]}`), flag(j.tient_frais_doubles, "tient avec des frais doublés")];
  }, "plain vs-flags"));
  const w = res.frais;
  if (w) out.push(el("p", "sub", `Frais et glissement aller-retour : ${nf(1).format(w.poids_median)} % du risque d'un trade en médiane (stop à ${nf(1).format(w.distance_mediane)} % du prix), ${nf(1).format(w.poids_serre)} % pour les stops les plus serrés ; TrendGuard : 4,6 %.`));
  return out;
}
function grafts(r) {                                     // chaque idée, greffée seule sur la règle du bot
  const g = r.greffes, names = Object.keys(g.reference || {});
  const bot = [el("strong", "", "Règle du bot"), ...names.map((n) => perf(g.reference[n])), ""];
  const lines = g.essais.map((x) => {
    const name = el("div", "vs-idea"), result = el("div", "vs-idea"), good = x.code === "a_etudier";
    name.append(el("strong", "", x.texte));
    if (Object.values(x.dit || {}).some((ok) => !ok)) name.append(el("span", "tag muted", "valeur usuelle"));
    result.append(el("span", good ? "up" : "sub", x.raison),
      fold(`${r.id}:${x.cle}`, `Épreuves réussies : ${x.epreuves.filter((t) => t.ok).length} sur ${x.epreuves.length}`,
        list(x.epreuves, (t) => [tagged(t.ok ? "up" : "muted", t.ok ? "✓" : "✗", t.nom), el("p", "sub", t.detail)])));
    return [name, ...names.map((n) => perf(x.periodes[n])), result];
  });
  return [grid(["Idée", ...names, "Résultat"], [bot, ...lines]),
    el("p", "sub", `${g.essayees} idée(s) essayée(s) en tout : marge exigée sur le Calmar de ${nf(0).format(g.marge)} %.`),
    el("p", "vs-verdict " + (g.verdict.code === "a_etudier" ? "up" : "muted"), g.verdict.texte)];
}
function details(r) {                                    // ce qui se lit à la demande
  const out = [];
  if (r.ecartees && r.ecartees.length) out.push(fold(r.id + ":drop", `Règles écartées (${r.ecartees.length})`,
    list(r.ecartees, (d) => [el("strong", "", d.regle), el("p", "sub", d.raison), ...(d.preuve ? [said(d.preuve)] : [])])));
  if (r.frames && r.frames.length) out.push(fold(r.id + ":frames", `Images lues (${r.frames.length})`, list(r.frames, (f) => {
    const parts = [el("strong", "", f.t || "image")];
    [["texte", "texte à l'écran"], ["vision", "vu par le modèle de vision"]].forEach(([k, what]) => { if (f[k]) parts.push(el("span", "sub", what), said(f[k])); });
    return parts;
  })));
  if (r.liens && r.liens.length) out.push(fold(r.id + ":links", `Idées dites aussi par d'autres sources (${r.liens.length})`,
    list(r.liens, (x) => [el("strong", "", x.texte), said(x.sources.join(", "), "sub"), el("p", "sub", x.raison)])));
  if (r.remarques && r.remarques.length) out.push(fold(r.id + ":rem", "Remarques du modèle local", ...r.remarques.map((t) => el("p", "sub", t))));
  if (r.notes && r.notes.length) out.push(fold(r.id + ":notes", "Notes", ...r.notes.map((t) => el("p", "sub", t))));
  return out;
}
function study(r, S) {
  const li = el("li", "at-item vs-one"), top = el("div", "at-item-top"), tags = el("span", "vs-tags"), done = r.status === "fini";
  const v = done && r.verdict && VERDICT[r.verdict.code], g = done && r.greffes;
  tags.append(el("span", "tag " + (RUN[r.status] || "muted"), r.status));
  if (v) tags.append(el("span", "tag " + v[1], v[0]));
  if (g && g.verdict.code === "a_etudier") tags.append(el("span", "tag up", "une idée à étudier"));
  top.append(verbatim("strong", "", `${ICON[r.kind] || "📄"} ${r.name}`), tags);
  li.append(top);
  const unit = Object.keys(r.unites || {}).sort((a, b) => r.unites[b] - r.unites[a])[0];
  li.append(el("p", "sub", ftime(r.at) + (unit ? ` · unité de temps dite : ${unit}` : "")));
  const steps = list(r.steps, (s) => {
    const [icon, cls] = STEP[s.status] || ["·", "muted"], out = [tagged(cls, icon, s.status), el("span", "", s.label)];
    if (s.detail) out.push(el("span", "sub", s.detail));
    return out;
  }, "plain vs-steps");
  li.append(done ? fold(r.id + ":steps", "Le parcours des agents", steps) : steps);
  if (r.error) li.append(el("p", "sub down", "Erreur : " + r.error));
  const add = (title, ...children) => li.append(el("h3", "sec-title", title), ...children), spec = r.spec;
  if (spec && spec.entree.length) add("Achat (toutes ensemble)", rules(spec.entree));
  if (spec && spec.sortie.length) add("Vente (la première qui se produit)", rules(spec.sortie));
  if (r.fiche) add("Ce qu'une stratégie complète doit dire", sheet(r.fiche));
  if (r.hors_liste && r.hors_liste.length) {
    const p = el("p", "vs-tags vs-outside");
    p.append(el("span", "sub", "Notions dites, non testées (hors de la liste fermée) :"), ...r.hors_liste.map((x) => el("span", "tag muted", x.nom)));
    li.append(p);
  }
  if (r.alertes && r.alertes.length) add("Alertes", alerts(r.alertes));
  if (r.resultats && r.reference) add("La stratégie entière, sur les données du bot", ...whole(r, S.min_trades));
  if (r.verdict) li.append(el("p", "vs-verdict " + ((v && v[1]) || "muted"), r.verdict.texte));
  if (r.greffes) add("Ses idées, greffées une à une sur la règle du bot", ...grafts(r));
  const more = details(r);
  if (more.length) { const acts = el("div", "at-acts"); acts.append(...more); li.append(acts); }
  return li;
}

// ---------- La file, la mémoire des idées, le suivi ----------
function overview(S) {
  const out = [], A = S.auto, I = S.ideas;
  if (A) {
    const state = !A.on ? "Étude automatique arrêtée (TG_ATELIER_ETUDE=false dans .env)."
      : A.waiting ? `Étude automatique : ${A.waiting} fichier(s) à regarder, un à la fois.` : "Étude automatique : aucun fichier en attente.";
    const p = el("p", "sub", state);
    if (A.on && A.why) p.append(" ", el("span", "", `En pause : ${A.why}.`));
    out.push(p);
  }
  if (I && I.count) {
    out.push(el("p", "sub", `${I.count} idée(s) de vos sources essayée(s) sur la règle du bot (${I.tried} avec les idées classiques) : marge exigée sur le Calmar de ${nf(0).format(I.margin)} %.`),
      fold("ideas", "Les idées les plus proches de l'exigence", list(I.best, (x) => [el("strong", "", x.texte), el("p", "sub", x.raison), said(x.sources.join(", "), "sub")])));
  }
  if (S.follow && S.follow.length) out.push(el("h3", "sec-title", "Idées suivies en argent fictif, sur des jours jamais vus"), list(S.follow, (x) => {
    const tag = !x.assez ? ["muted", "·", "trop tôt pour juger"] : x.tient ? ["up", "✓", "tient"] : ["warn", "⚠", "ne tient pas"];
    return [el("strong", "", x.texte), tagged(...tag),
      el("p", "sub", `Depuis le ${fdate(x.depuis)} (${x.jours} jours) : ${fpct(x.idee, 1)} ; règle du bot ${fpct(x.regle, 1)} ; BTC conservé ${fpct(x.btc, 1)}`)];
  }));
  return out;
}

export function studiesCard(post) {
  const c = card("Ce que le bot étudie",
    el("p", "sub", "Treize agents, sur ce PC, lisent, écoutent et regardent vos vidéos, audios, images et documents de trading. Chaque règle doit avoir sa preuve dans la source, puis résister au contradicteur. La stratégie est ensuite rejouée sur les données du bot, et chacune de ses idées est greffée, seule, sur la règle du bot. Ce qui réussit toutes les épreuves devient une proposition du Conseiller : rien ne change dans le bot sans étude reproductible et sans votre accord."),
    el("div", "vs-overview"));
  const acts = el("div", "row-end rep-actions");
  acts.append(button("Étudier toute la bibliothèque", "btn small ghost", () => post("/api/atelier/etudier", { tout: true })));
  c.append(acts, el("ul", "plain vs-list"));
  c.id = "at-studies";
  return c;
}
export function studyButton(e, S, post) {                // dans la bibliothèque ; null : rien à étudier
  if (!S || e.status !== "lu" || S.excluded.includes(e.kind)) return null;
  const b = button(S.busy === e.id ? "Étude en cours…" : "Étudier", "btn small ghost", async () => {
    const r = await post("/api/atelier/etudier", { id: e.id });
    if (r && r.ok) $("#at-studies").scrollIntoView({ block: "start" });
  });
  b.disabled = !!S.busy;
  return b;
}
export function renderStudies(S) {
  const box = $("#at-studies");
  box.hidden = !S;
  if (!S) return;
  const now = JSON.stringify(S);
  if (now === seen) return;                              // rien de neuf : volets et lecture gardés
  seen = now;
  $(".vs-overview", box).replaceChildren(...overview(S));
  $(".vs-list", box).replaceChildren(...(S.items.length ? S.items.map((r) => study(r, S))
    : [el("li", "sub", "Aucune étude : chargez une vidéo, un audio, une image ou un document de trading ; une fois lu, il est étudié tout seul, ou tout de suite avec « Étudier » dans la bibliothèque.")]));
}
