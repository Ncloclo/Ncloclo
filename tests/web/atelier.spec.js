// Page « Atelier » du panneau (pages/atelier.js), en démonstration : la page
// s'ouvre depuis le menu et depuis la barre de Réglages, dit que l'Atelier
// est indisponible en démonstration et garde l'éditeur fermé. Les agents
// vidéo (trendguard/video_strategie.py) : leur carte, cachée en
// démonstration, montre une analyse finie (réponse du serveur simulée).
import { test, expect } from "@playwright/test";

const BASE = "http://127.0.0.1:8799";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => { try { localStorage.setItem("tg:wait", "0"); } catch { /* bloqué */ } });
});

test("atelier : ouvert depuis Réglages, fermé en démonstration", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(BASE + "/#settings");
  await page.locator("#page-settings .at-bar [data-go='atelier']").click();
  await expect(page).toHaveURL(/#atelier$/);
  await expect(page.locator("#page-title")).toHaveText("Atelier");
  await expect(page.locator("#page-atelier .at-tools")).toHaveText("Atelier indisponible en démonstration.");
  await expect(page.locator("#page-atelier .at-ed-state")).toContainText("Fermé : éditeur fermé en démonstration");
  await expect(page.locator("#at-code")).toBeDisabled();
  await expect(page.locator("#page-atelier .at-notes li")).toHaveCount(6);
  await expect(page.locator("#page-atelier .at-notes li").last()).toContainText("aucune vidéo n'est téléchargée");
  await expect(page.locator("#at-learn")).toBeHidden();                    // apprentissage continu : pas en démonstration
  await expect(page.locator("#cs-card")).toBeHidden();                     // conseiller : pas en démonstration
  await expect(page.locator("#at-strat")).toBeHidden();                    // agents vidéo : pas en démonstration
  await expect(page.locator(".tab[data-tab='atelier']")).toHaveAttribute("aria-current", "page");
  expect(errors).toEqual([]);
});

const ID = "a1b2c3d4e5f6";
const row = (calmar, cagr, dd, trades) => ({ calmar, cagr, baisse_max: dd, trades, sur_un_an: true });
const short = (total, dd, trades) => ({ calmar: 9.9, cagr: 99, total, baisse_max: dd, trades, sur_un_an: false });
const side = (judge) => ({
  periodes: { "2018-2022": row(1.17, 11.2, -9.6, 95), "depuis 2023": row(0.23, 3.8, -16.5, 72), "jamais vue": short(-0.4, -3.8, 3) },
  frais_doubles: { "2018-2022": row(1.01, 9.9, -9.9, 95), "depuis 2023": row(0.12, 2.1, -17.2, 72) },
  juge: judge,
});
const STEPS = [
  ["oreille", "L'oreille : transcription horodatée (Whisper, sur ce PC)", "fait", "42 ligne(s), langue fr"],
  ["oeil", "L'œil : images de la vidéo, texte à l'écran (RapidOCR), graphique (modèle de vision local)", "fait", "1 image(s) lue(s)"],
  ["analyste", "L'analyste : règles relevées par motifs et par le modèle local", "fait", "2 règle(s) par motifs, 1 par le modèle local"],
  ["verificateur", "Le vérificateur : chaque règle doit avoir sa preuve dans la vidéo", "fait", "2 règle(s) avec leur preuve, 1 écartée(s) sans preuve"],
  ["traducteur", "Le traducteur : règles traduites en briques testables (liste fermée)", "fait", "1 condition(s) d'achat, 2 de vente"],
  ["testeur", "Le testeur : stratégie rejouée sur les données du bot (journalier)", "fait", "21 cryptos, 3 période(s)"],
  ["juge", "Le juge : règle fixée d'avance, face à TrendGuard et à BTC conservé", "fait", "La règle du bot tient"],
].map(([id, label, status, detail]) => ({ id, label, status, detail }));
const REPORT = {
  id: ID, name: "ma vidéo.mp4", kind: "video", status: "fini", error: "", at: "2026-12-22T10:00:00+00:00",
  unites: { "1d": 2 }, steps: STEPS,
  periodes: [{ nom: "2018-2022" }, { nom: "depuis 2023" }, { nom: "jamais vue" }],
  spec: {
    entree: [{ type: "cassure", params: { jours: 20 }, dit: { jours: true }, par: "motifs", note: "",
      preuve: "[00:01:10] « J'achète quand le prix casse le plus haut des 20 derniers jours »",
      texte: "clôture au-dessus du plus haut des 20 jours précédents" }],
    sortie: [
      { type: "stop_volatilite", params: { multiple: 3 }, dit: { multiple: false }, par: "bot", preuve: "",
        note: "ajouté : aucun stop de la vidéo n'est testable (celui du bot)", texte: "stop initial à 3 × la volatilité sous l'achat" },
      { type: "canal_bas", params: { jours: 10 }, dit: { jours: false }, par: "modèle local", note: "",
        preuve: "[00:02:40] « Je vends quand le prix clôture sous le plus bas »", texte: "vente sous le plus bas des 10 jours précédents" },
    ],
    stop_ajoute: true,
  },
  alertes: [{ code: "promesse", titre: "Promesse de gain",
    detail: "La vidéo promet un gain ou un taux de réussite très élevé : aucune stratégie ne garantit un gain, et un taux de réussite ne dit rien du gain moyen par trade.",
    preuve: "[00:00:03] « This RSI strategy has a 95% win rate, guaranteed profits. »" }],
  resultats: {
    telle_quelle: side({ assez_de_trades: true, bat_trendguard: false, tient_frais_doubles: false }),
    avec_regime: side({ assez_de_trades: true, bat_trendguard: false, tient_frais_doubles: false }),
    frais: { distance_mediane: 9.8, distance_serree: 7.3, poids_median: 4.1, poids_serre: 5.5 },
  },
  reference: {
    trendguard: { "2018-2022": row(1.62, 41, -25, 138), "depuis 2023": row(0.95, 32, -34, 180), "jamais vue": short(9.5, -8, 12) },
    trendguard_frais_doubles: { "2018-2022": row(1.4, 37, -26, 138), "depuis 2023": row(0.8, 28, -35, 180) },
    btc: { "2018-2022": row(0.3, 4.4, -77, null), "depuis 2023": row(0.8, 41, -53, null), "jamais vue": short(-20.5, -32, null) },
  },
  verdict: { code: "ne_bat_pas", texte: "La règle du bot tient : cette stratégie ne bat pas TrendGuard (Calmar) sur 2018-2022 et depuis 2023 à la fois, ou pas avec des frais doublés. Rien ne change dans le bot." },
  ecartees: [{ regle: "RSI 14 jours sous 30 (survente)", raison: "aucune trace dans la vidéo (ni la règle ni ses mots)" }],
  frames: [{ t: "00:01:12", texte: "BUY > HIGH 20", vision: "graphique en chandeliers, une cassure" }],
  remarques: ["achat en tendance"], notes: [],
};

test("atelier : les agents vidéo montrent une stratégie rejouée et jugée", async ({ page }) => {
  const errors = [], posted = [];
  page.on("pageerror", (e) => errors.push(e.message));
  let busy = null;
  await page.route("**/api/atelier", async (route) => {                  // un PC avec sa bibliothèque et ses agents
    const res = await route.fetch();
    const json = await res.json();
    json.library = {
      tools: { pdf: true, ocr: true, vision: false, whisper: true, ffmpeg: true },
      summary: { count: 2, bytes: 25_000_000, passages: 40 }, kinds: { video: "vidéo", lecon: "leçon" },
      items: [{ id: ID, name: "ma vidéo.mp4", kind: "video", status: "lu", size: 25_000_000, added: "2026-12-22T09:00:00+00:00", passages: 39 },
        { id: "0f0f0f0f0f0f", name: "Une leçon", kind: "lecon", status: "lu", size: 120, added: "2026-12-22T09:00:00+00:00", passages: 1 }],
    };
    json.strategies = { busy, items: busy ? [] : [REPORT], excluded: ["synthese", "web", "youtube", "avis_ia", "lecon", "autre"], min_trades: 30 };
    await route.fulfill({ response: res, json });
  });
  await page.route("**/api/atelier/strategie", async (route) => {
    posted.push(route.request().postDataJSON());
    busy = ID;
    await route.fulfill({ json: { ok: true, message: "Analyse lancée : les agents travaillent sur ce PC." } });
  });
  await page.goto(BASE + "/#atelier");
  const card = page.locator("#at-strat");
  await expect(card).toBeVisible();
  const one = card.locator(".vs-one");
  await expect(one).toHaveCount(1);
  await expect(one.locator(".at-item-top")).toContainText("🎬 ma vidéo.mp4");
  await expect(one.locator(".vs-tags")).toContainText("la règle du bot tient");
  await expect(one.locator(".vs-steps li")).toHaveCount(7);                // les sept agents, repliés une fois fini
  await expect(one.locator(".vs-steps")).toBeHidden();
  await one.getByText("Le parcours des agents").click();
  await expect(one.locator(".vs-steps")).toBeVisible();
  await expect(one.locator(".vs-proof").first()).toHaveAttribute("translate", "no");   // la citation reste telle quelle
  await expect(one.locator(".vs-rules").first()).toContainText("clôture au-dessus du plus haut des 20 jours précédents");
  await expect(one.getByText("stop du bot")).toBeVisible();
  await expect(one.getByText("valeur usuelle")).toHaveCount(1);              // 10 jours jamais dit : pas pour le stop du bot
  await expect(one.locator(".alert-list li")).toContainText("Promesse de gain");
  const table = one.locator(".vs-table");
  await expect(table.locator("thead th")).toHaveText(["Période", "Vidéo telle quelle", "Vidéo + régime du bot", "TrendGuard", "BTC conservé"]);
  await expect(table.locator("tbody tr")).toHaveCount(5);                   // 3 périodes, puis 2 avec des frais doublés
  await expect(table.locator("tbody tr").first().locator("td").last()).not.toContainText("trades");   // BTC conservé : aucun trade
  const unseen = table.locator("tbody tr").nth(2);                         // moins d'un an : le total, ni Calmar ni rythme annuel
  await expect(unseen.locator("td").nth(3)).toContainText("+9,5 % sur la période");
  await expect(unseen).not.toContainText("Calmar");
  await expect(unseen).not.toContainText("par an");
  await expect(one.locator(".vs-flags li").first()).toContainText("au moins 30 trades par période");
  await expect(one.locator(".vs-verdict")).toContainText("Rien ne change dans le bot.");
  await expect(one.getByText("Règles écartées (1)")).toBeVisible();

  const lib = page.locator("#page-atelier .at-list");
  await expect(lib.locator(".at-item").nth(1).getByRole("button", { name: "Analyser la stratégie" })).toHaveCount(0);   // une leçon : non
  await lib.locator(".at-item").first().getByRole("button", { name: "Analyser la stratégie" }).click();
  await expect(page.locator(".toast", { hasText: "Analyse lancée" })).toBeVisible();
  expect(posted).toEqual([{ id: ID }]);
  await expect(lib.locator(".at-item").first().getByRole("button", { name: "Analyse en cours…" })).toBeDisabled();
  expect(errors).toEqual([]);
});
