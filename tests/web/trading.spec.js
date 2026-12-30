// Page « Trading manuel » du panneau (docs/TRADING_MANUEL.md), dans un vrai
// navigateur, en mode démonstration : acheter, corriger, vendre, dessiner, poser
// une alerte, filtrer les six sections, relire son bilan, s'exercer sur le passé ;
// au téléphone et en anglais. Tout s'y joue en argent fictif.
import { test, expect } from "@playwright/test";
import { overflowing } from "./debord.js";

const BASE = "http://127.0.0.1:8799";
const FRENCH = /[àâçéèêëîïôûùœ]|\b(?:le|la|les|des|du|une?|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre|vos|aux|cette|ces|qui|elle|ou|par|chaque|aucune?|depuis|selon|jours?|contre|fois|vente|achat|vendre|acheter|cours|somme|ordres?|moyenne|baisse|hausse|valeurs?)\b/i;
const VIEWS = ["trade", "market", "review", "replay"];

// ---------- Le serveur de démonstration ----------
// Il est commun à tous les tests : chacun le rend comme il l'a trouvé.
const purse = async (page) => (await page.request.get(BASE + "/api/trading")).json();
const values = async (page) => (await (await page.request.get(BASE + "/api/values")).json()).rows;
const sheet = async (page, key) => (await page.request.get(BASE + "/api/trading/value?key=" + encodeURIComponent(key))).json();
const post = (page, path, data) => page.request.post(BASE + "/api/trading/" + path, { headers: { "X-TrendGuard": "1", Origin: BASE }, data });
let before = null;

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => { try { localStorage.setItem("tg:wait", "0"); } catch { /* bloqué */ } });
  before = await purse(page);
});
test.afterEach(async ({ page }) => {
  const now = await purse(page), added = (rows, old) => rows.filter((x) => !old.some((y) => y.id === x.id));
  for (const p of added(now.positions, before.positions)) await post(page, "position", { do: "sell", id: p.id, share: 100 });
  for (const o of added(now.orders, before.orders)) await post(page, "order", { do: "cancel", id: o.id });
  for (const a of added(now.marks.alerts, before.marks.alerts)) await post(page, "mark", { do: "unalert", id: a.id });
  for (const l of now.marks.lists.filter((x) => !before.marks.lists.some((y) => y.name === x.name))) await post(page, "mark", { do: "unlist", name: l.name });
});

// ---------- La page ----------
function watchErrors(page) {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text());
  });
  return errors;
}
async function open(page, key = "btc/usdt") {
  await page.addInitScript((k) => { try { if (!localStorage.getItem("tg:trade:key")) localStorage.setItem("tg:trade:key", k); } catch { /* bloqué */ } }, key);
  await page.goto(BASE + "/#trading");
  await expect(page.locator(".tr-strip .tr-fig")).toHaveCount(6);
  await expect(page.locator(".tr-quote-name")).toBeVisible();
  await expect(page.locator(".tr-frame .tr-note").first()).toBeHidden();          // les bougies sont là
}
const see = (page, view) => page.locator(`.tr-head [data-pick="${view}"]`).click();
const lines = (page, tab) => page.locator(`.tr-lines [data-pick="${tab}"]`);
const announced = (page, text) => expect(page.locator(".toast", { hasText: text }).first()).toBeVisible();
async function area(page) {                                                       // le graphique, amené au milieu de l'écran
  const chart = page.locator(".tr-chart").first();
  await chart.evaluate((e) => e.scrollIntoView({ block: "center", behavior: "instant" }));
  return chart.boundingBox();
}
const at = (box, x, y) => [box.x + box.width * x, box.y + box.height * y];
const named = (page, row) => page.evaluate(async (r) => (await import("/js/valeurs.js")).short(r), row);

test("un bouton en haut, un onglet : la page s'ouvre ; en Live, rien ne part d'ici", async ({ page }) => {
  const errors = watchErrors(page), sent = [];
  page.on("request", (r) => { if (r.method() === "POST" && r.url().includes("/api/trading/") && !r.url().endsWith("/check")) sent.push(r.url()); });
  await page.goto(BASE + "/#dash");
  await page.locator('#trade-seg [data-trade="manual"]').click();
  await expect(page.locator("#page-title")).toHaveText("Trading manuel");
  await expect(page.locator('#trade-seg [data-trade="manual"]')).toHaveAttribute("aria-current", "true");
  await expect(page.locator('.tab[data-tab="trading"]')).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".tr-strip .tr-fig .label")).toHaveText(["Votre bourse fictive", "Libre", "Investi", "Gains en cours", "Risque ouvert", "Bitcoin conservé"]);
  await expect(page.locator("#page-trading")).toContainText("cours et bourse d'exemple");
  await expect(page.locator(".tr-ticket")).toContainText("argent fictif");
  await see(page, "live");
  await expect(page.locator("#page-trading")).toContainText("Cette plateforme n'envoie encore aucun ordre réel");
  await expect(page.locator(".tr-ticket")).toBeHidden();
  await page.getByRole("button", { name: "Voir les étapes du compte Live" }).click();
  await expect(page.locator("#page-title")).toHaveText("Vos comptes");
  await page.getByRole("button", { name: "Ouvrir le trading manuel" }).click();   // et retour, par la page « Comptes »
  await expect(page.locator("#page-title")).toHaveText("Trading manuel");
  expect(sent).toEqual([]);
  expect(errors).toEqual([]);
});

test("acheter avec un stop et un objectif, corriger, tout vendre : tout est au journal", async ({ page }) => {
  const errors = watchErrors(page), held = before.positions.length;
  await open(page);
  const ticket = page.locator(".tr-ticket"), go = ticket.locator(".tr-go");
  await ticket.getByLabel("Somme à engager").fill("500");
  await ticket.getByLabel("Stop : vente si le cours tombe à").fill("5 %");
  await ticket.getByLabel("Objectif : vente si le cours monte à").fill("2R");
  await expect(go).toHaveText(/^Acheter pour 500\sUSDT$/);
  await expect(ticket.locator(".tr-recap dt")).toHaveText(["Vous achetez", "Somme engagée", "Risque au stop", "Gain à l'objectif", "Gain pour 1 risqué", "Frais aller-retour", "Seuil de rentabilité"]);
  await go.click();
  await announced(page, "acheté à");
  await expect(lines(page, "positions")).toHaveText(`Positions (${held + 1})`);
  const mine = (await purse(page)).positions.find((p) => !before.positions.some((q) => q.id === p.id));
  expect(mine.key).toBe("btc/usdt");
  expect(mine.own_stop / mine.entry).toBeCloseTo(0.95, 2);
  expect(mine.target / mine.entry).toBeCloseTo(1.10, 2);                          // deux fois ce qui est risqué
  expect(mine.cost).toBeCloseTo(500, 0);
  // Corriger : un stop plus haut, et le ticket « Vendre » la connaît.
  const line = page.locator(".tr-table tbody tr", { hasText: await named(page, mine) });
  await line.getByRole("button", { name: "Gérer" }).click();
  const manage = page.locator(".tr-manage");
  await manage.getByLabel("Stop", { exact: true }).fill(String(Math.round(mine.entry * 0.97)));
  await manage.getByRole("button", { name: "Enregistrer" }).click();
  await expect(manage).toHaveCount(0);
  expect((await purse(page)).positions.find((p) => p.id === mine.id).own_stop / mine.entry).toBeCloseTo(0.97, 2);
  await page.locator('.tr-side [data-pick="sell"]').click();
  await expect(ticket.locator(".tr-sell")).toHaveCount(1);
  // Vendre : une confirmation, puis le journal.
  await line.getByRole("button", { name: "Gérer" }).click();
  await manage.getByRole("button", { name: "Tout vendre" }).click();
  expect((await purse(page)).positions).toHaveLength(held + 1);                   // rien tant que ce n'est pas confirmé
  await manage.getByRole("button", { name: "Confirmer la vente" }).click();
  await announced(page, "vendu par vous");
  await expect(lines(page, "positions")).toHaveText(`Positions (${held})`);
  await expect(ticket.locator(".tr-sell")).toHaveCount(0);
  await lines(page, "log").click();
  const last = page.locator(".tr-table tbody tr").first();
  await expect(last).toContainText("Vente");
  await expect(last).toContainText("vendu par vous");
  expect(errors).toEqual([]);
});

test("un ordre impossible dit pourquoi ; une limite attend, se change et s'annule", async ({ page }) => {
  const errors = watchErrors(page), waiting = before.orders.length;
  await open(page);
  const ticket = page.locator(".tr-ticket"), go = ticket.locator(".tr-go"), said = ticket.locator(".tr-said");
  await expect(said).toContainText("Écrivez la somme à engager.");
  await expect(go).toBeDisabled();
  await ticket.locator('[aria-label="Calculer la somme"] [data-pick="risk"]').click();
  await expect(said).toContainText("Une somme calculée d'après le risque demande un stop.");
  await ticket.getByRole("button", { name: "10 %", exact: true }).click();        // un stop à 10 %, et 1 % de la bourse risqué
  await expect(go).toBeEnabled();
  await expect(ticket.locator(".tr-recap")).toContainText("(1,00 %)");
  await expect(said).not.toContainText("Écrivez");
  await ticket.getByLabel("Stop : vente si le cours tombe à").fill("999999999");
  await expect(said).toContainText("Le stop doit rester sous le cours d'achat");
  await expect(go).toBeDisabled();
  // Une limite : proposée sous le cours, posée, changée, annulée.
  await ticket.getByLabel("Stop : vente si le cours tombe à").fill("10 %");
  await ticket.locator('[aria-label="Calculer la somme"] [data-pick="amount"]').click();
  await ticket.getByLabel("Somme à engager").fill("300");
  await ticket.locator('.tr-kinds [data-pick="limite"]').click();
  await expect(ticket.getByLabel("Limite d'achat")).not.toHaveValue("");
  await expect(go).toHaveText(/^Poser l'ordre : 300\sUSDT$/);
  await go.click();
  await announced(page, "ordre posé");
  await expect(lines(page, "orders")).toHaveText(`Ordres en attente (${waiting + 1})`);
  await lines(page, "orders").click();
  const mine = (await purse(page)).orders.find((o) => !before.orders.some((q) => q.id === o.id));
  const line = page.locator(".tr-table tbody tr", { hasText: /300\sUSDT/ });
  await line.getByRole("button", { name: "Gérer" }).click();
  await page.locator(".tr-manage").getByLabel("Limite d'achat").fill(String(Math.round(mine.limit * 0.98)));
  await page.locator(".tr-manage").getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.locator(".tr-manage")).toHaveCount(0);
  expect((await purse(page)).orders.find((o) => o.id === mine.id).limit / mine.limit).toBeCloseTo(0.98, 3);
  await line.getByRole("button", { name: "Annuler" }).click();
  await announced(page, "ordre annulé, à votre demande");
  await expect(lines(page, "orders")).toHaveText(`Ordres en attente (${waiting})`);
  expect(errors).toEqual([]);
});

test("les six sections et la BRVM au même titre : même recherche, même ticket", async ({ page }) => {
  const errors = watchErrors(page), rows = await values(page);
  await open(page);
  const ticket = page.locator(".tr-ticket"), go = ticket.locator(".tr-go");
  await ticket.getByLabel("Somme à engager").fill("3000");
  for (const key of ["eurusd", "or", "sp500", "nvda", "tlt", "brvm_snts", "eth/usdt"]) {
    const row = rows.find((r) => r.key === key), name = await named(page, row);
    await page.getByLabel("Chercher une valeur à trader").fill(name);
    await page.locator(".tr-found li", { hasText: name }).first().click();
    await expect(ticket.locator(".tr-quote-name"), key).toHaveText(name);
    await expect(page.locator(".tr-frame.active .tr-name, .tr-frame .tr-name").first(), key).toHaveText(name);
    const s = await sheet(page, key);
    await expect(go, key).toBeEnabled();
    await expect(go, key).toHaveText(s.open ? /^Acheter pour [\d\s,]+\sUSDT$/ : /^Acheter à l'ouverture : [\d\s,]+\sUSDT$/);
    await expect(ticket.locator(".tr-recap"), key).toContainText("Frais aller-retour");
    await expect(page.locator(".tr-depth"), key).toBeVisible({ visible: row.section === "crypto" });      // seule Binance publie son carnet
  }
  await page.locator(".tr-depth summary").click();
  await expect(page.locator(".tr-book li")).toHaveCount(21);                      // dix ventes, l'écart, dix achats
  // La règle du bot, les frais et l'accès de la valeur : repliés, à un clic.
  await ticket.locator("summary", { hasText: "Cette valeur" }).click();
  await expect(ticket.locator(".tr-about dt").first()).toHaveText("Avis de la règle du bot");
  await expect(ticket.locator(".tr-about")).toContainText("Où l'acheter pour de vrai");
  expect(errors).toEqual([]);
});

test("les marchés : filtres, tri, carte de chaleur, et un clic mène au ticket", async ({ page }) => {
  const errors = watchErrors(page), rows = await values(page);
  await open(page);
  await see(page, "market");
  const pane = page.locator('.tr-pane[data-view="market"]'), count = pane.locator(".tr-seen strong"), cells = (n) => pane.locator(`tbody tr td:nth-child(${n})`).allTextContents();
  const numbers = async (n) => (await cells(n)).filter((x) => x !== "–").map((x) => Number(x.replace("−", "-").replace(",", ".").replace(/[^\d.-]/g, "")));
  await expect(count).toHaveText(`${rows.length} valeurs sur ${rows.length}`);
  await pane.locator(".chip", { hasText: "En repli dans une hausse" }).click();
  await expect(count).not.toHaveText(`${rows.length} valeurs sur ${rows.length}`);
  expect((await numbers(4)).every((x) => x <= -3)).toBe(true);                    // sept jours
  expect((await numbers(7)).every((x) => x >= 0)).toBe(true);                     // au-dessus de sa moyenne de 150 séances
  await pane.locator(".chip", { hasText: /^Tout$/ }).click();
  await pane.getByRole("button", { name: "30 j", exact: true }).first().click();
  await expect(pane.locator('th[aria-sort="descending"]')).toContainText("30 j");
  const month = await numbers(5);
  expect(month).toEqual([...month].sort((a, b) => b - a));
  await pane.locator(".chip", { hasText: /^Cryptos$/ }).click();                  // une section de moins
  await expect(count).toHaveText(`${rows.filter((r) => r.section !== "crypto").length} valeurs sur ${rows.length}`);
  await pane.locator(".chip", { hasText: /^Cryptos$/ }).click();
  const file = page.waitForEvent("download");
  await pane.getByRole("button", { name: "Exporter pour un tableur" }).click();
  expect((await file).suggestedFilename()).toMatch(/^valeurs-\d{4}-\d\d-\d\d\.csv$/);
  await pane.getByRole("button", { name: "Carte de chaleur" }).click();
  await expect(pane.locator(".tr-heat-part h3")).toHaveText(["Cryptos", "Devises", "Matières premières", "Indices", "Actions", "Obligations"]);
  const tile = pane.locator(".tr-heat-part").nth(2).locator(".tr-tile").first(), name = await tile.locator("strong").textContent();
  await tile.click();
  await expect(page.locator(".tr-quote-name")).toHaveText(name);
  expect(errors).toEqual([]);
});

test("un dessin reste après un rechargement ; la touche Suppr l'efface", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  const drawn = async () => (await sheet(page, "btc/usdt")).drawn;
  expect(await drawn()).toEqual([]);
  await page.getByRole("button", { name: /^Aimant/ }).click();                    // les points là où l'on clique
  await page.getByRole("button", { name: "Ligne de tendance" }).click();
  const box = await area(page);
  await page.mouse.click(...at(box, 0.3, 0.62));
  await page.mouse.move(...at(box, 0.45, 0.5), { steps: 4 });
  await page.mouse.click(...at(box, 0.6, 0.42));
  await expect.poll(async () => (await drawn()).length).toBe(1);
  expect((await drawn())[0].points).toHaveLength(2);
  await page.reload();
  await expect(page.locator(".tr-quote-name")).toBeVisible();
  await expect(page.locator(".tr-frame .tr-note").first()).toBeHidden();
  const same = await area(page);
  await expect(async () => {                                                      // toujours là : un clic sur elle la choisit
    await page.mouse.click(...at(same, 0.375, 0.57));
    await expect(page.locator(".tr-inks")).toBeVisible({ timeout: 500 });
  }).toPass();
  await page.keyboard.press("Delete");
  await expect.poll(async () => (await drawn()).length).toBe(0);
  await expect(page.locator(".tr-inks")).toBeHidden();
  expect(errors).toEqual([]);
});

test("clic droit : un ordre, un stop ou une alerte à ce cours", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page, "or");
  const box = await area(page);
  await page.mouse.click(...at(box, 0.4, 0.62), { button: "right" });
  const menu = page.locator(".tr-menu .tr-menu-row");
  await expect(menu).toHaveText([/^Acheter à .+ ou moins$/, /^Stop à /, /^Alerte à /]);
  await menu.first().click();
  await expect(page.locator('.tr-kinds [data-pick="limite"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".tr-ticket").getByLabel("Limite d'achat")).not.toHaveValue("");
  await page.locator('.tr-kinds [data-pick="marche"]').click();
  await page.mouse.click(...at(await area(page), 0.4, 0.62), { button: "right" });
  await menu.nth(2).click();
  await announced(page, "Alerte posée.");
  expect((await purse(page)).marks.alerts).toHaveLength(before.marks.alerts.length + 1);
  expect(errors).toEqual([]);
});

test("un stop se déplace sur le graphique : par sa ligne, et par le bord même de son étiquette", async ({ page }) => {
  const errors = watchErrors(page), gold = before.positions.find((p) => p.key === "or");
  await open(page, "or");
  const { x, y, width, height } = await area(page);
  // Le curseur annonce-t-il un déplacement ici ? Il change à l'image suivante.
  const grip = async (a, b) => {
    await page.mouse.move(a, b);
    return page.evaluate(([u, v]) => new Promise((done) => {
      requestAnimationFrame(() => requestAnimationFrame(() => done(getComputedStyle(document.elementFromPoint(u, v)).cursor === "ns-resize")));
    }), [a, b]);
  };
  const lowest = async (a) => {                                                   // la plus basse des lignes que l'on déplace : le stop
    for (let b = y + height - 40; b > y + 40; b -= 4) if (await grip(a, b)) return b;
    return 0;
  };
  const pull = async (a, b, by) => {
    await page.mouse.move(a, b);
    await page.mouse.down();
    await page.mouse.move(a, b + by / 2, { steps: 3 });
    await page.mouse.move(a, b + by, { steps: 3 });
    await page.mouse.up();
  };
  const stop = async () => (await purse(page)).positions.find((p) => p.id === gold.id).own_stop;
  // Par sa ligne, loin des étiquettes : descendu.
  const left = x + width * 0.06, line = await lowest(left);
  expect(line).toBeGreaterThan(0);
  await pull(left, line, 22);
  await expect.poll(stop).toBeLessThan(gold.own_stop);
  const low = await stop();
  // Par le dernier demi-pixel où le curseur l'annonce encore, au bas de l'étiquette : remonté.
  const now = await lowest(left);
  let label = 0, edge = now + 5;                                                  // la ligne se saisit à 5 pixels, l'étiquette à 11
  for (let part = 0.2; part < 0.86 && !label; part += 0.04) if (await grip(x + width * part, edge)) label = x + width * part;
  expect(label).toBeGreaterThan(0);
  for (let b = edge; b < edge + 8; b += 0.5) if (await grip(label, b)) edge = b; else break;
  await pull(label, edge, -14);
  await expect.poll(stop).toBeGreaterThan(low);
  await post(page, "position", { do: "change", id: gold.id, stop: gold.own_stop });
  expect(await stop()).toBeCloseTo(gold.own_stop, 4);
  expect(errors).toEqual([]);
});

test("quatre graphiques, un indicateur de plus, une comparaison : retrouvés au retour", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  const bar = page.locator(".tr-bar"), frames = page.locator(".tr-frame");
  await bar.getByRole("button", { name: "4", exact: true }).click();
  await expect(frames).toHaveCount(4);
  for (const n of [0, 1, 2, 3]) await expect(frames.nth(n).locator(".tr-note")).toBeHidden();
  await frames.nth(1).locator(".tr-chart").click({ position: { x: 60, y: 60 } });                 // l'actif : celui que l'on touche
  await expect(frames.nth(1)).toHaveClass(/active/);
  await expect(page.locator(".tr-quote-name")).toHaveText(await frames.nth(1).locator(".tr-name").textContent());
  const count = bar.locator(".count"), was = Number(await count.textContent());
  await bar.getByRole("button", { name: /^Indicateurs/ }).click();
  await page.locator('.tr-drop-box input[data-ind="rsi"]').check();
  await expect(count).toHaveText(String(was + 1));
  await page.keyboard.press("Escape");
  await bar.getByRole("button", { name: "Comparer", exact: true }).click();
  await page.getByLabel("Valeur à comparer").fill("bitcoin");
  await page.locator(".tr-drop-box .found li").first().click();
  await expect(bar.getByRole("button", { name: "Comparer", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(frames).toHaveCount(4);
  await expect(count).toHaveText(String(was + 1));
  await expect(bar.getByRole("button", { name: "Comparer", exact: true })).toHaveAttribute("aria-pressed", "true");
  const picture = page.waitForEvent("download");
  await bar.getByRole("button", { name: "Enregistrer ce graphique en image" }).click();
  expect((await picture).suggestedFilename()).toMatch(/^graphique-.+\.png$/);
  expect(errors).toEqual([]);
});

test("une alerte et une liste : posées, retirées ; une alerte déjà vraie est refusée", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page, "or");
  const alarm = page.locator(".tr-alarm"), rows = alarm.locator(".tr-alerts").first().locator("li");
  await expect(rows).toHaveCount(before.marks.alerts.length);
  await expect(alarm.getByPlaceholder("Niveau")).not.toHaveValue("");             // proposé : 2 % plus haut
  await alarm.getByRole("button", { name: "Poser l'alerte" }).click();
  await announced(page, "Alerte posée.");
  await expect(rows).toHaveCount(before.marks.alerts.length + 1);
  await alarm.getByPlaceholder("Niveau").fill("1");
  await alarm.getByRole("button", { name: "Poser l'alerte" }).click();
  await expect(page.locator(".toast.err")).toBeVisible();
  await expect(rows).toHaveCount(before.marks.alerts.length + 1);
  await rows.last().getByRole("button", { name: "Retirer cette alerte" }).click();
  await expect(rows).toHaveCount(before.marks.alerts.length);
  // Une liste à soi.
  const lists = page.locator(".tr-lists"), picked = lists.locator(".tr-list li");
  await lists.getByPlaceholder("Nom de la liste").fill("Essai du test");
  await lists.getByRole("button", { name: "Créer une liste" }).click();
  await expect(lists.getByLabel("Liste de valeurs")).toHaveValue("Essai du test");
  await expect(picked).toHaveCount(1);
  await lists.getByPlaceholder("or, bitcoin, AAPL…").fill("bitcoin, nvidia, zzzzzz");
  await lists.getByRole("button", { name: "Ajouter", exact: true }).click();
  await announced(page, "Introuvable : zzzzzz");
  await expect(picked).toHaveCount(3);
  await lists.getByRole("button", { name: "Supprimer la liste" }).click();
  await lists.getByRole("button", { name: "Confirmer" }).click();
  await expect(lists.getByLabel("Liste de valeurs").locator("option", { hasText: "Essai du test" })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("le bilan : un verdict prudent, le bitcoin en regard, une note gardée, l'export", async ({ page }) => {
  const errors = watchErrors(page), history = await (await page.request.get(BASE + "/api/trading/history")).json();
  await open(page);
  await see(page, "review");
  const pane = page.locator('.tr-pane[data-view="review"]');
  await expect(pane.locator(".tr-verdict")).toHaveText(`${history.stats.n} trades clos : trop peu pour juger une méthode. Comptez-en au moins ${history.enough}.`);
  await expect(pane.locator(".tr-curve canvas").first()).toBeVisible();
  await expect(pane).toContainText("Bitcoin conservé sans rien faire, même période");
  await expect(pane.locator(".tr-split h3")).toHaveText(["Répartition des résultats, en R", "Par section", "Avec ou contre la règle du bot", "Par sortie", "Par type d'ordre", "Par étiquette"]);
  const oldest = history.trades[history.trades.length - 1];
  await pane.locator(".tr-table tbody tr").nth(history.trades.length - 1).getByRole("button", { name: "Note" }).click();
  await pane.getByPlaceholder("Votre note").fill("Relire cet achat");
  await pane.getByRole("button", { name: "Garder" }).click();
  const kept = async () => (await (await page.request.get(BASE + "/api/trading/history")).json()).trades.find((t) => t.id === oldest.id).note;
  await expect.poll(kept).toBe("Relire cet achat");
  await post(page, "note", { id: oldest.id, tag: oldest.tag, note: oldest.note || "" });
  const file = page.waitForEvent("download");
  await pane.getByRole("button", { name: "Exporter pour un tableur" }).click();
  expect((await file).suggestedFilename()).toMatch(/\.csv$/);
  // Recommencer demande une confirmation : un seul clic ne change rien.
  await pane.getByRole("button", { name: "Recommencer" }).click();
  await expect(pane.getByRole("button", { name: "Confirmer : tout reprendre à zéro" })).toBeVisible();
  expect((await purse(page)).trades).toBe(before.trades);
  expect(errors).toEqual([]);
});

test("le rejeu : on décide sans connaître la suite, et sa bourse ne bouge pas", async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  await see(page, "replay");
  const pane = page.locator('.tr-pane[data-view="replay"]'), when = pane.locator(".tr-seen .sub"), recap = pane.locator(".tr-below .tr-recap");
  await pane.getByRole("button", { name: "Commencer", exact: true }).click();
  await expect(when).toContainText("bougie 0 sur");
  await page.keyboard.press("ArrowRight");
  await expect(when).toContainText("bougie 1 sur");
  await pane.getByRole("button", { name: "Acheter", exact: true }).click();
  await expect(recap).toContainText("Votre résultat");
  await expect(recap.getByRole("button", { name: "Tout vendre" })).toBeVisible();
  for (const n of [2, 3, 4]) {
    await page.keyboard.press("ArrowRight");
    await expect(when).toContainText(`bougie ${n} sur`);
  }
  await expect(recap).toContainText("Valeur gardée sans rien faire");
  // À l'aveugle : ni le nom ni la date, jusqu'à ce qu'on les demande.
  await pane.getByLabel("À l'aveugle : cacher la valeur et la date").check();
  await pane.getByRole("button", { name: "Au hasard" }).click();
  await expect(pane.locator(".tr-seen strong")).toHaveText("Valeur cachée");
  await expect(when).toHaveText(/^Bougie 0 sur \d+$/);
  await pane.getByRole("button", { name: "Révéler la valeur" }).click();
  await expect(pane.locator(".tr-seen strong")).not.toHaveText("Valeur cachée");
  await expect(when).toHaveText(/^\d\d\/\d\d\/\d{4} · bougie 0 sur \d+$/);
  const now = await purse(page);
  expect([now.positions.length, now.trades, now.log.length]).toEqual([before.positions.length, before.trades, before.log.length]);
  expect(errors).toEqual([]);
});

test("au clavier : chercher, acheter, vendre, changer d'unité de temps", async ({ page }) => {
  await open(page);
  await page.keyboard.press("/");
  await expect(page.getByLabel("Chercher une valeur à trader")).toBeFocused();
  await page.locator(".tr-quote-name").click();                                   // on quitte le champ
  await page.keyboard.press("5");
  await expect(page.locator('.tr-iv [data-pick="4h"]')).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("v");
  await expect(page.locator('.tr-side [data-pick="sell"]')).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("a");
  await expect(page.locator(".tr-ticket").getByLabel("Somme à engager")).toBeFocused();
  await page.keyboard.press("1");                                                 // dans un champ, un chiffre reste un chiffre
  await expect(page.locator(".tr-ticket").getByLabel("Somme à engager")).toHaveValue("1");
  await expect(page.locator('.tr-iv [data-pick="4h"]')).toHaveAttribute("aria-pressed", "true");
});

test("« Trader » : de la fenêtre d'une valeur à son ticket", async ({ page }) => {
  await page.goto(BASE + "/#commodities");
  await page.locator("#page-commodities").getByText("Or", { exact: true }).first().click();
  await page.locator("#detail-trade").click();
  await expect(page.locator("#page-title")).toHaveText("Trading manuel");
  await expect(page.locator("dialog[open]")).toHaveCount(0);
  await expect(page.locator(".tr-quote-name")).toHaveText("Or");
});

test("au téléphone : les quatre vues tiennent dans l'écran", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "or");
  for (const view of VIEWS) {
    await see(page, view);
    await expect(page.locator(`.tr-pane[data-view="${view}"] .card`).first()).toBeVisible();
    if (view === "replay") {
      await page.getByRole("button", { name: "Commencer", exact: true }).click();
      await expect(page.locator("#page-trading .tr-below")).toBeVisible();
    }
    expect(await overflowing(page), view).toEqual([]);
  }
  expect(errors).toEqual([]);
});

test.describe("sur un appareil anglais", () => {
  test.use({ locale: "en-GH", timezoneId: "Africa/Accra" });

  test("les quatre vues en anglais, sans un mot de français", async ({ page }) => {
    const errors = watchErrors(page);
    await open(page, "or");
    await expect(page.locator("#page-title")).toHaveText("Manual trading");
    await page.locator(".tr-ticket").getByLabel("Amount to commit").fill("400");
    await page.locator(".tr-ticket").getByLabel("Stop: sell if the price falls to").fill("0.2 %");              // un stop serré, et son avertissement
    await expect(page.locator(".tr-ticket .tr-go")).toHaveText(/^Buy for 400\sUSDT$/);
    for (const summary of await page.locator(".tr-ticket summary").all()) await summary.click();
    await page.locator(".tr-lines .btn", { hasText: "Manage" }).first().click();
    for (const view of [...VIEWS, "live"]) {
      await see(page, view);
      if (view === "replay") {
        await page.getByRole("button", { name: "Start", exact: true }).click();
        await expect(page.locator("#page-trading .tr-below")).toBeVisible();
      }
      if (view === "review") await expect(page.locator(".tr-verdict")).toBeVisible();
      await expect.poll(async () => (await words(page)).filter((x) => FRENCH.test(x)), { message: view }).toEqual([]);
    }
    expect(errors).toEqual([]);
  });
});

// Ce que la page montre et ce que disent ses info-bulles ; sans les noms des
// valeurs ni vos propres mots, jamais traduits.
const words = (page) => page.evaluate(() => {
  const root = document.querySelector("#page-trading"), out = [], kept = (e) => !e.closest("[translate='no'], .notranslate, pre, code") && !e.closest("[hidden]");
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) if (kept(walk.currentNode.parentElement)) out.push(walk.currentNode.data.trim());
  root.querySelectorAll("[title], [placeholder], [aria-label]").forEach((e) => { if (kept(e)) ["title", "placeholder", "aria-label"].forEach((a) => out.push(e.getAttribute(a) || "")); });
  return [...new Set(out.filter(Boolean))];
});
