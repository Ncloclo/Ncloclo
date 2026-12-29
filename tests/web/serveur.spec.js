// Le panneau d'un bot hébergé sur un serveur (docs/SERVEUR.md), en mode
// démonstration : le badge « SERVEUR », Réglages sans rien de ce qui n'existe que
// sur un PC, l'accès du téléphone, le code en lecture seule, l'argent réel réservé
// au tunnel SSH ; en français, en anglais et au téléphone. Sur un PC, rien de tout
// cela ne se voit.
import { test, expect } from "@playwright/test";
import { overflowing } from "./debord.js";

const BASE = "http://127.0.0.1:8799";
const ADDRESS = "https://203.0.113.7";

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

// Les réponses du panneau, comme un serveur les donnerait.
async function onServer(page, publicUrl = "") {
  const change = (path, edit) => page.route(`**${path}`, async (route) => {
    const res = await route.fetch(), json = await res.json();
    edit(json);
    await route.fulfill({ response: res, json });
  });
  await change("/api/status*", (s) => {
    Object.assign(s, { server: true, public_url: publicUrl, lan_urls: [] });
    s.autonomy.autostart = true;
  });
  await change("/api/atelier", (a) => Object.assign(a.editor, { enabled: true, reason: "", frozen: true }));
  await change("/api/accounts*", (a) => { a.here = !publicUrl; });
}
const row = (page, name) => page.locator("#s-auto dt", { hasText: name }).locator("xpath=following-sibling::dd[1]");

test("sur un serveur : le badge le dit, et Réglages n'a plus rien d'un PC", async ({ page }) => {
  const errors = watchErrors(page);
  await onServer(page);
  await page.goto(BASE + "/#settings");
  await expect(page.locator("#where-badge")).toHaveText("SERVEUR");
  await expect(page.locator("#where-badge")).toHaveAttribute("title", /« ce PC » désigne ce serveur/);
  await expect(page.locator("#side-note")).toContainText("Données du bot sur votre serveur");
  await expect(page.locator("#s-autostart-name")).toHaveText("Démarrer avec le serveur");
  await expect(page.locator("#s-autostart")).toBeChecked();
  await expect(page.locator("#s-autostart")).toBeDisabled();
  await expect(row(page, "Où est le bot")).toContainText("sur votre serveur");
  await expect(row(page, "Bouton ARRÊTER")).toHaveText("aucune relance, même au redémarrage du serveur");
  await expect(page.locator("#s-auto")).not.toContainText("Mise en veille");
  await expect(page.locator("#s-phone")).toContainText("Votre serveur n'est ouvert à personne");
  await expect(page.locator("#s-phone")).toContainText("trendguard internet https://votre-adresse");
  expect(errors).toEqual([]);
});

test("ouvert à Internet : l'adresse du téléphone est dite, l'argent réel reste au tunnel SSH", async ({ page }) => {
  await onServer(page, ADDRESS);
  await page.goto(BASE + "/#settings");
  await expect(page.locator("#s-phone")).toContainText("Sur votre téléphone, où que vous soyez, ouvrez :");
  await expect(page.locator("#s-phone")).toContainText(ADDRESS);
  await expect(page.locator("#s-phone")).not.toContainText("Wi-Fi");
  await page.goto(BASE + "/#accounts");
  await expect(page.locator("#ac-live-set")).toContainText("L'argent réel se règle seulement par votre tunnel SSH");
  await expect(page.locator("#ac-live-set .ac-steps > li")).toHaveCount(5);          // on les voit, on n'y touche pas
});

test("le code d'un serveur se lit, et ne se modifie pas", async ({ page }) => {
  await onServer(page);
  await page.goto(BASE + "/#atelier");
  await expect(page.locator("#page-atelier .at-ed-state")).toContainText("Sur un serveur, le code se lit mais ne se modifie pas ici");
  await expect(page.locator("#page-atelier .at-ed-state")).toContainText("trendguard maj");
});

test("sur un PC, rien ne parle d'un serveur", async ({ page }) => {
  await page.goto(BASE + "/#settings");
  await expect(page.locator("#s-auto")).toContainText("Mise en veille du PC");
  await expect(page.locator("#where-badge")).toBeHidden();
  await expect(page.locator("#s-autostart-name")).toHaveText("Démarrer avec l'ordinateur");
  await expect(page.locator("#s-auto")).not.toContainText("Où est le bot");
});

test.describe("en anglais, au téléphone", () => {
  test.use({ locale: "en-GH", timezoneId: "Africa/Accra", viewport: { width: 390, height: 844 } });

  test("tout est traduit, et tient dans l'écran", async ({ page }) => {
    await onServer(page);
    await page.goto(BASE + "/#settings");
    await expect(page.locator("#where-badge")).toHaveText("SERVER");
    await expect(page.locator("#s-autostart-name")).toHaveText("Start with the server");
    await expect(row(page, "Where the bot is")).toContainText("on your server");
    await expect(page.locator("#s-phone")).toContainText("Your server is open to nobody");
    expect(await overflowing(page)).toEqual([]);
    await page.goto(BASE + "/#atelier");
    await expect(page.locator("#page-atelier .at-ed-state")).toContainText("On a server, the code can be read but not changed here");
    expect(await overflowing(page)).toEqual([]);
  });
});
