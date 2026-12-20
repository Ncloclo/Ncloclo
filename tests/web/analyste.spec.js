// Page « Analyste » du panneau, dans un vrai navigateur, en mode démonstration
// (sans réseau) : les 17 matières premières, leur statut, leurs experts,
// filtres, calibration et relations ; puis la même page en anglais.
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

test("analyste : 17 marchés, experts, filtres, calibration et relations", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#analyst");
  const sec = page.locator("#page-analyst");
  await expect(page.locator("#page-title")).toHaveText("Analyste des matières premières");
  const cards = sec.locator(".an-card");
  await expect(cards).toHaveCount(17);
  await expect(cards.first().locator(".an-experts li")).toHaveCount(7);
  await expect(sec.locator('[data-akpi="train"] .sub')).toContainText("en attente");
  await sec.locator('[data-afilter="energie"]').click();
  await expect(cards).toHaveCount(5);
  await sec.locator('[data-afilter="signal"]').click();
  const shown = await cards.count();
  const flagged = await sec.locator(".an-card.alerte, .an-card.surveillance").count();
  expect(shown).toBe(flagged);
  await expect(sec.locator(".an-rel tbody tr").first()).toBeVisible();
  await expect(sec.locator(".an-ia")).toContainText("aucune IA configurée");
  expect(errors).toEqual([]);
});

test.describe("appareil au Ghana", () => {
  test.use({ locale: "en-GH", timezoneId: "Africa/Accra" });

  test("la page de l'analyste en anglais", async ({ page }) => {
    await page.goto(BASE + "/#analyst");
    await expect(page.locator("#page-analyst h2").first()).toHaveText("Commodities analyst");
    await expect(page.locator('.tab[data-tab="analyst"]')).toHaveText("Analyst");
    await expect(page.locator("#page-analyst .an-card").first()).toContainText("confidence");
  });
});
