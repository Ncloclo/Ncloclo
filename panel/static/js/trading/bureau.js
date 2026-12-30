// Panneau TrendGuard, « Trading manuel » : ce que la page sait, en un seul
// endroit. La dernière lecture de la bourse fictive (/api/trading), la valeur
// choisie et sa fiche, l'ordre en préparation. Chaque partie de la page suit les
// sujets qui la regardent (`follow`) et prévient les autres (`tell`) : aucune n'en
// connaît une autre.
//
// Sujets : « bourse » (nouvelle lecture), « valeur » (une autre valeur est
// choisie), « fiche » (son cours, ses coûts), « ordre » (l'ordre en préparation a
// changé), « niveau » (un niveau déplacé sur le graphique), « vue » (une autre vue
// de la page), « exemple » (un rejeu demandé d'ici).

import { api, prefs, toast } from "../core.js";
import { rang, told } from "./mots.js";

export const B = { view: null, key: prefs.get("trade:key", "btc/usdt"), sheet: null, draft: null };
const heard = new Map();
export function follow(subject, fn) { heard.set(subject, [...(heard.get(subject) || []), fn]); }
export function tell(subject, what) { (heard.get(subject) || []).forEach((fn) => fn(what)); }

// ---------- La bourse ----------
const LOUD = 4;                                          // annonces d'un coup, au plus
const seen = new Set();
let first = true;
// Ce qui s'est passé depuis la dernière lecture : un ordre exécuté, une position
// vendue, une alerte. Un achat fait dire « acheté », pas aussi « ordre posé ».
function announce(view) {
  const fresh = (rows, id) => rows.filter((x) => { const k = id(x); return !seen.has(k) && seen.add(k); });
  const done = fresh(view.log, (e) => `${e.what}|${e.id}|${e.at}`), rung = fresh(view.marks.fired, (f) => `${f.kind}|${f.key}|${f.at}`);
  if (first) { first = false; return; }
  const bought = new Set(done.filter((e) => e.what === "achat").map((e) => e.id));
  const said = [...done.filter((e) => !(e.what === "ordre" && bought.has(e.id))).map(told), ...rung.map(rang)].filter(Boolean);
  said.slice(-LOUD).forEach((text) => toast(text, "ok"));
}
export function take(view) {
  B.view = view;
  announce(view);
  tell("bourse", view);
}
let turn = 0;                                            // une lecture partie avant un clic n'en efface pas le résultat
export async function refresh() {
  const mine = turn, view = await api("/api/trading");
  if (mine === turn) take(view);
}

// Une demande au serveur : la réponse, ou null si elle est refusée (dite).
export async function act(path, body, btn) {
  if (btn) btn.disabled = true;
  turn += 1;
  try {
    const r = await api("/api/trading/" + path, { body });
    turn += 1;
    if (r.trading) take(r.trading);
    return r;
  } catch (e) {
    toast(e.message, "err");
    return null;
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ---------- La valeur choisie ----------
let asked = 0;
export let sheetAt = 0;                                  // heure de la dernière demande
export async function readSheet() {
  const mine = asked += 1, key = B.key;
  sheetAt = Date.now();
  const got = await api("/api/trading/value?key=" + encodeURIComponent(key));
  if (mine !== asked) return;                            // une autre valeur a été choisie entre-temps
  B.sheet = got;
  tell("fiche", got);
}
export function choose(key) {
  if (key === B.key && B.sheet) return;
  B.key = key;
  B.sheet = null;
  prefs.set("trade:key", key);
  tell("valeur", key);
  readSheet().catch((e) => toast(e.message, "err"));
}
// D'une autre page, ou d'une autre vue : cette valeur, prête à être tradée.
export function trade(key) {
  choose(key);
  tell("vue", "trade");
  location.hash = "#trading";
}
