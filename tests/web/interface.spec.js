// Organisation du panneau : onglets rangés, cartes de graphiques vivantes,
// courbes animées, contrôles harmonisés (panneau en démonstration, sans réseau).
import { test, expect } from "@playwright/test";

const BASE = "http://127.0.0.1:8799";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => { try { localStorage.setItem("tg:wait", "0"); } catch { /* bloqué */ } });
});

function watchErrors(page) {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text());
  });
  return errors;
}

const chart = (page, name) => page.locator("#chart-grid .chart-card", { has: page.locator("h2", { hasText: name }) });
async function botCryptos(page) {                                // la page Cryptos, vue « Celles du bot »
  await page.goto(BASE + "/#assets");
  await page.locator('[data-cview="bot"]').click();
  await expect(page.locator("#asset-grid .asset")).toHaveCount(21);
}

test("onglets rangés par usage, nombre de positions sur l'onglet", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#dash");
  await expect(page.locator(".tab-group")).toHaveText(["Mon bot", "Trading", "Les six sections", "Veille et analyses",
    "Bourses et courtiers", "Réglages et outils"]);
  // Le bot, vos propres ordres et ceux de l'équipe, les six sections côte à côte
  // (la crypto n'est qu'une d'elles), la veille, les bourses et courtiers, puis
  // Réglages, Paiement juste en dessous.
  await expect(page.locator(".tab")).toHaveText(["Tableau de bord", "Comptes", "Vos sections", "Toutes les valeurs", /^Positions/, "Graphiques", "Journal",
    "Trading manuel", "Trading auto",
    "Cryptos", "Devises", "Matières premières", "Indices", "Actions", "Obligations",
    "Actualités", "Veille", "Analyste", "Vidéos",
    "Pays du monde", "Bourses du monde", "BRVM", "Courtiers",
    "Réglages", "Paiement", "Atelier"]);
  await expect(page.locator("#page-sub")).toHaveText("Les six sections au même titre, vos deux portefeuilles et ce que le bot prépare");
  const { trial } = await (await page.request.get(BASE + "/api/overview")).json();       // vos sections, et les 6 du capital du bot
  await expect(page.locator('.tab[data-tab="positions"] .tab-badge')).toHaveText(String(trial.positions.length + 6));
  await page.locator('.tab[data-tab="positions"]').click();
  await expect(page.locator('.tab[data-tab="positions"]')).toHaveAttribute("aria-current", "page");
  await expect(page.locator("#page-title")).toHaveText("Positions et trades");
  await expect(page.locator("#page-sub")).toHaveText("Positions et trades de vos sections, puis du capital du bot, avec leur analyse");
  expect(errors).toEqual([]);
});

test("cartes de graphiques vivantes : moyennes, volume, direct, lecture rapide", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#charts");
  const position = chart(page, /capital du bot · /).first(), capital = chart(page, /^Capital du bot$/), regime = chart(page, "Régime BTC");
  await expect(position.locator(".legend")).toContainText("MM 20");
  await expect(position.locator(".legend")).toContainText("MM 50");
  await expect(position.locator(".legend")).toContainText("Volume");
  await expect(position.locator(".live-tag")).toHaveText("Direct");
  await expect(position.locator(".mini-reading .tag")).toHaveCount(4);          // tendance, RSI, MACD, volume
  await expect(position.locator(".mini-reading")).toContainText("RSI");
  await expect(capital.locator(".mini-reading")).toContainText("Baisse max");
  await expect(regime.locator(".mini-reading")).toContainText("Écart");
  await expect(capital.locator(".live-tag")).toHaveCount(0);                    // pas un cours de marché
  expect(errors).toEqual([]);
});

test("courbes des cryptos : tracées, dernier point qui bat", async ({ page }) => {
  await botCryptos(page);
  const first = page.locator("#asset-grid .asset").first();
  await expect(first.locator(".spark .spark-dot")).toHaveCount(1);
  await expect(first.locator(".spark .spark-halo")).toHaveCount(1);
  await expect(first.locator(".spark")).toHaveClass(/reveal/);
});

test("contrôles harmonisés : même hauteur pour les boutons, groupes et listes", async ({ page }) => {
  await botCryptos(page);
  const measure = (sels) => page.evaluate((all) => all.map((sel) => Math.round(document.querySelector(sel).getBoundingClientRect().height)), sels);
  const heights = await measure(["#bot-cryptos .toolbar .seg", "#asset-sort", "#asset-search", "#theme-btn"]);
  await page.goto(BASE + "/#forex");                               // et ceux des six sections
  await expect(page.locator("#page-forex .value").first()).toBeVisible();
  heights.push(...await measure(["#page-forex .seg", "#sort-forex", "#page-forex .value-search"]));
  expect(new Set(heights).size, JSON.stringify(heights)).toBe(1);
});

// ---------- Zoom et période de toutes les courbes (panel/static/js/zoom.js) ----------

test("zoom des cartes et période de la page, qui glisse avec le temps", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#charts");
  const cards = page.locator("#chart-grid .chart-card");
  const first = chart(page, /^Capital du bot$/), range = first.locator(".zoom-range");
  await expect(range).toBeVisible();
  await expect(page.locator("#chart-grid .zoom-bar")).toHaveCount(await cards.count());
  await expect(range).toContainText("→");
  const before = await range.textContent();
  await first.getByRole("button", { name: "Zoomer : voir moins de temps" }).click();
  await expect(page.locator("#detail")).toBeHidden();             // la barre n'ouvre pas le détail
  await expect(range).not.toHaveText(before);
  await first.getByRole("button", { name: "Recadrer : revenir à la période choisie" }).click();
  await expect(range).toHaveText(before);
  await page.locator('#charts-windows [data-cwin="7d"]').click();
  await expect(page.locator('#charts-windows [data-cwin="7d"]')).toHaveAttribute("aria-pressed", "true");
  await expect(range).toContainText("· 7 j");
  await expect(chart(page, /capital du bot · /).first().locator("h2")).toContainText("· 1 h");   // unité de la période
  expect(errors).toEqual([]);
});

test("une période changée pendant la lecture des courbes : aucune erreur, la nouvelle période s'affiche", async ({ page }) => {
  const errors = watchErrors(page);
  let late = 0;
  await page.route(/\/api\/(?:candles|market)\?/, async (route) => {                 // chaque courbe arrive en retard
    late += 1;
    await new Promise((r) => setTimeout(r, 1200));
    await route.continue().catch(() => { /* page déjà fermée */ });
  });
  await page.goto(BASE + "/#charts");
  await expect.poll(() => late).toBeGreaterThan(0);                                  // les premières lectures sont parties
  await page.locator('#charts-windows [data-cwin="7d"]').click();
  await expect(chart(page, /capital du bot · /).first().locator(".zoom-range")).toContainText("→", { timeout: 15_000 });
  await page.waitForTimeout(400);                                                    // le temps d'un dessin en retard
  expect(errors).toEqual([]);
});

test("détail d'une crypto : la période choisit l'unité de temps, le zoom à la main se recadre", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#charts");
  await chart(page, /capital du bot · /).first().click();
  await expect(page.locator("#detail-windows button")).toHaveText(["24 h", "7 j", "1 mois", "3 mois", "1 an", "Tout"]);
  await expect(page.locator('#detail-windows [data-win="all"]')).toHaveAttribute("aria-pressed", "true");
  // 24 h en bougies d'une heure : l'unité choisie convient, elle reste.
  await page.locator('#detail-windows [data-win="1d"]').click();
  await expect(page.locator('#detail-intervals [data-interval="1h"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#detail-range")).toContainText("· 24 h");
  await page.locator("#detail-zoom-in").click();                  // zoom à la main : plus de période choisie
  await expect(page.locator('#detail-windows [data-win="1d"]')).toHaveAttribute("aria-pressed", "false");
  await page.locator("#detail-fit").click();                      // ↺ : la période revient
  await expect(page.locator('#detail-windows [data-win="1d"]')).toHaveAttribute("aria-pressed", "true");
  // 1 an : trop de bougies d'une heure, l'unité passe au jour ; puis 24 h :
  // une seule bougie d'un jour, l'unité passe à 15 minutes.
  await page.locator('#detail-windows [data-win="1y"]').click();
  await expect(page.locator('#detail-intervals [data-interval="1d"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#detail-range")).toContainText("mois");
  await page.locator('#detail-windows [data-win="1d"]').click();
  await expect(page.locator('#detail-intervals [data-interval="15m"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#detail-range")).toContainText("· 24 h");
  await page.locator("#detail-close").click();
  expect(errors).toEqual([]);
});

test("tableau de bord : période et zoom de la courbe du capital", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#dash");
  const bar = page.locator("#d-equity-side .zoom-bar");
  await expect(bar.locator(".zoom-windows button")).toHaveText(["24 h", "7 j", "1 mois", "3 mois", "Tout"]);
  await expect(bar.locator('[data-win="1m"]')).toHaveAttribute("aria-pressed", "true");
  await bar.locator('[data-win="7d"]').click();
  await expect(bar.locator('[data-win="7d"]')).toHaveAttribute("aria-pressed", "true");
  await expect(bar.locator(".zoom-range")).toContainText("· 7 j");
  expect(errors).toEqual([]);
});

test("cryptos : durée des courbes au choix, courbes retracées", async ({ page }) => {
  const errors = watchErrors(page);
  await botCryptos(page);
  const spark = page.locator("#asset-grid .asset").first().locator(".spark");
  await expect(spark).toHaveAttribute("data-win", "2d");
  await page.locator('[data-spark="7d"]').click();
  await expect(page.locator('[data-spark="7d"]')).toHaveAttribute("aria-pressed", "true");
  await expect(spark).toHaveAttribute("data-win", "7d");
  await expect(spark.locator(".spark-dot")).toHaveCount(1);
  expect(errors).toEqual([]);
});
