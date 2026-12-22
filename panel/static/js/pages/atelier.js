// Panneau TrendGuard, page « Atelier » (panel/atelier.py) : apprendre au bot
// des fichiers (textes, documents, PDF, images, audio, vidéo), des textes et
// des leçons, lus sur ce PC sans aucune IA en ligne (trendguard/documents.py),
// et modifier son code dans un éditeur protégé (panel/editeur.py : ouvert sur
// ce PC seulement, fichiers du réel en lecture seule, contrôles, commit
// annulable). La règle de trading ne change jamais à cause d'un document.
// Les agents vidéo (trendguard/video_strategie.py) comprennent la stratégie
// d'une vidéo chargée ici, la rejouent sur les données du bot et la jugent.

import { $, api, el, fpct, ftime, nf, toast } from "../core.js";
import { register } from "../navigation.js";

const ICON = { texte: "📄", note: "📝", lecon: "🎓", document: "📃", tableur: "📊", diaporama: "📽️", pdf: "📕",
  page: "🌐", image: "🖼️", audio: "🎧", video: "🎬", autre: "📦", synthese: "🧠", web: "🌍", youtube: "▶️", avis_ia: "🤖" };
const STATE = { "lu": "up", "en attente": "watch", "lecture en cours": "watch", "à relire": "warn", "erreur": "down", "vide": "warn" };
const TOOLS = [["pdf", "PDF"], ["ocr", "texte des images (RapidOCR)"], ["vision", "description des images (modèle local)"],
  ["whisper", "audio et vidéo (Whisper)"], ["ffmpeg", "piste son des vidéos (FFmpeg)"]];
let V = null, open = null;                 // vue du serveur ; fichier ouvert dans l'éditeur

const size = (b) => (b >= 1e9 ? nf(1).format(b / 1e9) + " Go" : b >= 1e6 ? nf(1).format(b / 1e6) + " Mo" : nf(0).format(Math.max(1, b / 1e3)) + " ko");
const field = (tag, id, label, attrs = {}) => {
  const wrap = el("label", "at-field"), input = el(tag);
  input.id = id;
  Object.assign(input, attrs);
  wrap.append(el("span", "tool-label", label), input);
  return wrap;
};
const button = (text, cls, onClick) => {
  const b = el("button", cls, text);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
};
const card = (title, ...children) => {
  const c = el("div", "card"), h = el("div", "card-head");
  h.append(el("h2", "", title));
  c.append(h, ...children);
  return c;
};

// ---------- Structure (construite une fois : les saisies restent) ----------
const sec = el("section", "page atelier-page");
sec.id = "page-atelier";
sec.dataset.title = "Atelier";

(function build() {
  const intro = card("Apprendre au bot et modifier son code",
    el("p", "hint", "Chargez des fichiers, écrivez des textes et apprenez des leçons à Rachelle : tout est lu sur ce PC, sans IA en ligne. Le code s'édite ici, protégé."),
    el("ul", "links at-notes"), el("p", "sub at-tools"));
  intro.id = "at-intro";

  const drop = el("label", "at-drop");
  const files = el("input");
  files.type = "file";
  files.multiple = true;
  files.id = "at-files-in";
  drop.append(el("strong", "", "Déposez vos fichiers ici, ou cliquez pour les choisir"),
    el("span", "sub", "Textes, Word, Excel, PowerPoint, PDF, pages web, images, audio, vidéo : 2 Go par fichier au plus."), files);
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (e) => { e.preventDefault(); sendAll([...e.dataTransfer.files]); });
  files.addEventListener("change", () => { sendAll([...files.files]); files.value = ""; });
  const upload = card("Charger des fichiers", drop,
    field("input", "at-up-note", "Note jointe (facultative)", { type: "text", maxLength: 500, placeholder: "ex. cours sur la gestion du risque" }),
    el("ul", "plain at-sending"));

  const note = card("Écrire un texte",
    field("input", "at-note-title", "Titre", { type: "text", maxLength: 120 }),
    field("textarea", "at-note-text", "Texte", { rows: 6 }),
    rowEnd(button("Garder ce texte", "btn small", saveNote)));

  const lesson = card("Apprendre une leçon à Rachelle",
    el("p", "sub", "Quand on lui pose cette question (ou une question très proche), Rachelle répond par votre réponse."),
    field("input", "at-lesson-q", "Question", { type: "text", maxLength: 1000 }),
    field("textarea", "at-lesson-a", "Votre réponse", { rows: 4 }),
    rowEnd(button("Apprendre", "btn small", saveLesson)));

  const search = card("Ce que le bot a retenu",
    el("p", "sub", "Posez une question : voici les passages de vos documents que Rachelle utiliserait."),
    rowTools(field("input", "at-q", "Question", { type: "search" }), button("Chercher", "btn small", runSearch)),
    el("div", "at-found"));
  $("#at-q", search).addEventListener("keydown", (e) => { if (e.key === "Enter") runSearch(); });

  const learn = card("Apprentissage continu",
    el("p", "sub", "Toutes les 20 minutes, le bot étudie un sujet de son programme de finance et de trading, résume vos documents, cherche des cas semblables (Wikipédia, arXiv, YouTube), interroge les IA en ligne sur leurs seuls sujets, puis s'exerce. Ce qu'il rapporte du web et des IA est marqué « à vérifier » et ne change jamais la règle de trading."),
    el("p", "at-learn-sum"), el("p", "sub at-learn-cursus"), el("p", "sub at-learn-quiz"), el("p", "sub at-learn-day"),
    el("ul", "plain at-learn-log"), rowEnd(button("Apprendre maintenant", "btn small", () => post("/api/atelier/cycle", {}))));
  learn.id = "at-learn";

  const lib = card("Bibliothèque", el("p", "sub at-sum"), el("ul", "plain at-list"));

  const code = card("Code source",
    el("p", "sub at-ed-state"),
    rowTools(field("input", "at-path", "Fichier", { type: "text", spellcheck: false, placeholder: "ex. trendguard/analyste.py" }),
      button("Ouvrir", "btn small ghost", openFile)),
    el("datalist"), el("p", "at-protected"),
    field("textarea", "at-code", "Contenu", { rows: 22, spellcheck: false, wrap: "off" }),
    field("input", "at-msg", "Ce que change cette modification", { type: "text", maxLength: 150 }),
    rowEnd(button("Contrôler et garder", "btn small", saveCode)),
    el("pre", "at-checks"), el("h3", "sec-title", "Dernières modifications"), el("ul", "plain at-history"));
  code.id = "at-code-card";
  $("datalist", code).id = "at-paths";
  $("#at-path", code).setAttribute("list", "at-paths");
  $("#at-path", code).addEventListener("keydown", (e) => { if (e.key === "Enter") openFile(); });
  const area = $("#at-code", code);
  area.setAttribute("translate", "no");
  area.addEventListener("keydown", (e) => {               // Tab : quatre espaces, pas le champ suivant
    if (e.key !== "Tab" || e.shiftKey || area.readOnly) return;
    e.preventDefault();
    area.setRangeText("    ", area.selectionStart, area.selectionEnd, "end");
  });

  const strat = card("Stratégies vues dans vos vidéos",
    el("p", "sub", "Sept agents, sur ce PC : l'oreille (transcription), l'œil (images, texte à l'écran, graphique), l'analyste (motifs et modèle local), le vérificateur (chaque règle doit avoir sa preuve dans la vidéo), le traducteur (briques testables d'une liste fermée, rien d'exécuté), le testeur (données et frais du bot) et le juge (règle fixée d'avance, face à TrendGuard et à BTC conservé). Le bot garde ce qu'il a compris dans sa bibliothèque ; une stratégie qui passe le juge devient une proposition du Conseiller. Rien ne change dans le bot sans étude et sans votre accord."),
    el("div", "vs-list"));
  strat.id = "at-strat";

  const advisor = card("Conseiller",
    el("p", "sub", "Posez une question : le bot cherche dans sa mémoire, sur le web et auprès des autres IA (elles ne reçoivent que votre question), puis fond le tout en une réponse détaillée, avec ses questions et ses recommandations."),
    field("textarea", "cs-q", "Votre question", { rows: 3, maxLength: 2000 }),
    rowEnd(button("Réponse approfondie", "btn small", askDeep)),
    el("p", "sub cs-job"), el("div", "cs-answer"),
    el("h3", "sec-title", "Questions du bot"), el("ul", "plain cs-questions"),
    el("h3", "sec-title", "Auto-diagnostic et propositions"),
    el("p", "sub", "Le bot s'examine (Ruff, échecs silencieux, frontières du réel, adresses Internet, apprentissage, dépôt). Il ne change jamais son code seul : vous validez, l'éditeur protégé contrôle et garde un commit annulable."),
    el("p", "sub cs-review-at"), rowEnd(button("Diagnostiquer maintenant", "btn small ghost", () => post("/api/conseiller/review", {}))),
    el("ul", "plain cs-proposals"));
  advisor.id = "cs-card";

  const grid = el("div", "grid-2"), left = el("div", "col"), right = el("div", "col");
  left.append(upload, note, lesson, search);
  right.append(learn, lib);
  grid.append(left, right);
  sec.append(intro, strat, advisor, grid, code);
  $("#pages").append(sec);
})();

function rowEnd(...items) {
  const r = el("div", "row-end rep-actions");
  r.append(...items);
  return r;
}
function rowTools(...items) {
  const r = el("div", "toolbar at-row");
  r.append(...items);
  return r;
}

// ---------- Bibliothèque ----------
function sendOne(file, note, li) {
  const bar = el("progress");
  bar.max = 1;
  bar.value = 0;
  li.append(bar);
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", `/api/atelier/upload?name=${encodeURIComponent(file.name)}&note=${encodeURIComponent(note)}`);
    x.setRequestHeader("X-TrendGuard", "1");
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => { if (e.lengthComputable) bar.value = e.loaded / e.total; };
    x.onload = () => {
      let d = {};
      try { d = JSON.parse(x.responseText); } catch { /* réponse vide */ }
      if (x.status === 200) resolve(d); else reject(new Error(d.error || `HTTP ${x.status}`));
    };
    x.onerror = () => reject(new Error("envoi interrompu"));
    x.send(file);
  });
}
async function sendAll(list) {
  if (!list.length) return;
  const note = $("#at-up-note").value.trim(), box = $(".at-sending");
  for (const f of list) {
    const li = el("li", "at-send");
    li.append(el("span", "", `${f.name} · ${size(f.size)}`));
    box.prepend(li);
    if (V && f.size > V.max_upload) { li.append(el("span", "sub down", " · trop volumineux (2 Go au plus)")); continue; }
    try {
      const r = await sendOne(f, note, li);
      li.append(el("span", "sub up", " · " + r.message));
    } catch (e) {
      li.append(el("span", "sub down", " · " + e.message));
      toast(`${f.name} : ${e.message}`, "err");
    }
  }
  await render();
}
async function post(path, body, okMsg) {
  try {
    const r = await api(path, { body });
    toast(r.message || okMsg, r.ok === false ? "err" : "ok");
    await render();
    return r;
  } catch (e) { toast(e.message, "err"); return null; }
}
async function saveNote() {
  const r = await post("/api/atelier/note", { title: $("#at-note-title").value, text: $("#at-note-text").value });
  if (r && r.ok) { $("#at-note-title").value = ""; $("#at-note-text").value = ""; }
}
async function saveLesson() {
  const r = await post("/api/atelier/lesson", { question: $("#at-lesson-q").value, answer: $("#at-lesson-a").value });
  if (r && r.ok) { $("#at-lesson-q").value = ""; $("#at-lesson-a").value = ""; }
}
async function runSearch() {
  const q = $("#at-q").value.trim(), out = $(".at-found");
  if (!q) return;
  try {
    const r = await api("/api/atelier/search?q=" + encodeURIComponent(q));
    const parts = [];
    if (r.lesson) parts.push(el("p", "at-lesson", `🎓 Leçon : ${r.lesson.answer}`));
    r.passages.forEach((p) => {
      const d = el("div", "at-passage");
      d.append(el("strong", "", `${ICON[p.kind] || "📄"} ${p.name}`), el("span", "sub", ` · ${nf(0).format(p.score * 100)} %`), el("p", "", p.text));
      parts.push(d);
    });
    if (!parts.length) parts.push(el("p", "sub", "Rien trouvé dans vos documents pour cette question."));
    out.replaceChildren(...parts);
  } catch (e) { toast(e.message, "err"); }
}
function item(e) {
  const li = el("li", "at-item"), top = el("div", "at-item-top");
  const st = el("span", "tag " + (STATE[e.status] || ""), e.status);
  top.append(el("strong", "", `${ICON[e.kind] || "📄"} ${e.name}`), st);
  const facts = [V.library.kinds[e.kind] || e.kind, e.size ? size(e.size) : null, ftime(e.added),
    e.passages ? `${e.passages} passage(s)` : null].filter(Boolean).join(" · ");
  li.append(top, el("p", "sub", facts));
  if (e.note) li.append(el("p", "sub", "Note : " + e.note));
  if (e.how) li.append(el("p", "sub", "Lu : " + e.how));
  if (e.url) {
    const a = el("a", "", e.url);
    a.href = e.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    li.append(a);
  }
  if (e.error) li.append(el("p", "sub down", e.error));
  const acts = el("div", "at-acts");
  if (e.status === "lu") {
    const d = el("details");
    d.append(el("summary", "", "Voir le texte retenu"));
    d.addEventListener("toggle", async () => {
      if (!d.open || d.querySelector("pre")) return;
      try {
        const t = await api("/api/atelier/text?id=" + e.id);
        const pre = el("pre", "at-text", t.text + (t.truncated ? `\n…(${nf(0).format(t.chars)} caractères en tout)` : ""));
        pre.setAttribute("translate", "no");
        d.append(pre);
      } catch (x) { toast(x.message, "err"); }
    });
    acts.append(d);
  }
  const S = V.strategies;
  if (S && e.status === "lu" && !S.excluded.includes(e.kind)) {
    const b = button(S.busy === e.id ? "Analyse en cours…" : "Analyser la stratégie", "btn small ghost", async () => {
      const r = await post("/api/atelier/strategie", { id: e.id });
      if (r && r.ok) $("#at-strat").scrollIntoView({ block: "start" });
    });
    b.disabled = !!S.busy;
    acts.append(b);
  }
  if (["à relire", "erreur", "vide"].includes(e.status)) acts.append(button("Relire", "btn small ghost", () => post("/api/atelier/retry", { id: e.id })));
  acts.append(button("Retirer", "btn small ghost", () => { if (confirm(`Retirer « ${e.name} » de la bibliothèque ?`)) post("/api/atelier/remove", { id: e.id }); }));
  li.append(acts);
  return li;
}
function renderLibrary() {
  const L = V.library;
  $(".at-notes").replaceChildren(...V.notes.map((n) => el("li", "", n)));
  if (!L) {
    $(".at-tools").textContent = "Atelier indisponible en démonstration.";
    $(".at-sum").textContent = "";
    $(".at-list").replaceChildren();
    return;
  }
  const t = L.tools;
  $(".at-tools").textContent = "Lecture sur ce PC : " + TOOLS.map(([k, label]) => `${t[k] ? "✓" : "✗"} ${label}`).join(" · ")
    + (TOOLS.some(([k]) => !t[k]) ? " — ce qui manque s'installe : docs/ATELIER.md." : "");
  const s = L.summary;
  $(".at-sum").textContent = s.count ? `${s.count} élément(s) · ${size(s.bytes)} · ${s.passages} passage(s) retenu(s)` : "Bibliothèque vide : chargez un premier fichier.";
  $(".at-list").replaceChildren(...L.items.map(item));
}

function renderLearning() {
  const L = V.learning, box = $("#at-learn");
  box.hidden = !L;
  if (!L) return;
  $(".at-learn-sum").textContent = `${L.documents} document(s) : ${L.understood} compris, ${L.researched} cherché(s) sur le web, ${L.asked} soumis aux IA`;
  const C = L.cursus || { total: 0, studied: 0, added: 0, next: null };
  $(".at-learn-cursus").textContent = `Programme de finance et de trading : ${C.studied} cours étudié(s) sur ${C.total} sujet(s), dont ${C.added} ajouté(s) par le bot · prochain : ${C.next || "—"}`;
  $(".at-learn-quiz").textContent = `${L.questions} question(s) d'exercice, ${L.due} à revoir · réussite sur 7 jours : ${L.accuracy === null ? "—" : L.accuracy + " %"}`;
  $(".at-learn-day").textContent = `Aujourd'hui : ${L.web_today} lecture(s) du web · ${L.usd_today} $ dépensé(s) sur ${L.budget} $ · modèle local : ${L.local ? "oui" : "non"} · YouTube : ${L.youtube ? "oui" : "clé absente"} · IA en ligne : ${L.clouds.length ? L.clouds.join(", ") : "aucune (clé et prix à déclarer)"}`;
  $(".at-learn-log").replaceChildren(...L.log.map((x) => el("li", "sub", `${ftime(x.at)} · ${x.text}`)));
}

// ---------- Stratégies vues dans vos vidéos (trendguard/video_strategie.py) ----------
const STEP = { "fait": ["✓", "up"], "en cours": ["⏳", "watch"], "sauté": ["–", "muted"], "échec": ["✗", "down"], "en attente": ["·", "muted"] };
const RUN = { "en cours": "watch", "fini": "up", "erreur": "down", "interrompue": "warn" };
const VERDICT = { a_etudier: ["à étudier", "up"], ne_bat_pas: ["la règle du bot tient", "muted"], trop_peu: ["trop peu de trades", "warn"], non_testable: ["rien de testable", "warn"] };
const SIDES = [["telle_quelle", "Vidéo telle quelle"], ["avec_regime", "Vidéo + régime du bot"]];
const BY = { "motifs": "lue par motifs", "modèle local": "lue par le modèle local", "motifs et modèle local": "lue par motifs et par le modèle local", "bot": "stop du bot" };
const OPENED = new Set();                  // volets ouverts : gardés d'un rafraîchissement à l'autre
let stratSig = "";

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
function rules(list) {
  const ul = el("ul", "plain vs-rules");
  list.forEach((e) => {
    const li = el("li"), head = el("div", "vs-rule");
    head.append(el("strong", "", e.texte), el("span", "sub", BY[e.par] || e.par));
    if (e.par !== "bot" && Object.values(e.dit).some((ok) => !ok)) head.append(el("span", "tag muted", "valeur usuelle"));
    li.append(head);
    if (e.note) li.append(el("p", "sub", e.note));
    if (e.preuve) { const q = el("p", "vs-proof", e.preuve); q.setAttribute("translate", "no"); li.append(q); }
    ul.append(li);
  });
  return ul;
}
function resultTable(r) {
  const res = r.resultats, ref = r.reference, wrap = el("div", "table-wrap"), t = el("table", "vs-table");
  const thead = el("thead"), head = el("tr"), tb = el("tbody");
  ["Période", ...SIDES.map((s) => s[1]), "TrendGuard", "BTC conservé"].forEach((h) => { const th = el("th", "", h); th.scope = "col"; head.append(th); });
  thead.append(head);
  const line = (name, cells) => {
    const tr = el("tr");
    tr.append(el("td", "", name));
    cells.forEach((c) => { const td = el("td"); td.append(c); tr.append(td); });
    tb.append(tr);
  };
  Object.keys(res.telle_quelle.periodes).forEach((p) => line(p, [...SIDES.map(([k]) => perf(res[k].periodes[p])), perf(ref.trendguard[p]), perf(ref.btc[p])]));
  Object.keys(res.telle_quelle.frais_doubles).forEach((p) => line(`${p}, frais doublés`, [...SIDES.map(([k]) => perf(res[k].frais_doubles[p])), perf(ref.trendguard_frais_doubles[p]), perf(null)]));
  t.append(thead, tb);
  wrap.append(t);
  return wrap;
}
function judgeFlags(r, minTrades) {
  const ul = el("ul", "plain vs-flags"), per = (r.periodes || []).map((p) => p.nom);
  SIDES.forEach(([k, name]) => {
    const j = (r.resultats[k] || {}).juge;
    if (!j) return;
    const li = el("li");
    li.append(el("strong", "", name),
      tagged(j.assez_de_trades ? "up" : "muted", j.assez_de_trades ? "✓" : "✗", `au moins ${minTrades} trades par période`),
      tagged(j.bat_trendguard ? "up" : "muted", j.bat_trendguard ? "✓" : "✗", `bat TrendGuard sur ${per[0]} et ${per[1]}`),
      tagged(j.tient_frais_doubles ? "up" : "muted", j.tient_frais_doubles ? "✓" : "✗", "tient avec des frais doublés"));
    ul.append(li);
  });
  return ul;
}
function strategy(r, S) {
  const li = el("li", "at-item vs-one"), top = el("div", "at-item-top"), tags = el("span", "vs-tags");
  tags.append(el("span", "tag " + (RUN[r.status] || "muted"), r.status));
  const v = r.verdict && VERDICT[r.verdict.code];
  if (v && r.status === "fini") tags.append(el("span", "tag " + v[1], v[0]));
  top.append(el("strong", "", `🎬 ${r.name}`), tags);
  li.append(top);
  const unit = Object.keys(r.unites || {}).sort((a, b) => r.unites[b] - r.unites[a])[0];
  li.append(el("p", "sub", ftime(r.at) + (unit ? ` · unité de temps dite : ${unit}` : "")));
  const ol = el("ol", "plain vs-steps");
  r.steps.forEach((s) => {
    const [icon, cls] = STEP[s.status] || ["·", "muted"], step = el("li", "vs-step");
    step.append(tagged(cls, icon, s.status), el("span", "", s.label));
    if (s.detail) step.append(el("span", "sub", s.detail));
    ol.append(step);
  });
  li.append(r.status === "fini" ? fold(r.id + ":steps", "Le parcours des agents", ol) : ol);
  if (r.error) li.append(el("p", "sub down", "Erreur : " + r.error));
  const spec = r.spec;
  if (spec && spec.entree.length) li.append(el("h3", "sec-title", "Achat (toutes ensemble)"), rules(spec.entree));
  if (spec && spec.sortie.length) li.append(el("h3", "sec-title", "Vente (la première qui se produit)"), rules(spec.sortie));
  if (r.alertes && r.alertes.length) {
    const ul = el("ul", "alert-list");
    r.alertes.forEach((a) => {
      const x = el("li", "warn"), title = el("strong");
      title.append("⚠ ", el("span", "", a.titre));
      x.append(title, el("p", "", a.detail));
      if (a.preuve) { const q = el("p", "vs-proof", a.preuve); q.setAttribute("translate", "no"); x.append(q); }
      ul.append(x);
    });
    li.append(el("h3", "sec-title", "Alertes"), ul);
  }
  if (r.resultats && r.reference) {
    li.append(el("h3", "sec-title", "Résultats sur les données du bot"), resultTable(r), judgeFlags(r, S.min_trades));
    const w = r.resultats.frais;
    if (w) li.append(el("p", "sub", `Frais et glissement aller-retour : ${nf(1).format(w.poids_median)} % du risque d'un trade en médiane (stop à ${nf(1).format(w.distance_mediane)} % du prix), ${nf(1).format(w.poids_serre)} % pour les stops les plus serrés ; TrendGuard : 4,6 %.`));
  }
  if (r.verdict) li.append(el("p", "vs-verdict " + ((v && v[1]) || "muted"), r.verdict.texte));
  const more = [];
  if (r.ecartees && r.ecartees.length) {
    const ul = el("ul", "plain vs-rules");
    r.ecartees.forEach((d) => { const x = el("li"); x.append(el("strong", "", d.regle), el("p", "sub", d.raison)); ul.append(x); });
    more.push(fold(r.id + ":drop", `Règles écartées (${r.ecartees.length})`, ul));
  }
  if (r.frames && r.frames.length) {
    const ul = el("ul", "plain vs-rules");
    r.frames.forEach((f) => {
      const x = el("li");
      x.append(el("strong", "", f.t));
      [["texte", "texte à l'écran"], ["vision", "vu par le modèle de vision"]].forEach(([k, what]) => {
        if (!f[k]) return;
        const p = el("p", "vs-proof", f[k]);
        p.setAttribute("translate", "no");
        x.append(el("span", "sub", what), p);
      });
      ul.append(x);
    });
    more.push(fold(r.id + ":frames", `Images lues (${r.frames.length})`, ul));
  }
  if (r.remarques && r.remarques.length) more.push(fold(r.id + ":rem", "Remarques du modèle local", ...r.remarques.map((t) => el("p", "sub", t))));
  if (r.notes && r.notes.length) more.push(fold(r.id + ":notes", "Notes", ...r.notes.map((t) => el("p", "sub", t))));
  if (more.length) { const acts = el("div", "at-acts"); acts.append(...more); li.append(acts); }
  return li;
}
function renderStrategies() {
  const S = V.strategies, box = $("#at-strat");
  box.hidden = !S;
  if (!S) return;
  const sig = JSON.stringify(S);
  if (sig === stratSig) return;                          // rien de neuf : volets et lecture gardés
  stratSig = sig;
  $(".vs-list").replaceChildren(...(S.items.length ? S.items.map((r) => strategy(r, S))
    : [el("p", "sub", "Aucune analyse : chargez une vidéo de trading (ou un document), attendez qu'elle soit lue, puis « Analyser la stratégie » dans la bibliothèque.")]));
}

// ---------- Conseiller ----------
let C = null;
async function askDeep() {
  const q = $("#cs-q").value.trim();
  if (!q) return;
  const r = await post("/api/conseiller/ask", { question: q });
  if (r && r.ok) $("#cs-q").value = "";
}
function section(sct) {
  const d = el("div", "cs-section");
  d.append(el("h3", "", sct.title));
  if (sct.note) d.append(el("p", "sub", "(" + sct.note + ")"));
  if (sct.text) d.append(el("p", "cs-text", sct.text));
  if (sct.items) {
    const ul = el("ul", "plain");
    sct.items.forEach((it) => {
      const li = el("li", "", it.text);
      if (it.url) {
        const a = el("a", "", " ↗");
        a.href = it.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        li.append(a);
      }
      ul.append(li);
    });
    d.append(ul);
  }
  return d;
}
function renderAnswer(a) {
  const box = el("div", "cs-one");
  box.append(el("p", "at-lesson", "❓ " + a.question));
  if (a.refused) { box.append(el("p", "", a.text)); return box; }
  a.sections.forEach((x) => box.append(section(x)));
  if (a.questions.length) box.append(section({ title: "Mes questions pour vous", items: a.questions.map((t) => ({ text: t })) }));
  if (a.recommendations.length) box.append(section({ title: "Recommandations", items: a.recommendations.map((t) => ({ text: t })) }));
  box.append(el("p", "sub", "Étapes : " + a.steps.join(" · ")));
  return box;
}
function renderAdvisor() {
  const box = $("#cs-card");
  box.hidden = !C || !!C.disabled;
  if (box.hidden) return;
  const job = C.jobs[0];
  $(".cs-job").textContent = !job ? "" : job.status === "en cours" ? `⏳ Je prépare la réponse à « ${job.question} »…`
    : job.status === "échec" ? "✗ " + job.error : "";
  $(".cs-answer").replaceChildren(...C.answers.slice(0, 3).map(renderAnswer));
  const sig = C.questions.map((q) => q.id).join(",");
  if ($(".cs-questions").dataset.sig !== sig) {            // réponse en cours de saisie : gardée
    $(".cs-questions").dataset.sig = sig;
    $(".cs-questions").replaceChildren(...(C.questions.length ? C.questions.map((q) => {
    const li = el("li", "at-item"), input = el("input");
    input.type = "text";
    input.maxLength = 1000;
    li.append(el("strong", "", q.text), el("p", "sub", q.why), input,
      button("Répondre", "btn small ghost", () => post("/api/conseiller/reply", { id: q.id, answer: input.value })));
    return li;
    }) : [el("li", "sub", "Aucune question en attente.")]));
  }
  $(".cs-review-at").textContent = C.review_at ? "Dernier diagnostic : " + ftime(C.review_at) : "Pas encore de diagnostic.";
  $(".cs-proposals").replaceChildren(...C.proposals.map((p) => {
    const li = el("li", "at-item"), top = el("div", "at-item-top");
    top.append(el("strong", "", p.title), el("span", "tag " + (p.status === "nouvelle" ? "watch" : "up"), p.status));
    li.append(top, el("p", "sub", `${p.kind} · ${p.why}`), el("p", "", p.advice));
    const acts = el("div", "at-acts");
    if (p.status === "nouvelle" && p.fix) acts.append(button("Appliquer", "btn small", () => { if (confirm(`Appliquer « ${p.title} » ? (contrôles, commit, annulable)`)) post("/api/conseiller/apply", { id: p.id }); }));
    if (p.path) acts.append(button("Ouvrir", "btn small ghost", () => { $("#at-path").value = p.path; openFile(); $("#at-code-card").scrollIntoView(); }));
    if (p.status === "nouvelle") acts.append(button("Écarter", "btn small ghost", () => post("/api/conseiller/dismiss", { id: p.id })));
    li.append(acts);
    return li;
  }));
}

// ---------- Code ----------
function renderEditor() {
  const E = V.editor, box = $("#at-code-card");
  $(".at-ed-state").textContent = E.enabled
    ? "Ouvert sur ce PC. Les fichiers qui gardent l'argent réel sont en lecture seule ; chaque modification est contrôlée (syntaxe, Ruff, tests du module), gardée par un commit et annulable. Le bot la prend en compte à son prochain démarrage."
    : "Fermé : " + E.reason + ".";
  box.querySelectorAll("input, textarea, button").forEach((x) => { x.disabled = !E.enabled; });
  if (E.enabled && open) $("#at-code").readOnly = open.protected;
  $(".at-history").replaceChildren(...E.history.map((h) => {
    const li = el("li", "at-hist");
    li.append(el("span", "", `${ftime(h.at)} · ${h.path} · ${h.message}`), el("span", "sub", ` · ${h.commit}${h.undone ? " · annulée" : ""}`));
    if (!h.undone && !h.undoes) li.append(button("Annuler", "btn small ghost", () => undo(h)));
    return li;
  }));
}
async function loadPaths() {
  if ($("#at-paths").childElementCount || !V.editor.enabled) return;
  const r = await api("/api/atelier/files");
  $("#at-paths").replaceChildren(...r.files.map((f) => { const o = el("option"); o.value = f.path; if (f.protected) o.label = "lecture seule"; return o; }));
}
async function openFile() {
  const path = $("#at-path").value.trim();
  if (!path) return;
  try {
    open = await api("/api/atelier/file?path=" + encodeURIComponent(path));
    $("#at-code").value = open.content;
    $("#at-code").readOnly = open.protected;
    $(".at-protected").textContent = open.protected ? "🔒 " + open.why : "";
    $(".at-checks").textContent = "";
  } catch (e) { toast(e.message, "err"); }
}
async function saveCode() {
  if (!open || open.protected) return toast("Ouvrez d'abord un fichier modifiable.", "err");
  const btn = $("#at-code-card .row-end .btn");
  btn.disabled = true;
  $(".at-checks").textContent = "Contrôles en cours (syntaxe, Ruff, tests du module)…";
  try {
    const r = await api("/api/atelier/save", { body: { path: open.path, content: $("#at-code").value, message: $("#at-msg").value, sha: open.sha } });
    $(".at-checks").textContent = [r.message, ...(r.checks || [])].join("\n");
    toast(r.message, r.ok ? "ok" : "err");
    if (r.ok && r.sha) { open.sha = r.sha; open.content = $("#at-code").value; $("#at-msg").value = ""; }
    await render();
  } catch (e) {
    $(".at-checks").textContent = e.message;
    toast(e.message, "err");
  }
  btn.disabled = false;
}
async function undo(h) {
  if (!confirm(`Annuler « ${h.message} » (${h.path}) ?`)) return;
  const r = await post("/api/atelier/undo", { id: h.id });
  if (r) $(".at-checks").textContent = [r.message, ...(r.checks || [])].join("\n");
  if (r && r.ok && open && open.path === h.path) await openFile();
}

async function render() {
  [V, C] = await Promise.all([api("/api/atelier"), api("/api/conseiller")]);
  renderLibrary();
  renderStrategies();
  renderLearning();
  renderAdvisor();
  renderEditor();
  loadPaths().catch(() => { /* liste reprise au prochain rafraîchissement */ });
}

register("atelier", render, 15);
