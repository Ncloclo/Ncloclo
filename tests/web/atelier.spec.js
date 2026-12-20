// Page « Atelier » du panneau (pages/atelier.js), en démonstration : la page
// s'ouvre depuis le menu et depuis la barre de Réglages, dit que l'Atelier
// est indisponible en démonstration et garde l'éditeur fermé.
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
  await expect(page.locator("#page-atelier .at-notes li")).toHaveCount(5);
  await expect(page.locator("#at-learn")).toBeHidden();                    // apprentissage continu : pas en démonstration
  await expect(page.locator("#cs-card")).toBeHidden();                     // conseiller : pas en démonstration
  await expect(page.locator(".tab[data-tab='atelier']")).toHaveAttribute("aria-current", "page");
  expect(errors).toEqual([]);
});
