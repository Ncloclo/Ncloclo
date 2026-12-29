// Page « Comptes » du panneau (docs/COMPTES.md), dans un vrai navigateur, en mode
// démonstration : Démo, Live et capital du bot, les deux boutons du haut, un geste
// qui ne se défait pas confirmé, le Live fermé tant qu'une étape manque, le
// téléphone et l'anglais. Rien n'est lu chez Binance ni écrit dans .env.
import { test, expect } from "@playwright/test";
import { overflowing } from "./debord.js";
import { openRachelle } from "./rachelle.js";

const BASE = "http://127.0.0.1:8799";
const FRENCH = /[àâçéèêëîïôûùœ]|\b(?:le|la|les|des|du|une?|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre|vos|aux|cette|ces|qui|elle|ou|par|depuis|compte|confier|libre)\b/i;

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
const accounts = async (page) => (await page.request.get(BASE + "/api/accounts?real=1")).json();
const number = async (locator) => Number((await locator.textContent()).replace(/[^\d,]/g, "").replace(",", "."));
const fact = (page, id, name) => page.locator(`#${id} dt`, { hasText: name }).locator("xpath=following-sibling::dd[1]");
async function open(page) {
  await page.goto(BASE + "/#accounts");
  await expect(page.locator("#ac-live-set .ac-steps > li")).toHaveCount(5);
  await expect(page.locator("#ac-live .big")).not.toHaveText("—");          // le compte Binance d'exemple est lu
}
// Le serveur de démonstration est commun à tous les tests : l'essai de départ y est remis.
const restore = (page) => page.evaluate(async () => {
  const { api } = await import("/js/core.js");
  await api("/api/accounts/demo", { body: { sum: 10000, again: true } });
  await api("/api/accounts/demo", { body: { capital: 0 } }).catch(() => { /* déjà tout le compte */ });
});

test("comptes : Démo en service, Live relié mais fermé, et le capital du bot", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  const a = await accounts(page);
  await expect(page.locator("#page-title")).toHaveText("Vos comptes");
  await expect(page.locator("#mode-badge")).toHaveText("EXEMPLE");
  await expect(page.locator("#ac-news")).toContainText("rien n'est lu chez Binance");
  await expect(page.locator(".ac-wallet h2")).toHaveText([/^Compte Démo/, /^Compte Live · Binance/, /^Capital du bot/]);
  await expect(page.locator("#ac-demo .ac-badge")).toContainText("en service");
  await expect(page.locator("#ac-live .ac-badge")).toContainText("fermé");
  await expect(page.locator("#ac-bot .ac-badge")).toContainText("en Démo");
  await expect.poll(() => number(page.locator("#ac-demo .big"))).toBeCloseTo(a.demo.value, 0);
  await expect.poll(() => number(page.locator("#ac-live .big"))).toBeCloseTo(a.live.account.total, 0);
  await expect.poll(() => number(page.locator("#ac-bot .big"))).toBeCloseTo(a.demo.bot.value, 0);
  await expect(fact(page, "ac-demo", "Argent")).toContainText("fictif");
  await expect(fact(page, "ac-live", "USDT placés (Earn)")).toHaveText("60,00 USDT");                // LDUSDT chez Binance
  await expect(fact(page, "ac-bot", "Vous lui confiez")).toHaveText("tout le compte");
  expect(errors).toEqual([]);
});

test("les boutons Démo et Live du haut montrent leur compte, sans rien changer", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#dash");
  const demo = page.locator('#mode-seg [data-account="paper"]'), live = page.locator('#mode-seg [data-account="live"]');
  await expect(demo).toHaveAttribute("aria-current", "true");
  await expect(live).toHaveAttribute("aria-current", "false");
  await live.click();
  await expect(page).toHaveURL(/#accounts$/);
  await expect(page.locator("#ac-live-set")).toHaveClass(/aimed/);
  await expect(page.locator("#ac-live-set h2")).toBeInViewport();
  await expect(demo).toHaveAttribute("aria-current", "true");              // Démo reste en service
  await demo.click();                                                       // déjà sur la page : elle remonte au compte Démo
  await expect(page.locator("#ac-demo")).toHaveClass(/aimed/);
  await expect(page.locator("#ac-demo h2")).toBeInViewport();
  expect((await accounts(page)).mode).toBe("paper");
  expect(errors).toEqual([]);
});

test("compte Démo : une autre somme se confirme, un nouvel essai commence, l'ancien est gardé", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  const box = page.locator("#ac-demo-set"), input = box.locator("#ac-demo-sum");
  await expect(input).toHaveValue("10000");
  const past = (await accounts(page)).demo.past.length;
  await input.fill("beaucoup");
  await box.getByRole("button", { name: "Changer la somme" }).click();
  await box.getByRole("button", { name: "Confirmer : nouvel essai" }).click();
  await expect(page.locator(".toast.err")).toContainText("écrivez un nombre seul");
  await input.fill("25 000");
  await box.getByRole("button", { name: "Changer la somme" }).click();      // un premier clic ne fait que demander
  expect((await accounts(page)).demo.asked).toBe(10000);
  await box.getByRole("button", { name: "Confirmer : nouvel essai" }).click();
  await expect(page.locator(".toast.ok")).toContainText("Compte Démo : 25 000 USDT fictifs");
  await expect.poll(() => number(page.locator("#ac-demo .big"))).toBe(25000);
  await expect(fact(page, "ac-demo", "Trades clos")).toHaveText("0");
  await expect(box.locator("summary")).toHaveText(`Essais terminés (${past + 1})`);
  await restore(page);
  expect(errors).toEqual([]);
});

test("capital du bot : il n'a que ce que vous lui confiez", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  await restore(page);
  await page.reload();
  const box = page.locator("#ac-bot-set");
  await box.locator("#ac-bot-demo").fill("2000");
  await box.getByRole("button", { name: "Confier au bot" }).first().click();
  await box.getByRole("button", { name: "Confirmer : nouvel essai" }).click();
  await expect(fact(page, "ac-bot", "Vous lui confiez")).toHaveText("2 000 USDT");
  expect(await number(fact(page, "ac-bot", "Hors de sa portée"))).toBe(8000);
  await expect.poll(() => number(page.locator("#ac-bot .big"))).toBe(2000);
  await expect.poll(() => number(page.locator("#ac-demo .big"))).toBe(10000);                       // le compte, lui, garde tout
  await box.getByRole("button", { name: "Tout le compte" }).click();
  await box.getByRole("button", { name: "Confirmer : nouvel essai" }).click();
  await expect(fact(page, "ac-bot", "Vous lui confiez")).toHaveText("tout le compte");
  await restore(page);
  expect(errors).toEqual([]);
});

test("Live : cinq étapes dites une par une, fermé tant qu'il en manque une, aucune clé demandée ici", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  const live = page.locator("#ac-live-set"), steps = live.locator(".ac-steps > li");
  expect(await steps.evaluateAll((all) => all.map((li) => li.dataset.step))).toEqual(["cle", "droits", "capital", "porte", "verrous"]);
  await expect(steps.nth(0)).toContainText("fait");
  await expect(steps.nth(2)).toContainText("à faire");
  await steps.nth(3).locator("summary").click();                                                    // la porte du réel, condition par condition
  await expect(steps.nth(3).locator(".ac-gate li")).toHaveCount((await accounts(page)).live.steps[3].items.length);
  await expect(steps.nth(4).locator("pre")).toContainText("ENABLE_LIVE_TRADING=true");              // à écrire de votre main
  await expect(live.locator("#ac-phrase")).toBeDisabled();
  await expect(live.getByRole("button", { name: "Passer en Live" })).toBeDisabled();
  await expect(live).toContainText("Fermé tant qu'une étape manque.");
  await expect(page.locator('#page-accounts input[type="password"]')).toHaveCount(0);
  const refused = await page.request.post(BASE + "/api/accounts/switch", { headers: { "X-TrendGuard": "1", Origin: BASE }, data: { to: "live", phrase: "PASSER EN LIVE" } });
  expect(refused.status()).toBe(400);
  expect((await accounts(page)).mode).toBe("paper");
  expect(errors).toEqual([]);
});

test("ce que vous écrivez n'est pas effacé quand la page se relit", async ({ page }) => {
  await page.clock.install();
  await open(page);
  const input = page.locator("#ac-bot-live");
  await input.pressSequentially("35");
  const again = page.waitForResponse((r) => r.url().endsWith("/api/accounts"));
  await page.clock.fastForward(31_000);
  await again;
  await input.pressSequentially("0");
  await expect(input).toHaveValue("350");
});

test("Rachelle parle des comptes, jamais de ce que contient celui de Binance", async ({ page }) => {
  await open(page);
  const total = Math.round((await accounts(page)).live.account.total);
  await openRachelle(page);
  await page.locator("#chat-input").fill("Montre-moi mes comptes");
  await page.locator("#chat-send").click();
  const said = page.locator("#chat-log .msg.bot").last();
  await expect(said).toContainText("Capital du bot en Démo");
  await expect(said).toContainText("ne se voit que sur la page « Comptes »");
  expect((await said.textContent()).replace(/\D/g, "")).not.toContain(String(total));
});

test("comptes au téléphone : rien ne déborde, les deux boutons restent là", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  await expect(page.locator("#mode-seg")).toBeVisible();
  await page.locator("#ac-demo-set summary").click();
  await page.locator('[data-step="porte"] summary').click();
  expect(await overflowing(page)).toEqual([]);
});

test.describe("sur un appareil anglais", () => {
  test.use({ locale: "en-GH", timezoneId: "Africa/Accra" });

  test("la page Comptes en anglais, sans un mot de français", async ({ page }) => {
    await open(page);
    await expect(page.locator("#page-title")).toHaveText("Your accounts");
    await expect(page.locator("#ac-demo .ac-badge")).toContainText("in use");
    await page.locator("#ac-demo-set summary").click();
    await page.locator('[data-step="porte"] summary').click();
    const left = await page.locator("#page-accounts").evaluate((root) => {
      const out = [], walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) {
        const n = walk.currentNode, text = n.data.trim();
        if (text && !n.parentElement.closest("pre, .notranslate, [translate=no]")) out.push(text);
      }
      return out;
    });
    expect(left.filter((t) => FRENCH.test(t))).toEqual([]);
  });
});
