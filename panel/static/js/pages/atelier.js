// Panneau TrendGuard, page « Atelier » (panel/atelier.py) : apprendre au bot
// des fichiers (textes, documents, PDF, images, audio, vidéo), des textes et
// des leçons, lus sur ce PC sans aucune IA en ligne (trendguard/documents.py),
// et modifier son code dans un éditeur protégé (panel/editeur.py : ouvert sur
// ce PC seulement, fichiers du réel en lecture seule, contrôles, commit
// annulable). La règle de trading ne change jamais à cause d'un document.

import { $, api, el, ftime, nf, toast } from "../core.js";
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
    el("p", "sub", "Toutes les 20 minutes, le bot résume vos documents, cherche des cas semblables (Wikipédia, arXiv, YouTube), interroge les IA en ligne sur leurs seuls sujets, puis s'exerce. Ce qu'il rapporte du web et des IA est marqué « à vérifier »."),
    el("p", "at-learn-sum"), el("p", "sub at-learn-quiz"), el("p", "sub at-learn-day"),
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

  const grid = el("div", "grid-2"), left = el("div", "col"), right = el("div", "col");
  left.append(upload, note, lesson, search);
  right.append(learn, lib);
  grid.append(left, right);
  sec.append(intro, grid, code);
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
  $(".at-learn-quiz").textContent = `${L.questions} question(s) d'exercice, ${L.due} à revoir · réussite sur 7 jours : ${L.accuracy === null ? "—" : L.accuracy + " %"}`;
  $(".at-learn-day").textContent = `Aujourd'hui : ${L.web_today} lecture(s) du web · ${L.usd_today} $ dépensé(s) sur ${L.budget} $ · modèle local : ${L.local ? "oui" : "non"} · YouTube : ${L.youtube ? "oui" : "clé absente"} · IA en ligne : ${L.clouds.length ? L.clouds.join(", ") : "aucune (clé et prix à déclarer)"}`;
  $(".at-learn-log").replaceChildren(...L.log.map((x) => el("li", "sub", `${ftime(x.at)} · ${x.text}`)));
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
  V = await api("/api/atelier");
  renderLibrary();
  renderLearning();
  renderEditor();
  loadPaths().catch(() => { /* liste reprise au prochain rafraîchissement */ });
}

register("atelier", render, 15);
