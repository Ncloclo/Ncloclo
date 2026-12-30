// Panneau TrendGuard, « Trading manuel » : les mots. Le serveur répond par des
// codes (trendguard/manuel_controle.py, manuel_moteur.py, reperes.py) ; ici, ils
// deviennent des phrases, que le panneau traduit comme tout texte affiché.

import { fmax2, fpx, ftime, fusd, nf } from "../core.js";
import { short } from "../valeurs.js";

// ---------- Nombres ----------
export const sum = (v) => (v == null ? "–" : `${nf(v === Math.round(v) ? 0 : 2).format(v)} USDT`);
export const gain = (v) => (v == null ? "–" : (v >= 0.005 ? "+" : "") + fusd(v));
export const many = (n, word) => `${nf(0).format(n)} ${word}${n > 1 ? "s" : ""}`;
export const part = (v, d = 1) => (v == null ? "–" : `${nf(d).format(v)} %`);
export const bare = (v) => String(v).replace(".", nf(1).format(1.5)[1]);        // un nombre à écrire dans un champ : « 1,5 » ou « 1.5 »
export function lasting(sec) {                           // une durée : « 3 h 20 », « 12 jours »
  if (sec == null) return "–";
  if (sec < 3600) return `${Math.max(1, Math.round(sec / 60))} min`;
  if (sec < 2 * 86400) return `${Math.floor(sec / 3600)} h ${String(Math.round((sec % 3600) / 60) % 60).padStart(2, "0")}`;
  return `${Math.round(sec / 86400)} jours`;
}

// ---------- Ordres ----------
export const KINDS = [
  { id: "marche", name: "Au marché", help: "Acheté tout de suite, au cours affiché." },
  { id: "limite", name: "Limite", help: "Acheté si le cours descend jusqu'à votre limite, jamais plus cher." },
  { id: "stop", name: "Stop d'achat", help: "Acheté si le cours monte jusqu'à votre seuil : on suit une cassure." },
  { id: "stop_limite", name: "Stop-limite", help: "Armé à votre seuil, puis acheté à votre limite au plus." },
];
export const kindName = (id) => (KINDS.find((k) => k.id === id) || KINDS[0]).name;
export const LIVES = [["", "Jusqu'à annulation"], ["1j", "1 jour"], ["7j", "7 jours"], ["30j", "30 jours"]];
// Ce que dit un ordre en attente.
export function waiting(o) {
  if (o.kind === "limite") return `Achat à ${fpx(o.limit)} ou moins`;
  if (o.kind === "stop") return `Achat si le cours atteint ${fpx(o.trigger)}`;
  if (o.kind === "stop_limite") return o.armed ? `Armé : achat à ${fpx(o.limit)} au plus` : `Armé à ${fpx(o.trigger)}, puis achat à ${fpx(o.limit)} au plus`;
  return o.opens ? `Achat à l'ouverture, le ${ftime(o.opens)}` : "Achat à l'ouverture";
}

// ---------- Refus et avertissements ----------
const REFUSED = {
  limite_absente: () => "Écrivez votre limite d'achat.",
  declenchement_absent: () => "Écrivez le cours qui déclenche l'achat.",
  stop_haut: (x) => `Le stop doit rester sous le cours d'achat (${fpx(x.entry)}).`,
  objectif_bas: (x) => `L'objectif doit dépasser le cours d'achat (${fpx(x.entry)}).`,
  suiveur: (x) => `Le stop suiveur se règle entre ${fmax2.format(x.least)} % et ${fmax2.format(x.most)} %.`,
  risque_sans_stop: () => "Une somme calculée d'après le risque demande un stop.",
  trop: (x) => `${x.most} ordres et positions au plus à la fois.`,
  somme: () => "Écrivez la somme à engager.",
  minimum: (x) => (x.lot ? `Cette valeur s'achète par lot entier : ${sum(x.lot)} au moins.` : `Le plus petit achat est de ${sum(x.least)}.`),
  especes: (x) => `Il ne reste que ${fusd(x.free)} de libre.`,
};
const WARNED = {
  sans_stop: () => "Sans stop, toute la somme est exposée.",
  stop_serre: (x) => `Stop serré : les frais coûtent ${part(x.share, 0)} de ce que vous risquez.`,
  risque: (x) => `Cet ordre risque ${part(x.share)} de votre bourse : quelques pertes de suite coûteraient cher.`,
  risque_total: (x) => `Avec cet ordre, vos positions risquent ensemble ${part(x.share)} de votre bourse.`,
  ratio: (x) => `Vous visez ${nf(1).format(x.ratio)} pour 1 risqué : il faut gagner ${part(100 / (1 + x.ratio), 0)} du temps pour ne pas perdre.`,
  gros: (x) => `Cette position pèserait ${part(x.share, 0)} de votre bourse.`,
  parite: () => "Parité fixe, ou tenue par sa banque centrale : ce cours ne bouge presque pas.",
  estime: (x) => `Coût estimé pour cette valeur : ${part(x.cost, 2)} par ordre.`,
  aussitot: () => "Ce cours est déjà atteint : l'ordre s'exécutera aussitôt.",
};
const said = (table, found) => Object.entries(found || {}).filter(([code]) => table[code]).map(([code, x]) => table[code](x));
export const refusals = (r) => said(REFUSED, r.refused);
export const warnings = (r) => said(WARNED, r.warned);

// ---------- Ce qui se passe ----------
export const HOW = { stop: "stop", suiveur: "stop suiveur", objectif: "objectif", manuel: "vendu par vous" };
const WHY_NOT = { vous: "à votre demande", sous_stop: "le cours était déjà sous votre stop", sur_objectif: "le cours était déjà au-dessus de votre objectif",
  lie: "l'ordre lié s'est exécuté" };
export const ACTED = { ordre: ["muted", "Ordre posé"], achat: ["up", "Achat"], vente: ["down", "Vente"], allegement: ["warn", "Vente partielle"],
  expire: ["muted", "Ordre expiré"], annule: ["muted", "Ordre annulé"], change: ["muted", "Modifié"] };
export const detail = (e) => (e.what === "vente" || e.what === "allegement" ? HOW[e.why] || "" : e.what === "annule" ? WHY_NOT[e.why] || "" : "");
// En une phrase, pour une annonce ; "" : rien qui mérite d'être annoncé.
export function told(e) {
  const n = short(e), at = fpx(e.price);
  if (e.what === "achat") return `${n} : acheté à ${at}.`;
  if (e.what === "vente") return `${n} : vendu à ${at}, ${gain(e.pnl)} (${HOW[e.why] || e.why}).`;
  if (e.what === "allegement") return `${n} : une part vendue à ${at}, ${gain(e.pnl)}.`;
  if (e.what === "expire") return `${n} : ordre arrivé à la fin de sa validité.`;
  if (e.what === "ordre") return `${n} : ordre posé.`;
  if (e.what === "annule") return `${n} : ordre annulé, ${WHY_NOT[e.why] || ""}.`;
  return e.what === "change" ? `${n} : modifié.` : "";
}

// ---------- Séance ----------
// [variation, ce qu'elle mesure] : 24 heures pour une crypto, sinon depuis la clôture d'avant.
export const move = (x, crypto) => [x.change, crypto ? "Sur 24 heures" : "Depuis la clôture d'avant"];
// [couleur, texte] : ouverte ou non, et le retard de la source.
export function session(x) {
  if (x.price == null) return ["muted", "Cours non lu"];
  if (!x.open) return ["muted", x.opens ? `Fermé · ouvre le ${ftime(x.opens)}` : "Fermé"];
  return x.late > 90 ? ["watch", `Différé de ${Math.round(x.late / 60)} min`] : ["up", "En direct"];
}

// ---------- Alertes ----------
// Nature, phrase du choix, unité du niveau, niveau proposé d'après le cours.
export const ALERTS = [
  { id: "au_dessus", name: "Le cours passe au-dessus de", unit: "", start: (p) => p * 1.02 },
  { id: "en_dessous", name: "Le cours passe sous", unit: "", start: (p) => p * 0.98 },
  { id: "hausse", name: "Hausse depuis la dernière clôture", unit: "%", start: () => 5 },
  { id: "baisse", name: "Baisse depuis la dernière clôture", unit: "%", start: () => 5 },
  { id: "rsi_haut", name: "RSI 14 au-dessus de, à la clôture", unit: "", start: () => 70 },
  { id: "rsi_bas", name: "RSI 14 sous, à la clôture", unit: "", start: () => 30 },
  { id: "moyenne_haut", name: "Clôture au-dessus de sa moyenne", unit: "séances", start: () => 150 },
  { id: "moyenne_bas", name: "Clôture sous sa moyenne", unit: "séances", start: () => 150 },
  { id: "plus_haut", name: "Clôture au plus haut", unit: "séances", start: () => 30 },
  { id: "plus_bas", name: "Clôture au plus bas", unit: "séances", start: () => 30 },
];
export function condition(a) {
  const n = fmax2.format(a.level);
  return { au_dessus: `Cours au-dessus de ${fpx(a.level)}`, en_dessous: `Cours sous ${fpx(a.level)}`, hausse: `Hausse de ${n} % depuis la dernière clôture`,
    baisse: `Baisse de ${n} % depuis la dernière clôture`, rsi_haut: `RSI au-dessus de ${n} à la clôture`, rsi_bas: `RSI sous ${n} à la clôture`,
    moyenne_haut: `Clôture au-dessus de sa moyenne de ${n} séances`, moyenne_bas: `Clôture sous sa moyenne de ${n} séances`,
    plus_haut: `Clôture au plus haut de ${n} séances`, plus_bas: `Clôture au plus bas de ${n} séances` }[a.kind] || a.kind;
}
export const rang = (f) => `Alerte, ${short(f)} : ${condition(f)}.`;
