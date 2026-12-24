// Page « Vidéos » du panneau, dans un vrai navigateur, en mode démonstration :
// recherche, moments écrits par l'auteur, lecteur ouvert seulement au clic et
// fermé quand on quitte la page, lien collé, vos moments, téléphone, anglais.
// Aucune requête ne part vers Google : elles sont interceptées et notées.
import { test, expect } from "@playwright/test";

const BASE = "http://127.0.0.1:8799", SAMPLE = "M7lc1UVf-VE";
const LOCAL = /^(?:http:\/\/127\.0\.0\.1:8799|data:|blob:)/;

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => { try { localStorage.setItem("tg:wait", "0"); } catch { /* bloqué */ } });
});

async function visit(page) {
  const seen = [], errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
  await page.route((u) => !LOCAL.test(u.href), (route) => {
    if (/google|youtu|ytimg/.test(route.request().url())) seen.push(route.request().url());   // un antivirus peut ajouter les siennes
    return route.request().resourceType() === "document" ? route.fulfill({ contentType: "text/html", body: "<p>lecteur</p>" }) : route.abort();
  });
  await page.goto(BASE + "/#videos");
  await expect(page.locator(".vid-notes li").first()).toBeVisible();
  return { seen, errors };
}
async function search(page, words) {
  await page.locator("#vid-q").fill(words);
  await page.locator(".vid-form button").click();
}

test("Vidéos : chercher, lire au bon moment, garder un moment", async ({ page }, info) => {
  const { seen, errors } = await visit(page);
  expect(seen).toEqual([]);                                   // ouvrir la page ne prévient personne
  // Les deux navigateurs de la CI partagent le panneau : des mots propres à chaque passage, comptés une fois.
  const { left } = await (await page.request.get(BASE + "/api/videos")).json();
  await search(page, `placer un stop ${info.project.name} ${info.retry} ${info.repeatEachIndex}`);
  await expect(page.locator(".vid-card")).toHaveCount(3);
  await expect(page.locator(".vid-left")).toContainText(`${left - 1} recherches restantes`);
  expect(seen.filter((u) => u.includes("embed"))).toEqual([]);  // pas de lecteur avant le clic

  await page.locator(".vid-card .vid-mark").first().click();
  const frame = page.locator(".vid-frame iframe");
  await expect(frame).toHaveAttribute("src", `https://www.youtube-nocookie.com/embed/${SAMPLE}?start=80&autoplay=1&rel=0`);
  await expect(frame).toHaveAttribute("referrerpolicy", "strict-origin-when-cross-origin");
  await page.locator(".vid-player .vid-marks .chip", { hasText: "Le poids des frais" }).click();
  await expect(frame).toHaveAttribute("src", /start=185/);

  await page.locator("#vid-at").fill("9:45");
  await page.locator("#vid-words").fill("Il attend la clôture");
  await page.locator(".vid-keep button").click();
  await expect(page.locator(".vid-moments li").first()).toContainText("9:45");
  await expect(page.locator(".vid-player .vid-marks")).toContainText("Il attend la clôture");
  await page.locator("#vid-mine").fill("clôture");
  await expect(page.locator(".vid-moments li")).toHaveCount(1);
  await page.getByRole("button", { name: "Retirer : Il attend la clôture" }).click();
  await expect(page.locator(".vid-moments")).toContainText("Aucun de vos moments");

  await page.goto(BASE + "/#dash");
  await expect(frame).toHaveCount(0);                         // page quittée : le son s'arrête
  expect(errors).toEqual([]);
});

test("Vidéos : lien collé, vidéo que YouTube garde chez lui, rien trouvé", async ({ page }) => {
  await visit(page);
  await search(page, `https://youtu.be/${SAMPLE}?t=1m15s`);
  await expect(page.locator(".vid-frame iframe")).toHaveAttribute("src", /start=75/);
  await expect(page.locator("#vid-at")).toHaveValue("1:15");
  await search(page, "stop");
  await page.locator(".vid-card", { hasText: "réservée à YouTube" }).locator(".vid-thumb").click();
  await expect(page.locator(".vid-frame iframe")).toHaveCount(0);
  await expect(page.locator(".vid-closed")).toContainText("que sur YouTube");
  await expect(page.locator(".vid-player a")).toHaveAttribute("href", "https://www.youtube.com/watch?v=demo-video2");
  await search(page, "introuvable");
  await expect(page.locator(".vid-status")).toContainText("Aucune vidéo trouvée");
});

test.describe("appareil au Ghana", () => {
test.use({ locale: "en-GH", timezoneId: "Africa/Accra" });
test("Vidéos : téléphone et anglais", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await visit(page);
  await search(page, "stop");
  await expect(page.locator(".vid-card")).toHaveCount(3);
  await page.locator(".vid-thumb").first().click();
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(wide).toBeLessThanOrEqual(0);
  const size = await page.locator(".vid-frame").boundingBox();
  expect(size.height).toBeGreaterThanOrEqual(200);            // taille minimale demandée par YouTube
  await expect(page.locator(".vid-form button")).toHaveText("Search");
  const french = await page.evaluate(() => {
    const out = [], walk = document.createTreeWalker(document.querySelector("#page-videos"), NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) {
      const n = walk.currentNode;
      if (!n.parentElement.closest("[translate=no]") && /[àâçéèêëîïôûù]|\b(?:le|la|les|des|votre|vos|recherche)\b/i.test(n.data)) out.push(n.data);
    }
    return out;
  });
  expect(french).toEqual([]);
});
});
