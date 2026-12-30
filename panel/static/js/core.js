// Panneau TrendGuard : outils communs (formats, DOM, préférences, temps de
// chargement, API du serveur local, notifications).

import { lang, locale } from "./i18n.js";

export { lang, locale, t } from "./i18n.js";
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
export const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
// Un texte qui reste tel quel dans toutes les langues : nom de fichier, de lieu ou de marque, mots cités.
export const verbatim = (tag, cls, text) => {
  const e = el(tag, cls, text);
  e.setAttribute("translate", "no");
  return e;
};
export const button = (text, cls, onClick) => {
  const b = el("button", cls, text);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
};
export const card = (title, ...children) => {              // une carte, son titre, son contenu
  const c = el("div", "card"), h = el("div", "card-head");
  h.append(el("h2", "", title));
  c.append(h, ...children);
  return c;
};
export const icon = (name) => {                            // une icône de la page (index.html : <symbol id="i-…">)
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#" + name);
  svg.append(use);
  return svg;
};
// Groupe de boutons à choix unique, avec son étiquette : [[clé, texte], …] ;
// chaque bouton porte sa clé (data-<attr>), le choix du moment est `value`.
let segs = 0;
export function segGroup(label, items, attr, value) {
  const group = el("div", "tool-group"), lab = el("span", "tool-label", label), seg = el("div", "seg");
  lab.id = `seg-${segs += 1}`;
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-labelledby", lab.id);
  items.forEach(([key, text]) => {
    const b = el("button", "", text);
    b.type = "button";
    b.dataset[attr] = key;
    b.setAttribute("aria-pressed", String(key === value));
    seg.append(b);
  });
  group.append(lab, seg);
  return group;
}
export const LWC = window.LightweightCharts;
export const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

// ---------- Formats ----------
// Dans la langue du panneau (i18n.js) : « 1 234,56 » en français,
// « 1,234.56 » en anglais…
// Même règle que trendguard/texte.fr côté Python : signe moins typographique
// (« − », pas le tiret « - ») et jamais de « −0,0 » (un nombre arrondi à zéro
// n'a pas de signe). Les chiffres sont latins dans toutes les langues (i18n.js).
const tidy = (s) => {
  const out = s.replace(/-/g, "−");
  return /[1-9]/.test(out) ? out : out.replace("−", "");
};
const nfCache = new Map();
export const nf = (d) => {
  const key = locale() + "|" + d;
  if (!nfCache.has(key)) {
    const f = new Intl.NumberFormat(locale(), { minimumFractionDigits: d, maximumFractionDigits: d });
    nfCache.set(key, { format: (v) => tidy(f.format(v)) });
  }
  return nfCache.get(key);
};
// Pourcentages de risque : 1 → « 1 », 1,25 → « 1,25 ».
export const fmax2 = { format: (v) => tidy(new Intl.NumberFormat(locale(), { maximumFractionDigits: 2 }).format(v)) };
// Décimales d'un prix (trendguard/texte.decimales_prix) : sous 0,1, assez pour
// garder 3 chiffres significatifs (PEPE : 0,000004600, pas 0,00000).
const priceDigits = (v) => {
  const a = Math.abs(v);
  if (!(a > 0) || !isFinite(a)) return 4;
  return a >= 1000 ? 0 : a >= 100 ? 1 : a >= 1 ? 3 : a >= 0.1 ? 4 : Math.min(12, Math.ceil(-Math.log10(a)) + 3);
};
// Un prix à écrire dans un champ : deux chiffres de plus que l'affichage, sans
// espaces ni zéros inutiles, avec la virgule de la langue. `typed` le relit.
export const writePx = (v) => {
  if (v == null || !isFinite(v)) return "";
  const s = v.toFixed(priceDigits(v) + 2), bare = s.includes(".") ? s.replace(/\.?0+$/, "") : s;
  return bare.replace(".", nf(1).format(1.5).charAt(1));
};
export const typed = (s) => { const v = parseFloat(String(s).replace(/\s/g, "").replace("−", "-").replace(",", ".")); return isFinite(v) ? v : null; };
export const fpx = (v) => (v == null || !isFinite(v) ? "–" : nf(priceDigits(v)).format(v));
export const sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "");
// Signe seulement si le nombre affiché n'est pas nul (−0,004 % → « 0,00 % »).
const signed = (v, d) => {
  const body = nf(d).format(Math.abs(v));
  return (/[1-9]/.test(body) ? sign(v) : "") + body;
};
export const fusd = (v) => (v == null || !isFinite(v) ? "–" : nf(2).format(v) + " USDT");
// Un montant dans votre monnaie ; `d` : la monnaie du profil (trendguard/devise.py).
export const flocal = (d, v) => nf(d.decimals ?? (d.code === "FCFA" ? 0 : 2)).format(v) + " " + (d.label || d.code);
export const fpct = (v, d = 2) => (v == null || !isFinite(v) ? "–" : signed(v, d) + " %");
// La couleur suit le nombre affiché : « 0,00 % » n'est ni un gain ni une perte. `d` : ses décimales.
export const tone = (v, d = 2) => (!(Math.abs(v) >= 0.5 * 10 ** -d) ? "" : v > 0 ? "up" : "down");
// Une variation et sa flèche ; sans flèche quand rien n'a bougé.
export const move = (v) => (v == null ? "–" : `${{ up: "▲ ", down: "▼ " }[tone(v)] || ""}${fpct(v)}`);
export const fR = (v) => (v == null || !isFinite(v) ? "–" : signed(v, 2) + " R");
export const fvol = (v) => (v == null ? "–" : v >= 1e9 ? nf(2).format(v / 1e9) + (lang() === "fr" ? " Md$" : " B$") : nf(1).format(v / 1e6) + " M$");
export const up = (s) => (s || "").toUpperCase();
// Date et heure dans la langue du panneau ; l'année en entier, comme les
// rapports et Rachelle (trendguard/texte.jour : « 21/12/2026 »).
// Un format gardé par langue et par options : en créer un à chaque date coûte cher.
const dates = new Map();
export const dfmt = (opts) => {
  const key = locale() + JSON.stringify(opts);
  if (!dates.has(key)) dates.set(key, new Intl.DateTimeFormat(locale(), opts));
  return dates.get(key);
};
export const fdate = (iso) => {
  const d = iso ? new Date(iso) : null;
  if (!d || isNaN(d)) return "–";
  // Un jour seul (« 2026-12-21 », jour de bougie en UTC) reste ce jour-là
  // partout : lu à minuit UTC puis écrit dans l'heure de l'appareil, il
  // reculerait d'un jour à l'ouest de Greenwich.
  const dayOnly = typeof iso === "string" && /^\d{4}-\d{2}-\d{2}$/.test(iso);
  return dfmt({ day: "2-digit", month: "2-digit", year: "numeric", ...(dayOnly ? { timeZone: "UTC" } : {}) }).format(d);
};
// Instant en secondes depuis 1970 (horodatage Python) → « 29/09 07:17 ».
export const ftime = (sec) => (sec == null || !isFinite(sec) ? "–" : dfmt({ day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(sec * 1000)));
export const fdur = (s) => {
  if (s == null) return "–";
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return h ? `${h} h ${String(m).padStart(2, "0")}` : `${m} min ${String(sec).padStart(2, "0")}`;
};
export const fage = (s) => (s == null ? "–" : s < 90 ? `${s} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${Math.round(s / 3600)} h`);
export const REASON = { STOP: "stop de clôture", EXCHANGE_STOP: "stop catastrophe", DELISTED: "retrait de la cote", STOP_LATE: "stop (rattrapage)" };
// Raisonnement du bot, actif par actif : [classe de l'étiquette, libellé].
export const STATUS = {
  held: ["held", "Détenue"], bought: ["up", "Achetée"], sold: ["down", "Vendue"],
  watch: ["watch", "Sous surveillance"], full: ["watch", "Signal · plafond atteint"],
  bear: ["warn", "Signal · marché baissier"], deferred: ["warn", "Achat différé"],
  cancelled: ["muted", "Achat annulé"], veto: ["vetoed", "Achats bloqués"],
  wait: ["muted", "Pas de cassure"], weak: ["muted", "Tendance faible"],
  illiquid: ["muted", "Peu échangée"], young: ["muted", "Trop récente"],
  nodata: ["muted", "Données insuffisantes"], halted: ["down", "Arrêt d'urgence"],
  savoir: ["warn", "Achat reporté (savoir)"],
};
export const CANDIDATE = new Set(["watch", "full", "bear", "deferred", "savoir"]);

// ---------- Préférences locales ----------
export const prefs = {
  get(k, d) { try { const v = localStorage.getItem("tg:" + k); return v == null ? d : v; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("tg:" + k, v); } catch { /* stockage bloqué */ } },
};

// ---------- Temps de réflexion et de chargement ----------
// Chaque passage d'une rubrique ou d'une sélection à une autre affiche un
// chargement d'au moins 3 s (réglable : Réglages ▸ Affichage), pendant que
// les données se chargent réellement dessous.
const WAITS = { 3: 3000, 1: 1000, 0: 0 };
export const waitBase = () => { const v = WAITS[prefs.get("wait", "3")]; return v == null ? 3000 : v; };
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const loaderSeq = {};
export async function withLoader(text, work, target = "loader") {
  const ms = waitBase();
  const box = document.getElementById(target);
  const seq = (loaderSeq[target] = (loaderSeq[target] || 0) + 1);
  if (ms && box) {
    box.querySelector(".loader-text").textContent = text;
    box.style.setProperty("--ms", ms + "ms");
    const bar = box.querySelector(".loader-bar i");
    bar.style.animation = "none";
    void bar.offsetWidth;                          // barre de progression relancée
    bar.style.animation = "";
    box.hidden = false;
  }
  try {
    await Promise.all([Promise.resolve().then(work), sleep(ms)]);
  } finally {
    if (box && loaderSeq[target] === seq) box.hidden = true;
  }
}
$$("[data-wait]").forEach((b) => b.addEventListener("click", () => {
  prefs.set("wait", b.dataset.wait);
  $$("[data-wait]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  toast(`Temps de réflexion et de chargement : ${b.textContent}`, "ok");
}));
$$("[data-wait]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.wait === prefs.get("wait", "3"))));

// ---------- API ----------
// Session expirée : l'application affiche la connexion (voir onUnauthorized).
let unauthorized = () => {};
export const UNREACHABLE = "panneau injoignable";
export function onUnauthorized(fn) { unauthorized = fn; }
export async function api(path, opts = {}) {
  const init = { headers: { "X-TrendGuard": "1" }, credentials: "same-origin" };
  if (opts.body !== undefined) {
    init.method = "POST";
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body);
  }
  let res;
  try { res = await fetch(path, init); } catch { throw new Error(UNREACHABLE); }     // fermé, ou PC en veille
  if (res.status === 401 && path !== "/api/login") { unauthorized(); throw new Error("connexion requise"); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export function toast(msg, kind = "") {
  const t = el("div", "toast " + kind, msg);
  $("#toasts").append(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 320); }, 4500);
}

export function ripple(ev, btn) {
  if (reduceMotion.matches) return;
  const r = btn.getBoundingClientRect(), size = Math.max(r.width, r.height);
  const s = el("span", "ripple");
  Object.assign(s.style, { width: size + "px", height: size + "px", left: (ev.clientX - r.left - size / 2) + "px", top: (ev.clientY - r.top - size / 2) + "px" });
  btn.append(s);
  setTimeout(() => s.remove(), 650);
}

// Valeur qui change : bref éclair vert (hausse) ou rouge (baisse).
export function flashValue(node, before, after) {
  if (!isFinite(before) || after == null || !isFinite(after) || after === before || reduceMotion.matches) return;
  node.classList.remove("flash-up", "flash-down");
  void node.offsetWidth;
  node.classList.add(after > before ? "flash-up" : "flash-down");
  setTimeout(() => node.classList.remove("flash-up", "flash-down"), 60);
}

export function countUp(node, value, fmt) {
  const prev = Number(node.dataset.v);
  node.dataset.v = value;
  if (value == null || !isFinite(value) || reduceMotion.matches) { node.textContent = fmt(value); return; }
  const from = isFinite(prev) ? prev : 0;
  if (from === value) { node.textContent = fmt(value); return; }
  const t0 = performance.now(), dur = isFinite(prev) ? 600 : 1100;
  const step = (t) => {
    const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3);
    node.textContent = fmt(from + (value - from) * e);
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}


export const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

// ---------- Tableaux ----------
// Une cellule est un texte ou un élément. `tk` : première colonne écrite comme
// un symbole (BTC, ETH…) ; false pour un nom. `wide` : numéros des colonnes
// qu'un téléphone ne montre pas (la fiche de la ligne les donne).
export function table(node, head, rows, onRow, empty = "Rien à afficher.", tk = true, wide = []) {
  const thead = el("thead"), tr = el("tr"), hidden = (j) => (wide.includes(j) ? "wide-only " : "");
  head.forEach((h, j) => { const th = el("th", hidden(j).trim(), h); th.scope = "col"; tr.append(th); });
  thead.append(tr);
  const tb = el("tbody");
  if (!rows.length) {
    const r = el("tr"), td = el("td", "empty", empty);
    td.colSpan = head.length;
    r.append(td);
    tb.append(r);
  }
  rows.forEach(({ cells, cls, key }) => {
    const r = el("tr", onRow ? "click" : "");
    cells.forEach((c, j) => {
      const td = el("td", (hidden(j) + (j === 0 && tk ? "tk " : "") + ((cls && cls[j]) || "")).trim());
      td.append(c ?? "");
      r.append(td);
    });
    if (onRow) {
      r.tabIndex = 0;
      r.addEventListener("click", () => onRow(key));
      r.addEventListener("keydown", (e) => { if (e.key === "Enter") onRow(key); });
    }
    tb.append(r);
  });
  node.replaceChildren(thead, tb);
}
