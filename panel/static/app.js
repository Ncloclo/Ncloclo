// Panneau TrendGuard : point d'entrée. Données : API JSON du serveur local
// (panel/server.py) ; tout texte venant des données passe par textContent.
//
// Organisation (panel/static/js/) :
//   core.js        outils communs : formats, DOM, préférences, chargement, API
//   charts.js      graphiques communs : options, flèches, stops, courbes animées
//   indicateurs.js calculs des indicateurs techniques (purs, testés)
//   analyse.js     graphique d'analyse : prix, indicateurs, panneaux, lecture
//   valeurs.js     une valeur de toute section : nom, état pour la règle, lecture
//   liste.js       liste de valeurs : recherche, filtres, tri, cartes ou lignes
//   recherche.js   chercher une valeur parmi toutes ; six.js : les six sections
//   etat.js        état du bot, barre du haut, bouton AUTO
//   navigation.js  onglets, rafraîchissement de la page affichée
//   detail.js      fenêtre de détail d'un graphique
//   connexion.js   mot de passe du panneau
//   assistant.js   Rachelle ; rapport.js : rapport quotidien, sécurité
//   etudes.js      ce que le bot étudie (carte de l'Atelier)
//   somme.js       somme minimale selon le nombre de valeurs (page Vos sections)
//   i18n.js        langue du panneau (dictionnaires i18n/*.js, traduction de
//                  l'appareil) ; geo.js : pays de l'appareil ; langue.js : choix
//   trading/*.js   les parties du trading manuel : bureau.js (ce que la page sait),
//                  graphiques.js, cadre.js, gestes.js, traits.js, seuils.js et
//                  place.js (graphiques, dessins, niveaux que l'on déplace),
//                  ticket.js, tableaux.js, reperes.js, carnet.js, marche.js,
//                  bilan.js, rejeu.js ; mots.js et pieces.js : phrases et formes
//   pages/*.js     une page par onglet, qui s'enregistre elle-même ; marches.js :
//                  une page par section, la même pour les six

import { $, $$, cssVar, onUnauthorized, prefs } from "./js/core.js";
import { restyleCharts } from "./js/charts.js";
import { closeChat } from "./js/assistant.js";
import { refreshStatus, S } from "./js/etat.js";
import { currentTab, menuOpen, refreshTab, route, setMenu, tick } from "./js/navigation.js";
import { handleDetailEscape, restyleDetail } from "./js/detail.js";
import { showLogin } from "./js/connexion.js";
import { readOverview } from "./js/valeurs.js";
import "./js/pages/tableau.js";
import "./js/pages/comptes.js";
import { restyleAuto } from "./js/pages/auto.js";
import { restyleTrading } from "./js/pages/trading.js";
import "./js/pages/sections.js";
import "./js/pages/valeurs.js";
import "./js/pages/actualites.js";
import { flashBuy } from "./js/pages/graphiques.js";
import "./js/pages/cryptos.js";
import "./js/pages/marches.js";
import "./js/pages/pays.js";
import "./js/pages/brvm.js";
import "./js/pages/courtiers.js";
import "./js/pages/bourses.js";
import "./js/pages/positions.js";
import "./js/pages/veille.js";
import "./js/pages/journal.js";
import "./js/pages/reglages.js";
import "./js/pages/analyste.js";
import "./js/pages/videos.js";
import "./js/pages/paiements.js";
import "./js/pages/atelier.js";
import { startGeo } from "./js/geo.js";

onUnauthorized(() => showLogin());      // session expirée

// ---------- Thème ----------
function applyTheme(mode) {
  if (mode === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = mode;
  prefs.set("theme", mode);
  $$("[data-theme-set]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.themeSet === mode)));
  $('meta[name="theme-color"]').setAttribute("content", cssVar("--bg"));
  restyle();
}
function restyle() {                       // les graphiques relisent les couleurs du thème
  restyleCharts();
  restyleDetail();
  restyleTrading();
  restyleAuto();
}
$("#theme-btn").addEventListener("click", () => {
  const dark = cssVar("color-scheme") !== "light";
  applyTheme(dark ? "light" : "dark");
});
$$("[data-theme-set]").forEach((b) => b.addEventListener("click", () => applyTheme(b.dataset.themeSet)));
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", restyle);

// ---------- Achat en temps réel ----------
// Annoncé par etat.js : les pages qui le montrent se redessinent, la carte
// de la crypto achetée s'illumine.
document.addEventListener("tg:achat", (e) => {
  if (!["dash", "values", "charts", "positions", "assets"].includes(currentTab())) return;
  refreshTab(true).then(() => flashBuy(e.detail.asset));
});

// ---------- Clavier ----------
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (menuOpen()) { setMenu(false); $("#menu-btn").focus(); return; }
  if (!handleDetailEscape(e) && !$("#chat").hidden) closeChat();
});

// ---------- Démarrage ----------
applyTheme(prefs.get("theme", "auto"));
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("sw.js").catch(() => { /* application installable : facultatif */ });
}
// Pays et langue de l'appareil, puis la première page.
refreshStatus()
  .then(() => startGeo().catch(() => { /* données géographiques indisponibles : langue gardée */ }))
  .then(() => {
    route();
    setInterval(tick, 1000);
    // La pastille de l'onglet Positions, juste sur toutes les pages.
    if (S) readOverview().catch(() => { /* la page qui montre vos sections le dira */ });
  });
