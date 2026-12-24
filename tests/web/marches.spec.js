// Menu du panneau, les six pages de section (toutes sur le même modèle), les
// pays du monde et la BRVM, dans un vrai navigateur, en mode démonstration
// (sans réseau). La liste unique et la fiche d'une valeur : valeurs.spec.js.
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

// [onglet, section, titre de la page]
const PAGES = [["assets", "crypto", "Cryptos"], ["forex", "forex", "Devises"], ["commodities", "commodities", "Matières premières"],
  ["indices", "indices", "Indices"], ["stocks", "stocks", "Actions"], ["bonds", "bonds", "Obligations"]];
const CARDS = 48;                                                               // cartes montrées d'un coup
const read = async (page, path) => (await page.request.get(BASE + path)).json();

test("menu : six pages de section sur le même modèle, avec les nombres du serveur", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#dash");
  await expect(page.locator(".tab-bar")).toBeHidden();                          // grand écran : pas de barre du bas
  await expect(page.locator(".bar").first()).toBeVisible();                     // barres de progression du tableau de bord
  const { sections } = await read(page, "/api/overview");
  for (const [tab, id, title] of PAGES) {
    const sec = page.locator("#page-" + tab), s = sections.find((x) => x.id === id), cards = sec.locator(".browser .value");
    await page.locator(`#tabs .tab[data-tab="${tab}"]`).click();
    await expect(page.locator(`#tabs .tab[data-tab="${tab}"]`)).toHaveAttribute("aria-current", "page");
    await expect(page.locator("#page-title")).toHaveText(title);
    await expect(cards, tab).toHaveCount(Math.min(CARDS, s.followed));
    await expect(sec.locator(".market-head .label")).toHaveText(["Valeurs suivies", "En hausse", "Achats possibles", "Proches d'un achat", "Votre poche fictive", "Somme minimale"]);
    await expect(sec.locator('[data-kpi="followed"] strong')).toHaveText(String(s.followed));
    await expect(sec.locator('[data-kpi="rising"] strong')).toHaveText(String(s.rising));
    await expect(sec.locator('[data-kpi="signals"] strong')).toHaveText(String(s.signals.length));
    await expect(sec.locator('[data-kpi="near"] strong')).toHaveText(String(s.near_count));
    await expect(sec.locator('[data-kpi="pocket"] strong')).toContainText("USDT");
    await expect(sec.locator('[data-vfilter="all"] .n')).toHaveText(String(s.followed));
    await expect(sec.locator("[data-vfilter]")).toHaveCount(7);
    const first = cards.first();                                                // la même carte partout
    for (const part of [".tk", ".px", ".unit", ".why", ".tags .tag", ".vol"]) await expect(first.locator(part).first(), `${tab} ${part}`).not.toBeEmpty();
    await expect(first.locator(".spark polyline"), tab).toHaveCount(1);
  }
  expect(errors).toEqual([]);
});

test("cryptos : toutes celles de Binance d'abord, celles du bot à côté", async ({ page }) => {
  const errors = watchErrors(page), sec = page.locator("#page-assets");
  await page.goto(BASE + "/#assets");
  await expect(sec.locator('[data-cview="all"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#bot-cryptos")).toBeHidden();
  await sec.locator(".value-search").fill("shiba");                             // une crypto que l'essai du bot n'achète pas
  await sec.locator('.value[data-key="shib/usdt"]').click();
  await expect(page.locator("#detail-title")).toHaveText("SHIB/USDT");
  await expect(page.locator("#detail-chart canvas").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await sec.locator('[data-cview="bot"]').click();
  await expect(page.locator("#asset-grid .asset")).toHaveCount(21);
  await expect(sec.locator(".browser")).toBeHidden();
  expect(errors).toEqual([]);
});

test("matières premières : cartes, filtres, courbes et détail d'une valeur", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#commodities");
  const sec = page.locator("#page-commodities"), cards = sec.locator(".value"), gold = sec.locator('.value[data-key="or"]');
  await expect(gold.locator(".tk")).toHaveText("Or");
  await expect(gold.locator(".unit")).toHaveText("$ l'once");
  await expect(gold.locator(".spark polyline")).toHaveCount(1);
  const { rows } = await read(page, "/api/values?section=commodities");
  await sec.locator('[data-vfilter="buyable"]').click();                        // filtre : celles qui s'achètent
  await expect(cards).toHaveCount(rows.filter((r) => r.need != null).length);
  await sec.locator('[data-vfilter="all"]').click();
  await sec.locator(".value-search").fill("pétrole");
  await expect(cards).toHaveCount(rows.filter((r) => /pétrole/i.test(r.full)).length);
  await sec.locator(".value-search").fill("");
  await sec.locator('[data-mwin="5y"]').click();                                // courbes sur 5 ans
  await expect(sec.locator('[data-mwin="5y"]')).toHaveAttribute("aria-pressed", "true");
  await expect(gold.locator(".spark")).toHaveAttribute("data-win", "5y");
  await gold.click();
  await expect(page.locator("#detail")).toBeVisible();
  await expect(page.locator("#detail-title")).toHaveText("Or · PAXG");
  await expect(page.locator("#detail-stats")).toContainText("Moyenne 150 séances");
  await expect(page.locator("#detail-stats")).toContainText("Binance (PAXG");
  await expect(page.locator("#detail-chart canvas").first()).toBeVisible();
  await expect(page.locator("#detail .asset-only").first()).toBeHidden();      // ni unité de temps, ni indicateurs
  await page.keyboard.press("Escape");
  await expect(page.locator("#detail")).toBeHidden();
  expect(errors).toEqual([]);
});

test("pays du monde : classés par région, filtres, détail de l'indice", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#countries");
  const sec = page.locator("#page-countries");
  await expect(sec.locator(".country")).toHaveCount(87);
  await expect(sec.locator(".grid-head")).toHaveCount(7);                       // sept régions
  await expect(sec.locator('[data-ckpi="Développé"] strong')).toHaveText("23");
  await sec.locator('[data-cfilter="Frontière"]').click();                     // frontières, dont « avancés »
  await expect(sec.locator(".country:visible")).toHaveCount(28);
  await sec.locator('[data-cfilter="all"]').click();
  await sec.locator(".country-search").fill("ivoire");
  const ci = sec.locator('.country[data-iso="CI"]');
  await expect(sec.locator(".country:visible")).toHaveCount(1);
  await expect(ci).toContainText("Frontière");
  await expect(ci).toContainText("655,957");                                   // franc CFA arrimé à l'euro
  await sec.locator(".country-search").fill("");
  await sec.locator(".country-region").selectOption("Afrique");
  await expect(sec.locator(".grid-head:visible")).toHaveCount(1);
  await sec.locator(".country-region").selectOption("all");
  await sec.locator('.country[data-iso="FR"]').click();
  await expect(page.locator("#detail")).toBeVisible();
  await expect(page.locator("#detail-title")).toHaveText("CAC 40");
  await page.keyboard.press("Escape");
  expect(errors).toEqual([]);
});

test("BRVM : indices, activité, actions et filtres ; les pays de l'UEMOA", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#brvm");
  const sec = page.locator("#page-brvm");
  await expect(sec.locator('[data-bkpi="BRVM - COMPOSITE"] strong')).toHaveText("472,04");
  await expect(sec.locator('[data-bkpi="stocks_cap"] strong')).toContainText("Md FCFA");
  await expect(sec.locator("#brvm-indices tbody tr")).toHaveCount(6);
  await expect(sec.locator("#brvm-stocks tbody tr")).toHaveCount(6);
  await sec.locator('[data-bfilter="up"]').click();                             // actions en hausse
  await expect(sec.locator("#brvm-stocks tbody tr")).toHaveCount(2);
  await sec.locator('[data-bfilter="all"]').click();
  await sec.locator(".brvm-search").fill("télécom");
  await expect(sec.locator("#brvm-stocks tbody tr")).toHaveCount(1);
  await page.goto(BASE + "/#countries");
  await expect(page.locator('#page-countries .country[data-iso="SN"]')).toContainText("BRVM Composite");
  expect(errors).toEqual([]);
});

test("téléphone : quatre raccourcis et le menu complet, sans défilement horizontal", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(BASE + "/#dash");
  await expect(page.locator(".tab-bar .bar-tab")).toHaveCount(5);
  await expect(page.locator("#tabs")).toBeHidden();
  await page.locator("#menu-btn").click();
  await expect(page.locator("#tabs")).toBeVisible();
  await expect(page.locator("#menu-btn")).toHaveAttribute("aria-expanded", "true");
  await page.locator('#tabs .tab[data-tab="forex"]').click();
  await expect(page).toHaveURL(/#forex$/);
  await expect(page.locator("#tabs")).toBeHidden();                             // le menu se referme
  await expect(page.locator("#menu-btn")).toHaveClass(/current/);               // page rangée dans le menu
  await expect(page.locator("#page-forex .value").first()).toBeVisible();
  await page.locator("#menu-btn").click();
  await page.keyboard.press("Escape");                                           // Échap referme le menu
  await expect(page.locator("#tabs")).toBeHidden();
  await page.locator('.bar-tab[data-tab="values"]').click();
  await expect(page.locator('.bar-tab[data-tab="values"]')).toHaveAttribute("aria-current", "page");
  for (const [tab] of PAGES) {
    await page.goto(`${BASE}/#${tab}`);
    await expect(page.locator(`#page-${tab} .value`).first()).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, tab).toBeLessThanOrEqual(0);
  }
  await page.goto(`${BASE}/#countries`);
  await expect(page.locator("#page-countries .country").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "countries").toBeLessThanOrEqual(0);
  await page.goto(`${BASE}/#brvm`);
  await expect(page.locator("#brvm-stocks tbody tr").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "brvm").toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});
