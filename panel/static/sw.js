// Application installable (PWA) : l'interface s'ouvre même si le réseau
// est lent ; les données (/api/) ne sont jamais mises en cache.
const CACHE = "trendguard-panneau-v37";
const SHELL = [
  "/",
  "/app.css",
  "/app.js",
  "/js/core.js",
  "/js/charts.js",
  "/js/indicateurs.js",
  "/js/analyse.js",
  "/js/etat.js",
  "/js/navigation.js",
  "/js/detail.js",
  "/js/zoom.js",
  "/js/connexion.js",
  "/js/assistant.js",
  "/js/dialogue.js",
  "/js/itineraire.js",
  "/js/rapport.js",
  "/js/formes.js",
  "/js/etudes.js",
  "/js/ecole.js",
  "/js/entrainement.js",
  "/js/contenus.js",
  "/js/somme.js",
  "/js/valeurs.js",
  "/js/liste.js",
  "/js/recherche.js",
  "/js/six.js",
  "/js/pages/actualites.js",
  "/js/pages/comptes.js",
  "/js/pages/cryptos.js",
  "/js/pages/marches.js",
  "/js/pages/pays.js",
  "/js/pages/brvm.js",
  "/js/pages/courtiers.js",
  "/js/pages/bourses.js",
  "/js/pages/graphiques.js",
  "/js/pages/journal.js",
  "/js/pages/positions.js",
  "/js/pages/reglages.js",
  "/js/pages/sections.js",
  "/js/pages/tableau.js",
  "/js/pages/trading.js",
  "/js/pages/auto.js",
  "/js/auto/mots.js",
  "/js/auto/reunion.js",
  "/js/auto/suivi.js",
  "/js/auto/techniques.js",
  "/js/trading/bilan.js",
  "/js/trading/bureau.js",
  "/js/trading/cadre.js",
  "/js/trading/carnet.js",
  "/js/trading/gestes.js",
  "/js/trading/graphiques.js",
  "/js/trading/marche.js",
  "/js/trading/mots.js",
  "/js/trading/pieces.js",
  "/js/trading/place.js",
  "/js/trading/rejeu.js",
  "/js/trading/reperes.js",
  "/js/trading/seuils.js",
  "/js/trading/tableaux.js",
  "/js/trading/ticket.js",
  "/js/trading/traits.js",
  "/js/pages/valeurs.js",
  "/js/pages/veille.js",
  "/js/pages/paiements.js",
  "/js/pages/analyste.js",
  "/js/pages/videos.js",
  "/js/pages/atelier.js",
  "/js/i18n.js",
  "/js/i18n/en.js",
  "/js/geo.js",
  "/js/langue.js",
  "/icon.svg",
  "/manifest.webmanifest",
  "/vendor/lightweight-charts.standalone.production.js",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request)
    .then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(e.request, copy));
      return res;
    })
    .catch(() => caches.match(e.request).then((r) => r || caches.match("/"))));
});
