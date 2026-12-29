// Page « Vos sections » du panneau, dans un vrai navigateur, en mode
// démonstration (sans réseau) : cryptos, devises, matières premières, indices,
// actions et obligations au même titre, la somme minimale selon le nombre de
// valeurs (celle du serveur, à l'unité près), le choix des sections et de leurs
// valeurs (étudiées, toutes, à la carte), leur portefeuille fictif, le téléphone
// et l'anglais.
import { test, expect } from "@playwright/test";
import { overflowing } from "./debord.js";
import { openRachelle } from "./rachelle.js";

const BASE = "http://127.0.0.1:8799";
const IDS = ["crypto", "forex", "commodities", "indices", "stocks", "bonds"];
const NAMES = ["Cryptos", "Devises", "Matières premières", "Indices", "Actions", "Obligations"];
const FRENCH = /[àâçéèêëîïôûùœ]|\b(?:le|la|les|des|du|une?|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre|vos|aux|cette|ces|qui|elle|ou|par|chaque|aucune?|depuis|selon|jours?|contre|fois|vente|achat|moyenne|baisse|hausse)\b/i;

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
async function open(page) {
  await page.goto(BASE + "/#sections");
  await expect(page.locator("#sx-tiles .sx-tile")).toHaveCount(6);
  return (await page.request.get(BASE + "/api/sections")).json();
}
const calm = (page) => page.locator("#sx-calm strong");
const card = (page, id) => page.locator(`#sx-cards [data-section="${id}"]`);
// Un montant affiché (« 24 000 USDT »), relu comme un nombre ; arrondi au-dessus, comme la page.
const shown = async (locator) => Number((await locator.textContent()).replace(/\D/g, ""));
const up = (x) => Math.ceil(x - 1e-6);
async function ask(page, counts) {
  for (const [k, id] of IDS.entries()) await page.locator(`[data-sum="${id}"] input`).fill(String(counts[k]));
}
// La liste d'une section n'est écrite que quand elle s'ouvre (près de 400 cryptos).
async function unfold(page, id) {
  const fold = card(page, id).locator("details");
  if (await fold.getAttribute("open") === null) await fold.locator("summary").click();
  await expect(fold.locator("[data-code]").first()).toBeVisible();
}
// La règle, écrite une seconde fois : des poches égales, la plus exigeante en fixe la taille.
function rule(d, counts, by) {
  const needs = IDS.map((id, k) => counts[k] && d.rows.filter((r) => r.section === id && r[by] != null).map((r) => r[by]).sort((a, b) => a - b)[counts[k] - 1]).filter(Boolean);
  return up(Math.max(...needs) * needs.length);
}
// Le serveur de démonstration est commun à tous les tests : le choix de départ y est remis.
const restore = (page) => page.evaluate(async (ids) => {
  const { api } = await import("/js/core.js");
  await api("/api/sections", { body: { capital: 1000, sections: Object.fromEntries(ids.map((id) => [id, { on: true, mode: "auto", codes: [] }])) } });
}, IDS);

test("sections : six au même titre, leur portefeuille fictif et ce que dit l'étude", async ({ page }) => {
  const errors = watchErrors(page), d = await open(page);
  await expect(page.locator("#page-title")).toHaveText("Vos sections et la somme minimale");
  await expect(page.locator("#sx-tiles .sx-name")).toHaveText(NAMES);
  await expect(page.locator("#sx-cards h3")).toHaveText(NAMES);
  for (const id of IDS) await expect(card(page, id).locator(".switch input")).toBeChecked();
  const least = IDS.map((id) => Math.min(...d.rows.filter((r) => d.studied[id].includes(r.code) && r.section === id && r.need != null).map((r) => r.need)));
  expect(await shown(page.locator('[data-sx="minimum"] strong'))).toBe(up(Math.max(...least) * 6));      // une valeur étudiée dans chacune
  await expect(page.locator('[data-sx="positions"] strong')).toHaveText(String(d.trial.positions.length));
  await expect(page.locator('[data-sx="return"] .sub')).toContainText("BTC conservé :");
  await expect(page.locator("#sx-pockets tbody tr")).toHaveCount(6);
  await expect(page.locator("#sx-positions tbody tr")).toHaveCount(d.trial.positions.length);
  await expect(page.locator("#sx-chart canvas").first()).toBeVisible();
  await expect(card(page, "forex")).toContainText("A perdu sur les deux périodes");         // dit, pas caché
  await expect(page.locator("#sx-study")).toContainText("Le passé ne garantit rien");
  await expect(page.locator("#sx-where li")).toHaveCount(6);
  await expect(page.locator("#sx-cryptos tbody tr").last()).toContainText("Toutes");         // plus de cryptos ne rapporte pas toujours plus
  const held = d.trial.positions.find((p) => p.section !== "crypto");
  await page.locator("#sx-positions tbody tr", { hasText: held.name }).click();              // une position s'ouvre en grand
  await expect(page.locator("#detail-title")).toContainText(held.name);
  await page.keyboard.press("Escape");
  await expect(page.locator("#detail")).toBeHidden();
  expect(errors).toEqual([]);
});

test("somme minimale : elle suit le nombre de valeurs, et vaut celle du serveur", async ({ page }) => {
  const errors = watchErrors(page), d = await open(page), lines = page.locator("#sx-grid tbody tr");
  await expect(lines).toHaveCount(d.grid.length);
  for (const [k, g] of d.grid.entries()) {                                                  // tableau et calcul, ligne par ligne
    expect(await shown(lines.nth(k).locator("td").nth(1)), `ligne ${g.n}`).toBe(up(g.total));
    await lines.nth(k).click();
    expect(await shown(calm(page)), `${g.n} valeurs`).toBe(up(g.total));
    expect(await shown(page.locator("#sx-rough strong")), `${g.n} valeurs, jours agités`).toBe(up(g.rough));
  }
  await page.getByRole("button", { name: "Jours agités" }).click();
  expect(await shown(lines.first().locator("td").nth(1))).toBe(up(d.grid[0].rough));
  for (const counts of [[5, 2, 0, 1, 0, 0], [10, 0, 0, 0, 0, 0], [3, 4, 5, 20, 8, 2]]) {
    await ask(page, counts);
    expect(await shown(calm(page)), counts.join()).toBe(rule(d, counts, "need"));
    expect(await shown(page.locator("#sx-rough strong")), counts.join()).toBe(rule(d, counts, "rough"));
  }
  await ask(page, [5, 2, 0, 1, 0, 0]);
  await expect(page.locator("#sx-why li").first()).toContainText("3 poches égales");
  await expect(page.locator('[data-sum="bonds"] .sx-need')).toHaveText("Aucune valeur");
  await page.getByRole("button", { name: "5 valeurs", exact: true }).click();                // un lot de change coûte bien plus que le reste
  await expect(page.locator("#sx-why")).toContainText(/Bien moins cher : \d au lieu de 5 dans « Devises »/);
  const crypto = page.locator('[data-sum="crypto"] input');
  await crypto.fill("999");
  await crypto.blur();
  await expect(crypto).toHaveValue(String(d.sections[0].usable));                            // jamais plus qu'il n'en existe
  await ask(page, [0, 0, 0, 0, 0, 0]);
  await expect(calm(page)).toHaveText("—");
  await expect(page.locator("#sx-take")).toBeDisabled();
  expect(errors).toEqual([]);
});

test("somme minimale : en USDT ou dans la monnaie du profil, au choix", async ({ page }) => {
  const d = await open(page), money = (await (await page.request.get(BASE + "/api/status")).json()).devise;
  await expect(page.locator("#sx-calm .sub")).toContainText("FCFA");
  await page.locator('[data-sxunit="local"]').click();
  await expect(calm(page)).toContainText("FCFA");
  expect(await shown(calm(page))).toBe(up(d.grid[0].total * money.rate));
  await expect(page.locator("#sx-calm .sub")).toContainText("USDT");
  await expect(page.locator(".sx-gridunit")).toHaveText("montants en FCFA");
  await page.reload();
  await expect(calm(page)).toContainText("FCFA");                                            // la page s'en souvient
});

test("Rachelle donne la même somme que la page", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  await ask(page, [5, 2, 0, 1, 0, 0]);
  const [today, rough] = [await calm(page).textContent(), await page.locator("#sx-rough strong").textContent()].map((x) => x.replace(/\s/g, " "));
  await openRachelle(page);
  await page.locator("#chat-input").fill("Quelle somme minimale pour 5 cryptos, 2 devises et 1 indice ?");
  await page.locator("#chat-input").press("Enter");
  const answer = page.locator("#chat-log .msg.bot").last();
  await expect(answer).toContainText("Pour 5 cryptos, 2 devises et 1 indice :", { timeout: 15_000 });
  const said = (await answer.textContent()).replace(/\s/g, " ");
  expect(said).toContain(`${today} (≈`);
  expect(said).toContain(`${rough} pour tenir aussi les jours agités`);
  await answer.locator(".msg-actions").getByText("Vos sections").click();
  await expect(page.locator("#page-title")).toHaveText("Vos sections et la somme minimale");
  expect(errors).toEqual([]);
});

test("votre choix : sections, valeurs et capital ; rien ne part avant « Appliquer »", async ({ page }) => {
  const errors = watchErrors(page), posted = [];
  page.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/api/sections")) posted.push(r.postDataJSON()); });
  const d = await open(page), bar = page.locator("#sx-bar"), warning = page.locator("#sx-warnings li"), pockets = page.locator(".sx-pockets");
  await expect(bar).toBeHidden();
  await card(page, "forex").locator(".switch").click();
  await expect(card(page, "forex").locator(".sx-fit")).toHaveText("Section fermée : aucun achat.");
  await expect(pockets).toHaveText(/^5 poches égales de 200/);
  await expect(bar).toContainText("Un nouvel essai s'ouvrira");
  await card(page, "bonds").getByRole("button", { name: "Je choisis" }).click();
  await expect(card(page, "bonds").locator("[data-code]:checked")).toHaveCount(d.studied.bonds.length);     // on part des valeurs étudiées
  await card(page, "bonds").getByRole("button", { name: "Tout décocher" }).click();
  await expect(card(page, "bonds").locator(".sx-fit")).toHaveText("Aucune valeur achetable parmi celles que vous avez cochées.");
  await card(page, "bonds").locator("[data-code]:enabled").first().check();
  await expect(card(page, "bonds").locator(".sx-fit")).toContainText("1 valeur achetable sur 1");
  await unfold(page, "commodities");                                                          // sans accès connu : suivies seulement
  await expect(card(page, "commodities").locator("[data-code]:disabled")).toHaveCount(d.rows.filter((r) => r.section === "commodities" && !d.known.commodities.includes(r.code)).length);
  await card(page, "stocks").getByRole("button", { name: "Toutes", exact: true }).click();     // toutes les valeurs de la section
  const stocks = d.rows.filter((r) => r.section === "stocks" && d.known.stocks.includes(r.code) && r.need != null).length;
  await expect(card(page, "stocks").locator(".sx-fit")).toContainText(`sur ${stocks}.`);
  await expect(card(page, "stocks").locator(".sx-study")).toContainText("toutes ses valeurs");
  await page.locator("#sx-capital").fill("60");
  await expect(warning).toContainText("Ce capital est trop petit");
  for (const id of IDS) if (id !== "forex") await card(page, id).locator(".switch").click();
  await expect(warning).toContainText("Toutes les sections sont fermées");
  await bar.getByRole("button", { name: "Annuler" }).click();
  await expect(bar).toBeHidden();
  await expect(page.locator("#sx-capital")).toHaveValue("1000");
  await expect(pockets).toHaveText(/^6 poches égales de 167/);
  expect(posted).toEqual([]);
  expect(errors).toEqual([]);
});

test("« Prendre ce choix » puis « Appliquer » : enregistré, et relu à la visite suivante", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  try {
    await ask(page, [3, 0, 0, 0, 1, 0]);
    const rough = await shown(page.locator("#sx-rough strong"));
    await page.locator("#sx-take").click();
    for (const [id, n] of [["crypto", 3], ["stocks", 1]]) {
      await unfold(page, id);
      await expect(card(page, id).locator("[data-code]:checked")).toHaveCount(n);
    }
    await expect(page.locator("#sx-cards .switch input:checked")).toHaveCount(2);
    await expect(page.locator("#sx-capital")).toHaveValue(String(rough));                    // de quoi tenir les jours agités
    await page.locator("#sx-bar").getByRole("button", { name: "Appliquer" }).click();
    await expect(page.locator("#toasts")).toContainText("Choix enregistré.");
    await expect(page.locator("#sx-bar")).toBeHidden();
    await expect(page.locator("#sx-messages")).toContainText("le portefeuille fictif le suivra à la prochaine lecture");
    const kept = await open(page);
    expect(kept.sections.filter((s) => s.on).map((s) => [s.id, s.mode, s.codes.length])).toEqual([["crypto", "manual", 3], ["stocks", "manual", 1]]);
    await expect(page.locator("#sx-capital")).toHaveValue(String(rough));
  } finally {
    await restore(page);
  }
  expect(errors).toEqual([]);
});

test("téléphone : rien ne déborde, « Appliquer » reste à portée", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  await card(page, "crypto").locator("summary").click();
  await card(page, "indices").locator(".switch").click();
  const save = page.locator("#sx-bar").getByRole("button", { name: "Appliquer" });
  await expect(save).toBeInViewport({ ratio: 1 });
  await save.click({ trial: true });                                                         // ni la barre d'onglets ni Rachelle devant
  expect(await overflowing(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test.describe("appareil au Ghana", () => {
  test.use({ locale: "en-GH", timezoneId: "Africa/Accra" });

  test("la page Vos sections en anglais, sans un mot de français", async ({ page }) => {
    const errors = watchErrors(page), d = await open(page);
    await expect(page.locator("#page-title")).toHaveText("Your sections and the minimum amount");
    await expect(page.locator("#sx-tiles .sx-name")).toHaveText(["Cryptos", "Currencies", "Commodities", "Indices", "Stocks", "Bonds"]);
    await unfold(page, "bonds");
    for (const n of ["1 asset", "5 assets", "All"]) {
      await page.locator("#sx-sum").getByRole("button", { name: n, exact: true }).click();   // chaque phrase du calcul
      const found = await words(page, d);
      expect(found.length).toBeGreaterThan(200);
      expect(found.filter((x) => FRENCH.test(x)), n).toEqual([]);
    }
    await page.locator("#sx-capital").fill("60");
    await card(page, "forex").locator(".switch").click();
    expect((await words(page, d)).filter((x) => FRENCH.test(x))).toEqual([]);
    expect(errors).toEqual([]);
  });
});

// Tous les textes de la page, sans les noms des valeurs (jamais traduits, même au milieu d'une phrase).
async function words(page, d) {
  const names = d.rows.flatMap((r) => [r.name, r.en, r.full]).filter(Boolean).sort((a, b) => b.length - a.length);
  const found = await page.evaluate(() => {
    const it = document.createTreeWalker(document.querySelector("#page-sections"), NodeFilter.SHOW_TEXT), out = [];
    for (let n = it.nextNode(); n; n = it.nextNode()) if (!n.parentElement.closest("[translate='no']")) out.push(n.nodeValue.trim());
    return out.filter(Boolean);
  });
  return found.map((x) => names.reduce((s, name) => s.split(name).join(""), x));
}
