// Page « Trading auto » du panneau (docs/TRADING_AUTO.md), dans un vrai
// navigateur, en mode démonstration : l'équipe tient de vraies réunions sur des
// cours d'exemple. On relit, on met en pause, on choisit ses sections ; au
// téléphone et en anglais. Tout s'y joue en argent fictif.
import { test, expect } from "@playwright/test";
import { overflowing } from "./debord.js";

const BASE = "http://127.0.0.1:8799";
const FRENCH = /[àâçéèêëîïôûùœ]|\b(?:le|la|les|des|du|une?|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre|vos|aux|cette|ces|qui|elle|ou|par|chaque|aucune?|depuis|jours?|contre|fois|vente|achat|cours|somme|ordres?|moyenne|baisse|hausse|valeurs?)\b/i;
const SECTIONS = ["crypto", "forex", "commodities", "indices", "stocks", "bonds"];
const state = async (page) => (await page.request.get(BASE + "/api/auto")).json();
const post = (page, what, data) => page.request.post(`${BASE}/api/auto/${what}`, { headers: { "X-TrendGuard": "1", Origin: BASE }, data });

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => { try { localStorage.setItem("tg:wait", "0"); } catch { /* bloqué */ } });
});
function watchErrors(page) {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
  return errors;
}
async function open(page) {
  await page.goto(BASE + "/#auto");
  await expect(page.locator("#page-auto .au-tech").first()).toBeVisible({ timeout: 20_000 });      // les premières réunions se tiennent à la première visite
  return page.locator("#page-auto");
}

test("les boutons du haut ouvrent chacun leur page", async ({ page }) => {
  const errors = watchErrors(page), auto = page.locator('#trade-seg [data-trade="auto"]'), manual = page.locator('#trade-seg [data-trade="manual"]');
  await page.goto(BASE + "/#dash");
  await auto.click();
  await expect(page.locator("#page-title")).toHaveText("Trading auto");
  await expect(auto).toHaveAttribute("aria-current", "true");
  await expect(manual).not.toHaveAttribute("aria-current", "true");
  await manual.click();
  await expect(page.locator("#page-title")).toHaveText("Trading manuel");
  await expect(auto).not.toHaveAttribute("aria-current", "true");
  expect(errors).toEqual([]);
});

test("une réunion se relit : qui a dit quoi, ce qui est acheté ou refusé, et pourquoi", async ({ page }) => {
  const errors = watchErrors(page), pane = await open(page), v = await state(page);
  await expect(pane.locator(".au-state")).toContainText("L'équipe est en service");
  await expect(pane.locator(".au-state .badge")).toHaveText("argent fictif");
  await expect(pane.locator(".tr-strip .tr-fig")).toHaveCount(6);
  const m = v.meetings.find((x) => x.ideas.length);
  expect(m, "la démonstration doit montrer au moins une idée d'achat").toBeTruthy();
  await pane.locator(".au-which select").selectOption(m.day);
  await expect(pane.locator(".au-idea")).toHaveCount(m.ideas.length);
  await expect(pane.locator(".au-line").first()).toContainText("Veilleur des cours");
  await expect(pane.locator(".au-minutes")).toContainText("Gestionnaire du risque");
  await expect(pane.locator(".au-minutes")).toContainText("Auditeur");
  const first = m.ideas[0], box = pane.locator(".au-idea").first();
  await expect(box.locator("header strong")).toHaveText(first.name);
  await expect(box.locator(".au-opinion").first()).toContainText("Contradicteur");
  await expect(box.locator(".au-decision")).toContainText(first.id ? "Acheté" : "Refusé");
  expect(errors).toEqual([]);
});

test("chaque section dit sa technique, d'où elle vient et ce qu'elle a donné", async ({ page }) => {
  const pane = await open(page), v = await state(page);
  await expect(pane.locator(".au-tech")).toHaveCount(6);
  for (const [k, s] of v.sections.entries()) {
    const box = pane.locator(".au-tech").nth(k), word = { retenue: "Retenue", essai: "À l'essai", regle: "Règle du bot", ecart: "À l'écart" }[s.status];
    await expect(box.locator("header .tag")).toHaveText(word);
    await expect(box.locator("tbody tr")).toHaveCount(3);
    if (s.status !== "ecart") await expect(box.locator(".au-name strong")).toHaveText(s.name);
  }
  await expect(pane.locator(".au-agents article")).toHaveCount(7);
});

test("mettre en pause, choisir ses sections ; recommencer demande confirmation", async ({ page }) => {
  const pane = await open(page), held = (await state(page)).meetings.length;
  try {
    await pane.getByRole("button", { name: "Mettre en pause" }).click();
    await expect(pane.locator(".au-state")).toContainText("L'équipe est en pause");
    await pane.getByRole("button", { name: "Mettre en service" }).click();
    await expect(pane.locator(".au-state")).toContainText("L'équipe est en service");
    const keep = pane.getByRole("button", { name: "Garder ce choix" });
    await expect(keep).toBeHidden();
    await pane.locator(".au-tick", { hasText: "Obligations" }).click();
    await keep.click();
    await expect(keep).toBeHidden();
    expect((await state(page)).sections.filter((s) => s.open).map((s) => s.section)).toEqual(SECTIONS.slice(0, 5));
    await pane.getByRole("button", { name: "Recommencer" }).click();
    await expect(pane.getByRole("button", { name: "Confirmer : tout reprendre à zéro" })).toBeVisible();      // rien n'est encore fait
    expect((await state(page)).meetings.length).toBe(held);
  } finally {
    await post(page, "choose", { sections: SECTIONS });
    await post(page, "switch", { on: true });
  }
});

test("au téléphone : rien ne déborde", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  expect(await overflowing(page)).toEqual([]);
});

test.describe("sur un appareil anglais", () => {
  test.use({ locale: "en-GH", timezoneId: "Africa/Accra" });
  test("la page en anglais, sans un mot de français", async ({ page }) => {
    const pane = await open(page);
    await expect(pane.locator(".au-state")).toContainText("The team is in service");
    const said = await page.evaluate(() => {
      const root = document.querySelector("#page-auto"), out = [], kept = (e) => !e.closest("[translate='no'], .notranslate, pre, code") && !e.closest("[hidden]");
      const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) if (kept(walk.currentNode.parentElement)) out.push(walk.currentNode.data.trim());
      root.querySelectorAll("[title], [placeholder], [aria-label]").forEach((e) => { if (kept(e)) ["title", "placeholder", "aria-label"].forEach((a) => out.push(e.getAttribute(a) || "")); });
      return [...new Set(out.filter(Boolean))];
    });
    expect(said.filter((x) => FRENCH.test(x))).toEqual([]);
  });
});
