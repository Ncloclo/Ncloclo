// Panneau TrendGuard, page « Vidéos » (panel/videos.py) : chercher sur YouTube
// ou coller un lien, lire au bon moment dans le lecteur officiel, garder vos
// moments clés. Aucun programme de Google dans le panneau : le lecteur est une
// page de YouTube à part, créée seulement quand vous lancez une vidéo.

import { $, api, button, card, el, fdate, ftime, icon, nf, prefs, segGroup, toast, verbatim } from "../core.js";
import { register } from "../navigation.js";

const PLAYER = "https://www.youtube-nocookie.com/embed/", THUMB = "https://i.ytimg.com/vi/";
const FILTERS = {
  lang: ["Langue", [["", "Toutes"], ["fr", "Français"], ["en", "Anglais"]]],
  length: ["Durée", [["any", "Toutes"], ["short", "Moins de 4 min"], ["medium", "4 à 20 min"], ["long", "Plus de 20 min"]]],
  order: ["Ordre", [["relevance", "Pertinence"], ["date", "Plus récentes"], ["viewCount", "Plus vues"]]],
};
const choice = Object.fromEntries(Object.entries(FILTERS).map(([k, [, items]]) => [k, prefs.get("videos-" + k, items[0][0])]));
let D = null, open = null, channel = null;                  // état, vidéo ouverte, chaîne choisie

// 75 → « 1:15 », 3723 → « 1:02:03 », comme le lecteur l'affiche.
const clock = (s) => {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
};
const field = (id, label, input) => {
  const box = el("label", "vid-field");
  box.htmlFor = input.id = id;
  box.append(el("span", "tool-label", label), input);
  return box;
};
const text = (placeholder, max) => Object.assign(el("input"), { type: "text", placeholder, maxLength: max, autocomplete: "off" });
const outside = (href, label) => Object.assign(el("a", "", label), { href, target: "_blank", rel: "noopener" });

const sec = el("section", "page videos-page");
sec.id = "page-videos";
sec.dataset.title = "Vidéos";
const query = Object.assign(el("input"), { type: "search", id: "vid-q", maxLength: 200, placeholder: "ex. stop suiveur, ou un lien YouTube" });
query.setAttribute("aria-label", "Mots à chercher, ou lien YouTube");
const go = Object.assign(el("button", "btn", "Chercher"), { type: "submit" });
const form = el("form", "toolbar vid-form"), filters = el("div", "toolbar"), left = el("p", "sub vid-left"), only = el("p", "vid-channel");
const setup = el("div", "vid-setup"), status = el("p", "sub vid-status"), grid = el("div", "vid-grid");
const at = text("3:15", 10), words = text("ex. il place le stop", 120), keep = el("form", "toolbar vid-keep");
const frame = el("div", "vid-frame"), title = verbatim("h2", "", ""), by = verbatim("p", "sub", ""), marks = el("div", "vid-marks"), out = el("p", "sub");
const player = el("div", "card vid-player"), mine = el("ul", "plain vid-moments");
const mineQ = Object.assign(el("input"), { type: "search", id: "vid-mine", placeholder: "Filtrer vos moments" });

(function build() {
  form.append(query, go);
  Object.entries(FILTERS).forEach(([k, [label, items]]) => filters.append(segGroup(label, items, "v" + k, choice[k])));
  status.setAttribute("role", "status");
  only.hidden = setup.hidden = player.hidden = true;
  keep.append(field("vid-at", "Moment", at), field("vid-words", "Ce qui s'y passe", words), Object.assign(el("button", "btn ghost", "Garder ce moment"), { type: "submit" }));
  player.append(title, by, frame, out, marks, keep);
  mineQ.setAttribute("aria-label", "Filtrer vos moments");
  const bar = el("div", "toolbar"), notes = card("À savoir", el("ul", "plain vid-notes"));
  bar.append(mineQ);
  const links = el("p", "sub");
  links.append("Vidéos et titres : ", outside("https://www.youtube.com", "YouTube"), " · ", outside("https://www.youtube.com/t/terms", "Conditions d'utilisation de YouTube"), " · ", outside("https://www.google.com/policies/privacy", "Règles de confidentialité de Google"));
  notes.append(links);
  sec.append(card("Chercher sur YouTube", form, filters, only, left, setup), player, card("Résultats", status, grid), card("Vos moments clés", bar, mine), notes);
  $("#pages").append(sec);
})();

// ---------- Lecteur ----------
function play(video, start = 0) {
  open = video;
  title.textContent = video.title || video.id;
  by.textContent = video.channel ? `${video.channel} · ${fdate(video.published)}` : "";
  const watch = outside(video.url.replace(/&t=\d+s$/, "") + (start ? `&t=${start}s` : ""), "Ouvrir sur YouTube");
  if (video.why_not) {
    frame.replaceChildren(el("p", "vid-closed", video.why_not));
    out.replaceChildren(watch);
  } else {
    const box = el("iframe");
    box.src = `${PLAYER}${video.id}?start=${start}&autoplay=1&rel=0`;
    box.title = "Lecteur YouTube";
    box.allow = "autoplay; encrypted-media; fullscreen; picture-in-picture";
    // Le panneau ne dit son adresse à personne, sauf ici : sans elle, YouTube refuse de lire (erreur 153).
    box.referrerPolicy = "strict-origin-when-cross-origin";
    frame.replaceChildren(box);
    out.replaceChildren("La vidéo ne démarre pas ? ", watch);
  }
  const own = (D?.moments || []).filter((m) => m.video === video.id).map((m) => ({ ...m, own: true }));
  marks.replaceChildren(...[...video.chapters, ...own].sort((a, b) => a.t - b.t).map((m) => mark(video, m)));
  at.value = clock(start);
  player.hidden = false;
  player.scrollIntoView({ block: "start" });
}
function mark(video, m) {
  const b = button("", "chip vid-mark" + (m.own ? " watch" : ""), () => play(video, m.t));
  b.append(el("span", "num", clock(m.t)), verbatim("span", "", m.label));
  if (m.own) b.title = "Votre moment";
  return b;
}
function stop() {                                             // page quittée : plus aucun lecteur ne tourne
  frame.replaceChildren();
  player.hidden = true;
  open = null;
}
window.addEventListener("hashchange", () => { if (location.hash !== "#videos" && open) stop(); });

// ---------- Recherche ----------
function result(v) {
  const box = el("article", "vid-card"), pic = button("", "vid-thumb", () => play(v, v.start)), img = el("img");
  Object.assign(img, { src: `${THUMB}${v.id}/mqdefault.jpg`, alt: "", loading: "lazy", width: 320, height: 180 });
  img.addEventListener("error", () => img.remove());
  pic.setAttribute("aria-label", `Lire : ${v.title || v.id}`);
  pic.append(img);
  const info = el("p", "sub");
  info.append(v.channel_id ? button(v.channel, "vid-by", () => setChannel(v)) : verbatim("span", "", v.channel), ` · ${fdate(v.published)} · `, v.live ? el("span", "", "en direct") : clock(v.seconds));
  box.append(pic, verbatim("h3", "", v.title), info);
  if (v.why_not) box.append(el("p", "sub warn", v.why_not));
  const best = el("div", "vid-marks");
  best.append(...v.matches.map((m) => mark(v, m)));
  if (v.matches.length) box.append(best);
  else if (v.chapters.length) box.append(el("p", "sub", `${v.chapters.length} moments écrits par l'auteur`));
  return box;
}
function setChannel(v) {
  channel = v ? { id: v.channel_id, name: v.channel } : null;
  only.hidden = !channel;
  if (!channel) return;
  only.replaceChildren(el("span", "", "Dans la chaîne :"), " ", verbatim("strong", "", channel.name), " ", button("Tout YouTube", "btn ghost small", () => setChannel(null)));
  query.focus();
}
function quota(n) {
  D.left = n;
  left.textContent = D.key ? `${nf(0).format(n)} recherches restantes aujourd'hui sur ${nf(0).format(D.per_day)} ; compteur remis à zéro le ${ftime(D.resets_at)}.` : "";
}
async function search(e) {
  e.preventDefault();
  if (!query.value.trim()) { query.focus(); return; }
  go.disabled = true;
  status.textContent = "Recherche…";
  try {
    const got = await api("/api/videos/search", { body: { q: query.value, ...choice, channel: channel?.id || "" } });
    quota(got.left);
    grid.replaceChildren(...(got.link ? [] : got.videos.map(result)));
    status.textContent = got.link ? "" : got.videos.length ? `${got.videos.length} vidéos trouvées` : "Aucune vidéo trouvée. Essayez d'autres mots.";
    if (got.link) play(got.videos[0], got.videos[0].start);
  } catch (err) {
    grid.replaceChildren();
    status.textContent = err.message;
  } finally {
    go.disabled = false;
  }
}
form.addEventListener("submit", search);
filters.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  const k = b && Object.keys(FILTERS).find((x) => b.dataset["v" + x] !== undefined);
  if (!k) return;
  choice[k] = b.dataset["v" + k];
  prefs.set("videos-" + k, choice[k]);
  b.parentElement.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
});

// ---------- Vos moments ----------
function drawMine() {
  const q = mineQ.value.trim().toLowerCase();
  const rows = D.moments.filter((m) => !q || `${m.label} ${m.title}`.toLowerCase().includes(q));
  mine.replaceChildren(...(rows.length ? rows.map((m) => {
    const li = el("li"), video = { id: m.video, title: m.title, channel: "", chapters: [], url: m.url, why_not: "" };
    const drop = button("", "btn ghost small", () => send({ remove: m.id }, "Moment retiré"));
    drop.setAttribute("aria-label", `Retirer : ${m.label}`);
    drop.append(icon("i-trash"));
    li.append(mark(video, m), verbatim("span", "sub", m.title), drop);
    return li;
  }) : [el("li", "sub", D.moments.length ? "Aucun de vos moments ne contient ces mots." : "Aucun moment gardé : ouvrez une vidéo, écrivez le temps et ce qui s'y passe.")]));
}
async function send(body, done) {
  try {
    D = await api("/api/videos/moment", { body });
    drawMine();
    toast(done, "ok");
    return true;
  } catch (err) {
    toast(err.message, "err");
    return false;
  }
}
keep.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!open || !(await send({ video: open.id, at: at.value, label: words.value }, "Moment gardé"))) return;
  words.value = "";
  const own = D.moments.find((m) => m.video === open.id);      // le dernier gardé vient en premier
  marks.append(mark(open, { ...own, own: true }));
});
mineQ.addEventListener("input", drawMine);

function drawSetup() {
  setup.hidden = D.key;
  if (D.key) return;
  const steps = el("ol", "vid-steps"), code = verbatim("code", "", D.command);
  ["Ouvrez un terminal dans le dossier du bot et lancez la commande ci-dessous.", "Collez votre clé YouTube : rien ne s'affiche, c'est voulu. Le bot la vérifie auprès de YouTube, puis la range sur ce PC.", "Revenez ici : la recherche marche tout de suite."]
    .forEach((s) => steps.append(el("li", "", s)));
  setup.replaceChildren(el("p", "", "La recherche a besoin de votre clé YouTube. Un lien collé se lit sans clé."), steps, code);
}

register("videos", async () => {
  D = await api("/api/videos");
  quota(D.left);
  drawSetup();
  drawMine();
  $(".vid-notes", sec).replaceChildren(...D.notes.map((n) => el("li", "", n)));
}, 300);
