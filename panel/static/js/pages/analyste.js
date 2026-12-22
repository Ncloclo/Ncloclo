// Panneau TrendGuard, page « Analyste » (trendguard/analyste.py) : la méthode
// du prompt système TrendGuard v1.2 appliquée chaque jour aux 17 matières
// premières : régime, conseil d'experts, probabilité, invalidation, audit
// contradictoire ; chaque analyse est notée à son échéance (post-mortem), les
// prévisions d'entraînement donnent la calibration. La partie IA s'allume
// quand une IA est configurée et activée. Information seulement : aucun ordre.

import { $, $$, api, el, fdate, ftime, nf, table } from "../core.js";
import { register } from "../navigation.js";

const FILTERS = [["all", "Toutes"], ["signal", "Alertes et surveillance"], ["energie", "Énergie"],
  ["metaux", "Métaux"], ["agricole", "Agriculture"]];
const REGIME = { tendance_haussiere: "tendance haussière", tendance_baissiere: "tendance baissière",
  range: "range (sans direction)", volatilite_haute: "volatilité haute", choc: "choc" };
const STATUS = { alerte: ["warn", "Alerte"], surveillance: ["watch", "Surveillance"], rien: ["muted", "Rien"],
  suspendu: ["down", "Suspendu"] };
const EXPERTS = { technique: "Technique", quant: "Quant", macro: "Macro", fondamental: "Fondamental",
  saisonnier: "Saisonnier", positionnement: "Positionnement", climat: "Climat", geopolitique: "Géopolitique" };
const DOMAIN = { metaux_precieux: "métaux précieux", metaux_industriels: "métaux industriels", energie: "énergie",
  agricole: "agriculture" };
let filter = "all", DATA = null;
const pct = (v) => (v == null ? "—" : nf(0).format(v * 100) + " %");
const price = (v) => (v == null ? "—" : nf(Math.abs(v) >= 100 ? 2 : 4).format(v));

const sec = el("section", "page analyst-page");
sec.id = "page-analyst";
sec.dataset.title = "Analyste des matières premières";

(function build() {
  const head = el("div", "card"), top = el("div", "card-head"), kpis = el("div", "kpis market-kpis");
  top.append(el("h2", "", "Analyste des matières premières"), el("span", "sub an-sub"));
  [["alert", "Alertes"], ["watch", "Surveillance"], ["done", "Épisodes notés"], ["train", "Prévisions d'entraînement"]]
    .forEach(([key, label]) => {
      const box = el("div", "kpi");
      box.dataset.akpi = key;
      box.append(el("span", "label", label), el("strong", "num", "—"), el("span", "sub", ""));
      kpis.append(box);
    });
  head.append(top, el("p", "hint", "La méthode du prompt TrendGuard v1.2, appliquée chaque jour aux 17 matières premières : régime du marché, conseil d'experts, probabilité, niveau d'invalidation, trois raisons d'avoir tort. Chaque analyse est notée à son échéance, et le poids de chaque expert suit ses résultats. Information seulement : aucun ordre, la règle du bot ne change pas."), kpis);
  const list = el("div", "card"), lh = el("div", "card-head"), tools = el("div", "toolbar");
  lh.append(el("h2", "", "Les marchés"), el("span", "sub an-count"));
  const seg = el("div", "seg");
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", "Filtrer les marchés");
  FILTERS.forEach(([key, text]) => {
    const b = el("button", "", text);
    b.type = "button";
    b.dataset.afilter = key;
    b.setAttribute("aria-pressed", String(key === filter));
    seg.append(b);
  });
  tools.append(seg);
  list.append(lh, tools, el("div", "an-grid"));
  const calib = el("div", "card an-calib"), ch = el("div", "card-head");
  ch.append(el("h2", "", "Calibration"), el("span", "sub", "prévisions à 5 séances, notées par le code"));
  const curve = el("div", "table-wrap");
  curve.append(el("table", "an-curve"));
  calib.append(ch, el("p", "hint", "Chaque jour, une prévision par marché : « clôture plus haute dans 5 séances ? », avec sa probabilité. À l'échéance, l'issue est notée (score de Brier : 0 est parfait, 0,25 est le hasard). Une bonne calibration : quand l'analyste annonce 60 %, cela arrive environ 6 fois sur 10."), curve);
  const rel = el("div", "card"), rh = el("div", "card-head");
  rh.append(el("h2", "", "Relations entre marchés"), el("span", "sub", "mesurées sur 60 séances"));
  const relWrap = el("div", "table-wrap");
  relWrap.append(el("table", "an-rel"));
  rel.append(rh, el("p", "hint", "Les relations usuelles des fiches marchés, vérifiées sur les cours : une relation que la mesure contredit est signalée, et le macro-économiste cesse de s'en servir."), relWrap);
  const gaps = el("div", "card"), gh = el("div", "card-head");
  gh.append(el("h2", "", "Lacunes à combler"));
  gaps.append(gh, el("ul", "plain an-gaps"));
  const ia = el("div", "card"), ih = el("div", "card-head");
  ih.append(el("h2", "", "Avec une IA"));
  ia.append(ih, el("p", "sub an-ia"), el("p", "hint", "Avec une IA configurée (clé d'IA ou modèle local gratuit) et TG_ANALYSTE_IA=true dans .env, le prompt complet lui est envoyé : analyse rédigée, recherche, auto-formation, invention, examens. Ce qu'elle écrit en mémoire reste à l'essai et ne change jamais la règle du bot."));
  sec.append(head, list, calib, rel, gaps, ia);
  $("#pages").append(sec);
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("[data-afilter]");
    if (!b) return;
    filter = b.dataset.afilter;
    $$("[data-afilter]", sec).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    draw();
  });
})();

function keep(a) {
  if (filter === "signal") return a.statut === "alerte" || a.statut === "surveillance";
  if (filter === "metaux") return a.domaine.startsWith("metaux");
  if (filter === "all") return true;
  return a.domaine === filter;
}

function bar(v) {
  const box = el("span", "an-bar");
  if (v == null) { box.classList.add("off"); return box; }
  const fill = el("i", v >= 0 ? "up" : "down");
  fill.style.width = Math.round(Math.abs(v) * 50) + "%";
  fill.style[v >= 0 ? "left" : "right"] = "50%";
  box.append(fill);
  return box;
}

function card(a) {
  const c = el("article", "an-card " + a.statut);
  c.dataset.market = a.marche;
  const h = el("div", "an-head"), name = el("h3", "", a.nom);
  name.setAttribute("translate", "no");
  const [cls, label] = STATUS[a.statut] || STATUS.rien;
  const title = el("div", "an-title");
  title.append(name, el("span", "sub", DOMAIN[a.domaine] || ""));
  h.append(title, el("span", "tag " + cls, label));
  const line = el("p", "an-line");
  const arrow = a.direction === "haussier" ? "▲" : a.direction === "baissier" ? "▼" : "◆";
  line.append(el("strong", a.direction === "haussier" ? "up" : a.direction === "baissier" ? "down" : "", `${arrow} ${pct(a.probabilite)}`),
    " · ", el("span", "", REGIME[a.regime] || a.regime), " · ", el("span", "", `confiance ${a.confiance}`));
  const lv = a.niveaux || {};
  const levels = el("p", "sub");
  levels.textContent = lv.invalidation == null ? `cours ${price(a.prix)}`
    : `cours ${price(a.prix)} · invalidation ${price(lv.invalidation)} · objectifs ${lv.objectifs.map(price).join(" / ")}`;
  const ex = el("ul", "an-experts");
  Object.entries(a.avis_experts || {}).forEach(([k, v]) => {
    const li = el("li");
    li.append(el("span", "", EXPERTS[k] || k), bar(v), el("span", "num", v == null ? "—" : nf(2).format(v)));
    ex.append(li);
  });
  c.append(h, line, el("p", "an-sum", a.resume_humain), levels, ex);
  if (a.desaccords) c.append(el("p", "an-dispute", a.desaccords));
  const more = el("details", "an-more");
  more.append(el("summary", "", "Raisons d'avoir tort, à surveiller"));
  const ul = el("ul", "plain");
  (a.contre_arguments || []).forEach((t) => ul.append(el("li", "", "✗ " + t)));
  // Heure d'une annonce (« 2026-12-23T13:30 », en UTC) : dans l'heure de l'appareil.
  const when = (q) => (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(q) ? ftime(Date.parse(q + ":00Z") / 1000) : q);
  (a.a_surveiller || []).slice(0, 4).forEach((w) => ul.append(el("li", "", `◷ ${w.quoi}${w.quand ? " — " + when(w.quand) : ""}`)));
  if ((a.donnees_manquantes || []).length) ul.append(el("li", "sub", "Données manquantes : " + a.donnees_manquantes.join(", ")));
  more.append(ul);
  c.append(more);
  return c;
}

function draw() {
  if (!DATA) return;
  const rows = (DATA.analyses || []).filter(keep).sort((x, y) => (y.statut === "alerte") - (x.statut === "alerte") || y.probabilite - x.probabilite);
  $(".an-count", sec).textContent = `${rows.length} sur ${(DATA.analyses || []).length}`;
  $(".an-grid", sec).replaceChildren(...rows.map(card));
}

async function render() {
  DATA = await api("/api/analyste");
  const kpi = (key, v, sub) => {
    const box = $(`[data-akpi="${key}"]`, sec);
    box.querySelector("strong").textContent = v;
    box.querySelector(".sub").textContent = sub;
  };
  const names = (codes) => (DATA.analyses || []).filter((a) => codes.includes(a.marche)).map((a) => a.nom).slice(0, 3).join(", ");
  kpi("alert", String((DATA.alertes || []).length), names(DATA.alertes || []) || "aucune");
  kpi("watch", String((DATA.surveillance || []).length), names(DATA.surveillance || []) || "aucune");
  const b = DATA.bilan || {}, c = DATA.calibration || {};
  kpi("done", String(b.episodes_notes || 0), b.reussite == null ? "notés 4 semaines après chaque analyse" : `réussite ${pct(b.reussite)}, Brier ${nf(3).format(b.brier)}`);
  kpi("train", String(c.notees || 0), c.brier == null ? `${c.en_attente || 0} en attente` : `Brier ${nf(3).format(c.brier)} (hasard du marché ${nf(3).format(c.brier_base)})`);
  $(".an-sub", sec).textContent = DATA.last_close ? `séance du ${fdate(DATA.last_close)}` : `analyse du ${fdate(DATA.day)}`;
  draw();
  table($(".an-curve", sec), ["Annoncé", "Observé", "Prévisions"],
    (c.courbe || []).map((p) => ({ cells: [pct(p.annonce), pct(p.observe), String(p.n)] })), null,
    "Pas encore de prévision notée : les premières le seront 5 séances après la première analyse.", false);
  table($(".an-rel", sec), ["Relation", "Sens attendu", "Corrélation", "Mesure"],
    (DATA.relations || []).map((r) => ({
      cells: [`${r.de} → ${r.vers}`, r.sens === "inverse" ? "inverse" : "directe", nf(2).format(r.force),
        r.contredite ? "contredite" : "confirmée ou neutre"],
      cls: ["", "", "num", r.contredite ? "down" : "muted"],
    })), null, "Pas encore mesurées.", false);
  const gaps = DATA.lacunes || [];
  $(".an-gaps", sec).replaceChildren(...(gaps.length ? gaps.map((g) => el("li", "", `${g.sujet} (priorité ${g.priorite})`))
    : [el("li", "sub", "Aucune lacune ouverte.")]));
  const ia = DATA.ia || {};
  $(".an-ia", sec).textContent = `État : ${ia.etat || "aucune IA configurée"}` + (ia.derniere ? ` · dernière tâche : ${ia.derniere.tache} (${fdate(ia.derniere.le)})` : "");
}

register("analyst", render, 300);
