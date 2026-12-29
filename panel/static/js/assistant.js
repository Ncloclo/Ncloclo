// Panneau TrendGuard : Rachelle, la fenêtre de dialogue. Garde-fou côté
// navigateur : un secret collé ne quitte jamais la page. La réponse immédiate
// arrive d'abord ; quand la question le mérite, les agents du bot
// l'approfondissent (itineraire.js) : la réponse s'écrit sous vos yeux, chaque
// renvoi [1] mène à sa source. La conversation continue avec le modèle local
// de ce PC est dans dialogue.js.

import { $, api, el, lang, prefs, reduceMotion, sleep, t, verbatim, waitBase } from "./core.js";
import { followTurn, forget, setTalk, talking, warm } from "./dialogue.js";
import { currentCountry } from "./geo.js";
import { toEnglish } from "./i18n.js";
import { followJob } from "./itineraire.js";

// ---------- Assistant (fenêtre de dialogue) ----------
// Garde-fou côté navigateur : une clé, un mot de passe ou un code collés ne
// quittent jamais cette page (le serveur applique le même contrôle).
const CHAT = { history: [], loaded: false, busy: false, files: [] };
// La conversation récente envoyée avec la question : 6 messages, 600 signes
// chacun (le serveur n'en lit pas plus, et une requête est limitée à 32 Ko).
const recent = () => CHAT.history.slice(-6).map((h) => ({ role: h.role, text: String(h.text || "").slice(0, 600) }));
const MASK_TEXT = "🔒 Je suis désolée, j'ai masqué votre message : il semblait contenir une information secrète (clé, mot de passe ou code). Il n'a pas été envoyé. Si c'était une vraie clé ou un vrai mot de passe, je vous conseille de le révoquer : sur Binance, « Gestion des API » → supprimer la clé, puis créez-en une nouvelle avec la saisie masquée.";
// Réflexion de Rachelle : au moins le temps réglé (3 s), plus si la question
// et la réponse sont longues (jusqu'à 3 s de plus).
const thinkMs = (q, a) => {
  const base = waitBase();
  if (!base) return 0;
  const words = q.trim().split(/\s+/).length;
  return base + Math.min(3000, words * 100 + (a || "").length * 1.2);
};
const greeting = () => (new Date().getHours() >= 18 || new Date().getHours() < 5 ? "Bonsoir" : "Bonjour");
const SECRET_RX = [
  /\bsk-[A-Za-z0-9_-]{16,}/,
  /\b(mot de passe|password|passwd|mdp|pin)\s*(est|=|:|is|c'est|c’est)\s*(?=\S*[\d!@#$%^&*_+=?])\S{4,}/i,
  /\b(code|2fa|a2f|otp)\b\D{0,20}\b\d{6}\b/i,
];
const CHAT_STOP = new Set("le la les de du des un une et pour mon ma mes je tu il que qui comment est sur dans au avec pas ne ce on en the to my how is and of for what you it in with do can a i bot panneau".split(" "));
function looksSecret(t) {
  if (SECRET_RX.some((rx) => rx.test(t))) return true;
  const long = t.split(/\s+/).map((w) => w.replace(/^["'`.,;:()[\]{}<>]+|["'`.,;:()[\]{}<>]+$/g, ""))
    .some((w) => w.length >= 32 && !w.includes("/") && !w.includes("www.") && /^[A-Za-z0-9_\-+=]+$/.test(w) && /\d/.test(w) && /[A-Za-z]/.test(w));
  if (long) return true;
  const words = t.trim().split(/\s+/);
  return [12, 15, 18, 21, 24].includes(words.length) && words.every((w) => /^[a-z]{3,8}$/.test(w)) && !words.some((w) => CHAT_STOP.has(w));
}
// Texte enrichi : **gras**, liens [texte](https://…) et adresses https://…,
// construits dans le DOM (jamais de HTML venu d'une réponse) ; un lien
// s'ouvre dans un nouvel onglet, sans accès à cette page. Une ligne toute en
// gras est un titre ; un renvoi [1] mène à la source qui porte ce numéro.
const RICH = /(\*\*[^*\n]+\*\*|\[[^\]\n]{1,200}\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>"'«»()[\]]+)/;
const TITLE = /^\*\*[^*]+\*\*$/;
const CITE = /\[(\d{1,2})\]/;
function link(href, label) {
  const a = el("a", "", label);
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
function cited(node, text, sources) {
  text.split(CITE).forEach((part, i) => {
    const s = i % 2 ? sources.find((x) => String(x.n) === part) : null;
    if (!s) {
      if (part) node.append(document.createTextNode(i % 2 ? `[${part}]` : part));
      return;
    }
    const mark = s.url ? link(s.url, `[${part}]`) : el("span", "", `[${part}]`);     // vos documents n'ont pas d'adresse
    mark.classList.add("cite");
    mark.setAttribute("translate", "no");
    mark.title = s.title;
    node.append(mark);
  });
}
function inlineRich(node, text, sources) {
  text.split(RICH).forEach((part, i) => {
    if (!part) return;
    if (i % 2 === 0) cited(node, part, sources);
    else if (part.startsWith("**")) node.append(el("strong", "", part.slice(2, -2)));
    else if (part.startsWith("[")) {
      const m = /^\[([^\]]+)\]\((.+)\)$/.exec(part);
      node.append(link(m[2], m[1]));
    } else {
      const tail = (/[.,;:!?»]+$/.exec(part) || [""])[0];   // ponctuation finale : hors du lien
      const href = tail ? part.slice(0, -tail.length) : part;
      node.append(link(href, href));
      if (tail) node.append(document.createTextNode(tail));
    }
  });
  return node;
}
// Un guillemet ne se retrouve jamais seul au bord d'une ligne.
const quoted = (text) => text.replace(/« /g, "«\u00a0").replace(/ »/g, "\u00a0»");
function richText(node, text, sources = []) {
  let ul = null;
  quoted(text).split("\n").forEach((line) => {
    if (/^- /.test(line)) {
      if (!ul) { ul = el("ul"); node.append(ul); }
      ul.append(inlineRich(el("li"), line.slice(2), sources));
      return;
    }
    ul = null;
    if (!line.trim()) return;
    const p = inlineRich(el("p"), line, sources);
    if (TITLE.test(line.trim())) {                                    // une partie d'une longue réponse
      p.className = "bubble-title";
      p.setAttribute("role", "heading");
      p.setAttribute("aria-level", "3");
    }
    node.append(p);
  });
}
const glide = (top) => $("#chat-log").scrollTo({ top, behavior: reduceMotion.matches ? "auto" : "smooth" });
const chatScroll = () => glide($("#chat-log").scrollHeight);
// Une longue réponse se lit depuis son début.
function showTop(li) {
  const log = $("#chat-log");
  glide(log.scrollTop + li.getBoundingClientRect().top - log.getBoundingClientRect().top - 10);
}
// Voix (étape 21) : la réponse lue à voix haute par le navigateur, sur ce PC,
// dans la langue du panneau (une voix de l'appareil de préférence) ; un
// second clic arrête la lecture.
function voiceFor(code) {
  const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().split(/[-_]/)[0] === code);
  return voices.find((v) => v.localService) || voices[0] || null;
}
function speak(text, btn) {
  if (!("speechSynthesis" in window)) return;
  if (window.speechSynthesis.speaking) {
    window.speechSynthesis.cancel();
    btn.setAttribute("aria-pressed", "false");
    return;
  }
  const u = new SpeechSynthesisUtterance(text.replace(/[*_`#›]/g, ""));
  const voice = voiceFor(lang());
  if (voice) u.voice = voice;
  u.lang = voice ? voice.lang : lang() === "fr" ? "fr-FR" : lang();
  u.onend = () => btn.setAttribute("aria-pressed", "false");
  btn.setAttribute("aria-pressed", "true");
  window.speechSynthesis.speak(u);
}
// `extra.tone` et `extra.label` : la nature du message et son étiquette ;
// `top` : montré depuis son début, `still` : sans bouger ce qui est lu.
function chatMessage(role, text, extra = {}) {
  const li = el("li", `msg ${role}${extra.refused ? " refused" : ""}${extra.tone ? ` ${extra.tone}` : ""}`);
  if (extra.label) li.append(el("span", "msg-deep", extra.label));
  if (extra.quote) {                                                  // la question d'origine, si la conversation a continué
    li.append(verbatim("q", "msg-quote", extra.quote.length > 140 ? extra.quote.slice(0, 139) + "…" : extra.quote));
  }
  const bubble = el("div", "bubble");
  if (role === "user") bubble.setAttribute("translate", "no");        // vos mots restent les vôtres
  else if (extra.lang) bubble.dataset.lang = extra.lang;             // langue de la réponse
  richText(bubble, text, extra.sources);
  li.append(bubble);
  if (extra.actions && extra.actions.length) {
    const acts = el("div", "msg-actions");
    extra.actions.forEach((a) => {
      const b = el("button", "chip watch");
      b.type = "button";
      b.append(el("span", "", a.label), " ›");
      b.addEventListener("click", () => {
        location.hash = a.href;
        if (matchMedia("(max-width: 860px)").matches) closeChat();
      });
      acts.append(b);
    });
    li.append(acts);
  }
  if (role === "bot" && extra.why && extra.why.length) {          // « Pourquoi ? » : d'où vient la réponse
    const why = el("details", "msg-why");
    why.append(el("summary", "", "Pourquoi ?"));
    const ul = el("ul");
    extra.why.forEach((w) => ul.append(el("li", "", w)));
    why.append(ul);
    li.append(why);
  }
  // « Approfondir » : une question à laquelle Rachelle a répondu tout de suite
  // peut passer par ses agents (web, IA, vos documents), à votre demande.
  if (role === "bot" && extra.question && !extra.refused && !extra.job && CHAT.info && CHAT.info.orchestra) {
    const b = el("button", "chip deepen", "🔎 Approfondir");
    b.type = "button";
    b.title = "Les agents du bot cherchent plus loin : web, forums, réseaux sociaux, vidéos, IA, vos documents";
    b.addEventListener("click", () => deepen(li, b, extra.question));
    li.append(b);
  }
  if (role === "bot" && !extra.refused && "speechSynthesis" in window) {
    const b = el("button", "chip speak", "🔊");
    b.type = "button";
    b.setAttribute("aria-label", "Lire la réponse à voix haute");
    b.setAttribute("aria-pressed", "false");
    b.addEventListener("click", () => speak(bubble.textContent || text, b));
    li.append(b);
  }
  $("#chat-log").append(li);
  if (extra.top) showTop(li);
  else if (!extra.still) chatScroll();
  return li;
}
function remember(role, text) {
  CHAT.history.push({ role, text });
  CHAT.history = CHAT.history.slice(-12);
}
// Le modèle local répond à son tour, sous le message `li` (dialogue.js).
async function converse(li, turn) {
  const end = await followTurn(li, turn, richText, chatScroll);
  if (end) remember("assistant", end.text || end.facts);
}
// La conversation en cours, retrouvée en rechargeant la page ou sur le
// téléphone, dans l'ordre : les échanges avec le modèle local, et les questions
// que les agents du bot approfondissent, finies ou non.
async function restore(talk, jobs) {
  const turns = ((talk && talk.turns) || []).filter((turn) => turn.by === "modele" || !jobs.some((job) => job.message === turn.message));
  for (const x of [...turns, ...jobs].sort((a, b) => a.at - b.at)) {
    chatMessage("user", x.message);
    remember("user", x.message);
    if (x.steps) {
      const found = followJob(chatMessage("bot", x.first, { lang: x.lang }), x, x.message, WINDOW);
      if (x.state !== "en_cours") await found;
    } else if (x.by === "modele") converse(chatMessage("bot", "", { lang: x.lang, question: x.message }), x);
    else {
      chatMessage("bot", x.text, { lang: x.lang });
      remember("assistant", x.text);
    }
  }
}
function chatSuggestions(list) {
  $("#chat-sugg").replaceChildren(...(list || []).map((q) => {
    const b = el("button", "chip", q);
    b.type = "button";
    b.addEventListener("click", () => sendChat(q));
    return b;
  }));
}

// ---------- Réponse approfondie (itineraire.js) ----------
const WINDOW = { message: chatMessage, rich: richText, top: showTop, remember, suggest: chatSuggestions };
async function deepen(li, btn, question) {
  btn.disabled = true;
  try {
    const body = { message: question, history: recent(), lang: lang(), country: currentCountry(), deep: true, talk: talking() };
    const en = await toEnglish(question);
    if (en) body.message_en = en;
    const r = await api("/api/assistant", { body });
    btn.remove();
    if (r.job) followJob(li, r.job, question, WINDOW);
    else li.append(el("p", "msg-note", "Approfondissement indisponible pour le moment."));
  } catch (e) {
    btn.disabled = false;
    li.append(el("p", "msg-note", `Je suis désolée, je n'ai pas pu approfondir (${e.message}).`));
  }
}

// ---------- Pièces jointes ----------
// Rangées dans la bibliothèque de l'Atelier et lues sur ce PC (texte, OCR,
// vision locale, Whisper) : leur contenu ne va qu'au modèle local.
const attachBtn = el("button", "icon-btn chat-attach", "📎");
attachBtn.type = "button";
attachBtn.hidden = true;                                 // montré quand le panneau sait lire les fichiers
attachBtn.title = "Joindre un fichier (lu sur ce PC)";
attachBtn.setAttribute("aria-label", "Joindre un fichier (lu sur ce PC)");
const fileInput = el("input");
fileInput.type = "file";
fileInput.multiple = true;
fileInput.hidden = true;
const filesRow = el("div", "chat-files");
filesRow.hidden = true;
$("#chat-form").prepend(attachBtn, fileInput);
$("#chat-form").before(filesRow);
attachBtn.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  [...fileInput.files].slice(0, Math.max(0, 5 - CHAT.files.length)).forEach(attach);
  fileInput.value = "";
});
function renderFiles() {
  filesRow.hidden = !CHAT.files.length;
  filesRow.replaceChildren(...CHAT.files.map((f) => {
    const chip = el("span", `chip file${f.id ? "" : " sending"}${f.error ? " bad" : ""}`);
    chip.append(verbatim("span", "file-name", `📎 ${f.name}`));
    if (f.error) chip.append(el("span", "", f.error));
    else if (!f.id) chip.append(el("span", "file-p", `${Math.round((f.p || 0) * 100)} %`));
    const x = el("button", "file-x", "✕");
    x.type = "button";
    x.setAttribute("aria-label", "Retirer cette pièce jointe");
    x.addEventListener("click", () => { CHAT.files = CHAT.files.filter((g) => g !== f); renderFiles(); });
    chip.append(x);
    return chip;
  }));
}
function attach(file) {
  const f = { name: file.name, id: null, p: 0, error: "" };
  CHAT.files.push(f);
  renderFiles();
  const x = new XMLHttpRequest();
  x.open("POST", `/api/atelier/upload?name=${encodeURIComponent(file.name)}&note=${encodeURIComponent("pièce jointe du chat de Rachelle")}`);
  x.setRequestHeader("X-TrendGuard", "1");
  x.setRequestHeader("Content-Type", "application/octet-stream");
  x.upload.onprogress = (e) => { if (e.lengthComputable) { f.p = e.loaded / e.total; renderFiles(); } };
  x.onload = () => {
    let d = {};
    try { d = JSON.parse(x.responseText); } catch { /* réponse vide */ }
    if (x.status === 200 && d.ok !== false && d.item) f.id = d.item.id;
    else f.error = d.error || d.message || `HTTP ${x.status}`;
    renderFiles();
  };
  x.onerror = () => { f.error = "envoi interrompu"; renderFiles(); };
  x.send(file);
}

async function openChat() {
  const box = $("#chat");
  box.hidden = false;
  $("#chat-fab").setAttribute("aria-expanded", "true");
  if (!CHAT.loaded) {
    CHAT.loaded = true;
    try {
      const info = await api("/api/assistant?lang=" + encodeURIComponent(lang()));
      CHAT.info = info;
      attachBtn.hidden = !info.attach;
      chatMessage("bot", `${t(greeting())} ! ${info.welcome}`, { lang: info.lang });
      chatSuggestions(info.suggestions);
      setTalk(info.talk);
      restore(info.talk, info.jobs || []);
    } catch (e) {
      CHAT.loaded = false;
      chatMessage("bot", `Je suis désolée, je ne peux pas vous répondre pour le moment (${e.message}). Réessayez dans un instant.`);
    }
  }
  $("#chat-input").focus();
}
export function closeChat() {
  $("#chat").hidden = true;
  $("#chat-fab").setAttribute("aria-expanded", "false");
  $("#chat-fab").focus();
}
async function sendChat(text) {
  text = (text || "").trim();
  const files = CHAT.files.filter((f) => f.id);       // pièces déjà rangées sur ce PC
  if ((!text && !files.length) || CHAT.busy || CHAT.files.some((f) => !f.id && !f.error)) return;
  const input = $("#chat-input");
  input.value = "";
  input.style.height = "";
  const secret = looksSecret(text);                // rien n'est envoyé
  const shown = text + (files.length ? `${text ? "\n" : ""}📎 ${files.map((f) => f.name).join(", ")}` : "");
  const userLi = chatMessage("user", secret ? "🔒 •••••• (message masqué)" : shown, { refused: secret });
  const typing = el("li", "msg bot typing");
  typing.setAttribute("role", "status");
  const thinking = el("div", "bubble thinking");
  thinking.append(el("span", "spin"), el("span", "", "Rachelle réfléchit…"));
  typing.append(thinking);
  $("#chat-log").append(typing);
  chatScroll();
  CHAT.busy = true;
  $("#chat-send").disabled = true;
  const t0 = performance.now();
  const think = async (answer) => sleep(Math.max(0, thinkMs(secret ? "" : text, answer) - (performance.now() - t0)));
  if (secret) {
    await think("");
    typing.remove();
    chatMessage("bot", MASK_TEXT, { refused: true });
    CHAT.busy = false;
    $("#chat-send").disabled = false;
    return;
  }
  try {
    const body = { message: text, history: recent(), lang: lang(), country: currentCountry(), talk: talking() };
    if (files.length) body.files = files.map((f) => f.id);
    const en = text ? await toEnglish(text) : "";    // l'appareil traduit la question, s'il sait le faire
    if (en) body.message_en = en;
    const r = await api("/api/assistant", { body });
    if (!r.turn) await think(r.answer);              // le modèle local réfléchit pour de vrai
    typing.remove();
    if (files.length) { CHAT.files = CHAT.files.filter((f) => !files.includes(f)); renderFiles(); }
    if (r.masked) {
      userLi.classList.add("refused");
      userLi.querySelector(".bubble").replaceChildren(el("p", "", "🔒 •••••• (message masqué)"));
    }
    const li = chatMessage("bot", r.turn ? "" : r.answer, { refused: r.refused, actions: r.actions, source: r.source, why: r.why,
      lang: r.lang, question: text || null, job: r.job });
    if (!r.refused) {
      remember("user", shown);
      if (!r.turn) remember("assistant", r.answer);
    }
    if (r.turn) converse(li, r.turn);
    if (r.suggestions && r.suggestions.length) chatSuggestions(r.suggestions);
    if (r.job) followJob(li, r.job, shown, WINDOW);        // les agents approfondissent : itinéraire sous la réponse
  } catch (e) {
    await think("");
    typing.remove();
    chatMessage("bot", e.message === "connexion requise" ? "Votre session a expiré : reconnectez-vous au panneau, puis reposez-moi la question."
      : `Je suis désolée, je n'ai pas pu vous répondre (${e.message}). Réessayez dans un instant.`);
  } finally {
    CHAT.busy = false;
    $("#chat-send").disabled = false;
  }
}
// Une longue réponse se lit mieux en grand ; le choix est gardé sur cet appareil.
function setWide(on) {
  $("#chat").classList.toggle("wide", on);
  $("#chat-wide").setAttribute("aria-pressed", String(on));
}
setWide(prefs.get("chat-grand", "0") === "1");
$("#chat-wide").addEventListener("click", () => {
  const on = !$("#chat").classList.contains("wide");
  prefs.set("chat-grand", on ? "1" : "0");
  setWide(on);
});
$("#chat-fab").addEventListener("click", openChat);
$("#chat-close").addEventListener("click", closeChat);
$("#chat-clear").addEventListener("click", () => {
  CHAT.history = [];
  CHAT.files = [];
  renderFiles();
  $("#chat-log").replaceChildren();
  forget();
  if (CHAT.info) {
    chatMessage("bot", `${t(greeting())} ! ${CHAT.info.welcome}`, { lang: CHAT.info.lang });
    chatSuggestions(CHAT.info.suggestions);
  }
});
$("#chat-form").addEventListener("submit", (e) => { e.preventDefault(); sendChat($("#chat-input").value); });
$("#chat-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(e.currentTarget.value); }
});
$("#chat-input").addEventListener("input", (e) => {
  const t = e.currentTarget;
  t.style.height = "";
  t.style.height = Math.min(t.scrollHeight, 120) + "px";
  if (t.value.trim()) warm(lang(), recent());          // le modèle local se prépare pendant que vous écrivez
});
