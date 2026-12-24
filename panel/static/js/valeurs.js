// Panneau TrendGuard : une valeur, quelle que soit sa section (crypto, devise,
// matière première, indice, action, obligation). Le tableau de bord, les six
// pages de section, « Toutes les valeurs », les positions et la fenêtre de
// détail la disent de la même façon : son nom, son état pour la règle du bot, et
// pourquoi. Données : /api/values et /api/overview (trendguard/catalogue.py).

import { api, el, fpct, fpx, lang, up, verbatim } from "./core.js";
import { countFictional } from "./etat.js";

// Les six sections, dans l'ordre du panneau : identifiant, onglet, nom, icône.
export const SECTIONS = [
  { id: "crypto", tab: "assets", name: "Cryptos", icon: "i-coins" },
  { id: "forex", tab: "forex", name: "Devises", icon: "i-fx" },
  { id: "commodities", tab: "commodities", name: "Matières premières", icon: "i-gold" },
  { id: "indices", tab: "indices", name: "Indices", icon: "i-index" },
  { id: "stocks", tab: "stocks", name: "Actions", icon: "i-stock" },
  { id: "bonds", tab: "bonds", name: "Obligations", icon: "i-bond" },
];
export const sectionOf = (id) => SECTIONS.find((s) => s.id === id);

// ---------- Nom ----------
export const isCrypto = (r) => r.key.endsWith("/usdt");
export const isRegional = (r) => r.key.startsWith("brvm_");           // une action de la BRVM
// Le nom complet dans la langue du panneau : « Or », « USD/SEK (couronne suédoise) ».
const full = (r) => (lang() === "fr" ? r.full ?? r.name : r.en ?? r.full ?? r.name);
export const short = (r) => (isCrypto(r) ? up(r.code) : full(r).split(" (")[0]);
// Ce qui précise le nom court : « SHIBA INU », « couronne suédoise », « AAPL ».
export function precise(r) {
  const said = isCrypto(r) ? full(r) : (/ \((.*)\)$/.exec(full(r)) || [])[1] || r.symbol || "";
  return up(said) === up(short(r)) ? "" : said;
}
// Un nom de valeur ne se traduit pas : il est déjà dans la langue du panneau.
export const named = (r, tag = "strong", cls = "") => verbatim(tag, cls, short(r));
// Des noms à la suite : « Toyota, Visa, USD/TRY… ».
export function names(list, most = 3) {
  const out = list.slice(0, most).flatMap((r, k) => [...(k ? [document.createTextNode(", ")] : []), named(r, "span")]);
  return list.length > most ? [...out, document.createTextNode("…")] : out;
}
// Des listes mêlées : la première valeur de chacune, puis la deuxième…
export const mixed = (lists) => Array.from({ length: Math.max(0, ...lists.map((l) => l.length)) }, (_, k) => lists.flatMap((l) => l.slice(k, k + 1))).flat();
// Une crypto connue par son seul code, dite comme les autres valeurs.
export const coin = (code) => ({ key: code + "/usdt", code, section: "crypto", name: up(code), en: up(code) });

// ---------- Recherche ----------
const plain = (s) => String(s).normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const indexed = new WeakMap();             // ligne → ses mots, sans accents
function wordsOf(r) {
  if (!indexed.has(r)) indexed.set(r, plain([short(r), r.code, r.symbol, r.full, r.en].filter(Boolean).join(" · ")));
  return indexed.get(r);
}
// Chaque mot écrit se trouve dans la valeur : « petrole brent », « usd yen ».
export const matches = (r, asked) => plain(asked).trim().split(/\s+/).every((w) => wordsOf(r).includes(w));
// Les valeurs trouvées, celle qui porte exactement ce nom d'abord.
export function search(rows, asked) {
  const q = plain(asked).trim();
  if (!q) return [];
  const rank = (r) => { const s = plain(short(r)); return s === q || r.code === q ? 0 : s.startsWith(q) ? 1 : wordsOf(r).includes(" " + q) ? 2 : 3; };
  return rows.filter((r) => matches(r, q)).map((r) => [rank(r), r]).sort((a, b) => a[0] - b[0]).map(([, r]) => r);
}

// ---------- Ce que dit la règle du bot ----------
// État (catalogue.buying) → [couleur de l'étiquette, libellé].
export const RULE = {
  signal: ["up", "Achat possible"], sans_acces: ["warn", "Achat, hors de portée"], proche: ["watch", "Proche d'un achat"],
  attendre: ["muted", "En hausse, attendre"], baisse: ["down", "En baisse"], regime: ["muted", "Attend le bitcoin"],
  fixe: ["muted", "Parité fixe"], "": ["muted", "Trop récente"],
};
export const ruleTag = (r) => el("span", "tag " + RULE[r.buying][0], RULE[r.buying][1]);
// Ce qui manque au cours, en %, pour dépasser le niveau d'achat ; null : inconnu.
export const missing = (r) => (r.level && r.close ? (r.level / r.close - 1) * 100 : null);
// Pourquoi, en une phrase.
export function why(r) {
  const gap = fpct(r.gap, 1), level = fpx(r.level), left = missing(r);
  if (r.buying === "fixe") return "Parité fixe, ou tenue par sa banque centrale : pas de tendance à suivre.";
  if (!r.buying) return isRegional(r) ? "Historique en construction depuis le 24/11/2026 : la règle demande 250 séances." : "Trop peu de séances : la règle en demande 250.";
  if (r.buying === "signal") return `Clôture au-dessus de ${level}, son plus haut de 30 séances : la règle l'achète, avec un stop à ${fpx(r.stop)}.`;
  if (r.buying === "sans_acces") return `Clôture au-dessus de ${level} : la règle l'achèterait, mais elle est hors de votre portée.`;
  if (r.buying === "regime") return r.trend ? `Au-dessus de sa moyenne de 150 séances (${gap}), mais les achats de cryptos attendent le bitcoin.`
    : `Sous sa moyenne de 150 séances (${gap}), et les achats de cryptos attendent le bitcoin.`;
  if (r.buying === "baisse") return `Sous sa moyenne de 150 séances (${gap}) : la règle n'achète pas.`;
  if (!((r.m90 || 0) > 0)) return "Au-dessus de sa moyenne de 150 séances, mais en baisse sur 90 séances : la règle attend.";
  if (left == null) return "Au-dessus de sa moyenne de 150 séances.";
  return left > 0 ? `Au-dessus de sa moyenne de 150 séances : achat si la clôture dépasse ${level} (${fpct(left, 1)}).`
    : `Au-dessus de ${level} en ce moment : c'est la clôture qui décide.`;
}
export const tone = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");

// ---------- Lecture ----------
// Rien n'est encore lu (premier démarrage, nouvelle version) : dit partout, jamais remplacé par des zéros.
export const UNREAD = "Pas encore de lecture : la première se fait dans le quart d'heure, bot en marche.";
export const NOT_YET = "pas encore lues";
// Une lecture gardée `age` millisecondes, partagée par les pages.
const kept = new Map();                    // adresse → { t, v }
export async function read(path, age) {
  const hit = kept.get(path);
  if (hit && Date.now() - hit.t < age) return hit.v;
  const v = await api(path);
  kept.set(path, { t: Date.now(), v });
  return v;
}
export const readValues = (section = "") => read("/api/values" + (section ? `?section=${section}` : ""), 55000);
// Les six sections ; vos positions fictives comptent aussi dans la pastille de l'onglet Positions.
export async function readOverview() {
  const o = await read("/api/overview", 14000);
  countFictional(((o.trial || {}).positions || []).length);
  return o;
}
// Votre choix a changé : ce qui est « à vous » aussi.
export const forget = () => kept.clear();
