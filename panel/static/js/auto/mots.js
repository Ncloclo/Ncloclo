// Panneau TrendGuard, « Trading auto » : les mots. Le serveur répond par des codes
// (trendguard/equipe*.py) ; ici, ils deviennent des phrases, que le panneau
// traduit comme tout texte affiché.

import { fdate, nf } from "../core.js";
import { sum } from "../trading/mots.js";
import { short } from "../valeurs.js";

export const SECTIONS = { crypto: "Cryptos", forex: "Devises", commodities: "Matières premières", indices: "Indices", stocks: "Actions", bonds: "Obligations" };

// ---------- D'où vient la technique d'une section ----------
export const STATUS = {
  retenue: ["up", "Retenue", "Elle a réussi toutes les épreuves de l'étude."],
  essai: ["warn", "À l'essai", "Assez bonne pour être suivie en argent fictif, pas assez pour qu'on y croie déjà."],
  regle: ["muted", "Règle du bot", "Aucune technique ne fait mieux ici que la règle gelée du bot."],
  ecart: ["down", "À l'écart", "Aucune technique ne gagne ici après frais : la section reste en dehors."],
};
export const TRIALS = { trades: "assez de trades", gain: "un gain au-delà de la marge d'erreur", frais: "les frais doublés", retard: "un jour de retard", voisins: "des réglages voisins",
  sans_meilleur: "sans sa meilleure valeur", moities: "la moitié des valeurs", hasard: "mieux que des achats au hasard", essais: "le nombre d'essais" };
export const EVERY = { jour: "décide chaque jour", semaine: "décide une fois par semaine", mois: "décide une fois par mois", an: "décide une fois par an" };
export const HEALTH = { surveillee: "Ses trades font moins que prévu : ses achats sont réduits de moitié.", suspendue: "Ses trades déçoivent : la section n'achète plus." };

// ---------- La réunion ----------
export const TROUBLE = { donnees: "ses cours n'ont pas encore été lus", vieux: "ses clôtures sont trop anciennes, rien ne s'achète", ...HEALTH };
const REFUSED = {
  gel: () => "Perte du jour trop forte : aucun achat avant demain.",
  lot: (i) => `Un lot entier (${sum(Math.round(i.least))}) dépasse la part de cette section.`,
  minimum: () => "Somme trop petite pour un ordre.",
  especes: () => "Plus assez d'argent libre.",
  cours: () => "Son cours ne se lit pas en ce moment.",
  pause: () => "L'équipe vient d'être mise en pause.",
};
export const refusal = (i) => (REFUSED[i.refused] || (() => "Ordre refusé."))(i);
export const LEFT = { stop: "clôture sous son stop", propre: "sa technique le demande", objectif: "objectif atteint", temps: "durée prévue écoulée", fin: "elle n'est plus cotée",
  suiveur: "stop suiveur", manuel: "vendue par l'équipe" };
const AGAINST = {
  precipite: () => "hausse déjà précipitée en un mois",
  annee: () => "en baisse sur un an",
  agite: () => "valeur très agitée",
  jumeau: (i) => `même pari que ${i.twin ? short(i.twin) : "une position déjà tenue"}`,
};
export const objection = (i, why) => why.split(" ").filter(Boolean).map((w) => (AGAINST[w.split(":")[0]] || (() => ""))(i)).filter(Boolean).join(", ");
export const VIEW = { pour: ["up", "pour"], contre: ["down", "contre"], sans_avis: ["muted", "sans avis"] };

// ---------- Les agents ----------
const NAMES = { contradicteur: "Contradicteur", local: "Modèle de ce PC", claude: "Claude", openai: "ChatGPT", gemini: "Gemini", mistral: "Mistral", grok: "Grok", deepseek: "DeepSeek" };
export const adviser = (by) => NAMES[by] || by;
export function working(busy) {                          // ce que fait l'équipe en ce moment
  const [who, on] = String(busy || "").split(":");
  if (who === "specialiste") return `En réunion : ${SECTIONS[on] || "les sections"}…`;
  if (who === "conseillers") return "En réunion : les conseillers donnent leur avis…";
  if (who === "auditeur") return "En réunion : les avis sont notés…";
  return "";
}

// ---------- Nombres ----------
export const share = (v, d = 0) => (v == null ? "–" : `${nf(d).format(v * 100)} %`);
export const signedShare = (v, d = 1) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf(d).format(Math.abs(v) * 100)} %`);
export const evening = (iso) => (iso ? fdate(iso) : "–");
