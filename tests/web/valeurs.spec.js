// Toutes les valeurs au même titre, dans un vrai navigateur, en mode
// démonstration (sans réseau) : les six cartes du tableau de bord, la liste
// unique, ses filtres et son tri, la fiche d'une valeur, les graphiques que l'on
// ajoute, les articles reliés aux valeurs, le téléphone et l'anglais. Les nombres
// attendus sont ceux du serveur, relus à chaque essai.
import { test, expect } from "@playwright/test";

const BASE = "http://127.0.0.1:8799";
const TABS = { crypto: "assets", forex: "forex", commodities: "commodities", indices: "indices", stocks: "stocks", bonds: "bonds" };
const FRENCH = /[àâçéèêëîïôûùœ]|\b(?:le|la|les|des|du|une?|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre|vos|aux|cette|ces|qui|elle|ou|par|chaque|aucune?|depuis|selon|jours?|contre|fois|vente|achat|moyenne|baisse|hausse|valeurs?)\b/i;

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
const read = async (page, path) => (await page.request.get(BASE + path)).json();
const total = (sections, key) => sections.reduce((n, s) => n + s[key], 0);
const shown = async (locator) => (await locator.textContent()).replace(/\s/g, " ");

test("tableau de bord : les six sections côte à côte, avec les mêmes lignes", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#dash");
  await expect(page.locator("#d-six .six-card")).toHaveCount(6);
  await expect(page.locator("#d-six .six-count").first()).toContainText("suivies");
  const o = await read(page, "/api/overview");
  for (const s of o.sections) {
    const card = page.locator(`#d-six [data-section="${s.id}"]`);
    await expect(card.locator(".six-count")).toHaveText(`${s.followed} suivies`);
    await expect(card.locator(".six-moves")).toHaveText(`▲ ${s.rising} en hausse ▼ ${s.falling} en baisse`);
    await expect(card.locator(".six-signal"), s.id).toContainText(/Achats fermés|achats? possibles?|Proche d'un achat|Aucun achat en vue/);
    await expect(card.locator(".six-pocket"), s.id).toContainText("Votre poche");
  }
  await expect(page.locator("#d-up")).toHaveText(String(total(o.sections, "rising")));
  await expect(page.locator("#d-pos")).toHaveText(String(o.trial.positions.length + 6));                // vos sections, puis l'essai du bot
  await expect(page.locator("#d-thoughts li")).toHaveCount(6);                                       // ce que le bot pense de chacune
  await expect(page.locator("#d-trial-facts")).toContainText("Somme minimale pour ces sections");
  for (const [id, tab] of Object.entries(TABS)) {                                                    // chaque carte mène à sa page
    await page.locator(`#d-six [data-section="${id}"]`).click();
    await expect(page).toHaveURL(new RegExp(`#${tab}$`));
    await page.goto(BASE + "/#dash");
  }
  expect(errors).toEqual([]);
});

test("tableau de bord : chercher n'importe quelle valeur ouvre sa fiche", async ({ page }) => {
  const errors = watchErrors(page), found = page.locator("#d-found .found-row"), title = page.locator("#detail-title");
  await page.goto(BASE + "/#dash");
  for (const [asked, name] of [["naira", "USD/NGN"], ["toyota", "Toyota"], ["cacao", "Cacao"], ["shib", "SHIB"], ["cac 40", "CAC 40"], ["tlt", "TLT"]]) {
    await page.locator("#d-search").fill(asked);
    await expect(found.first(), asked).toContainText(name);
    await found.first().click();
    await expect(title, asked).toContainText(name);
    await page.keyboard.press("Escape");
  }
  await page.locator("#d-search").fill("zzz-introuvable");
  await expect(page.locator("#d-found")).toHaveText("Aucune valeur ne correspond.");
  await page.locator("#d-signals-card").click();                                                     // « Achats possibles » ouvre la liste filtrée
  await expect(page).toHaveURL(/#values$/);
  await expect(page.locator('#page-values [data-vfilter="signal"]')).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});

test("toutes les valeurs : une seule liste, les mêmes filtres et le même tri", async ({ page }) => {
  const errors = watchErrors(page), sec = page.locator("#page-values"), rows = sec.locator("tbody tr"), said = sec.locator(".value-count");
  await page.goto(BASE + "/#values");
  await expect(rows).toHaveCount(100);
  const d = await read(page, "/api/values"), count = (keep) => d.rows.filter(keep).length;
  await expect(said).toHaveText(`100 valeurs affichées sur ${d.rows.length}`);
  const filters = { all: () => true, signal: (r) => r.buying === "signal", near: (r) => r.buying === "proche", up: (r) => r.trend && !r.pegged,
    buyable: (r) => r.need != null, mine: (r) => r.mine && r.need != null, held: (r) => r.held };
  for (const [key, keep] of Object.entries(filters)) {                                               // chaque filtre dit combien il montre
    await expect(sec.locator(`[data-vfilter="${key}"] .n`), key).toHaveText(String(count(keep)));
    await sec.locator(`[data-vfilter="${key}"]`).click();
    await expect(rows, key).toHaveCount(Math.min(100, count(keep)));
  }
  await expect(rows.first().locator(".tag.held").last()).toHaveText("Détenue");
  await sec.locator('[data-vfilter="all"]').click();
  await sec.locator(".value-more").click();
  await expect(rows).toHaveCount(200);
  for (const id of Object.keys(TABS)) {                                                              // une section à la fois
    await sec.locator(`[data-vsection="${id}"]`).click();
    await expect(sec.locator('[data-vfilter="all"] .n'), id).toHaveText(String(count((r) => r.section === id)));
  }
  await sec.locator('[data-vsection=""]').click();
  const need = sec.locator('th[data-col="need"]');
  await need.getByRole("button").click();                                                            // la moins exigeante d'abord, puis l'inverse
  await expect(need).toHaveAttribute("aria-sort", "ascending");
  const order = d.rows.filter((r) => r.need != null).map((r) => r.need).sort((a, b) => a - b), of = (key) => d.rows.find((r) => r.key === key).need;
  expect(of(await rows.first().getAttribute("data-key"))).toBe(order[0]);
  await need.getByRole("button").click();
  await expect(need).toHaveAttribute("aria-sort", "descending");
  expect(of(await rows.first().getAttribute("data-key"))).toBe(order[order.length - 1]);
  await sec.locator(".value-search").fill("petrole brent");                                          // sans accents, dans n'importe quel ordre
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("Pétrole Brent");
  await sec.locator(".value-search").fill("");
  await sec.locator('[data-vview="cards"]').click();                                                 // la vue choisie se retrouve
  await expect(sec.locator(".value")).toHaveCount(48);
  await page.reload();
  await expect(sec.locator(".value")).toHaveCount(48);
  await expect(sec.locator('[data-vview="cards"]')).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});

test("la même fiche pour une valeur de chaque section", async ({ page }) => {
  test.setTimeout(90_000);
  const errors = watchErrors(page), sec = page.locator("#page-values"), facts = page.locator("#detail-stats dt");
  await page.goto(BASE + "/#values");
  await expect(sec.locator("tbody tr").first()).toBeVisible();
  for (const [asked, key, name] of [["solana", "sol/usdt", "SOL"], ["couronne suédoise", "fx_sek", "USD/SEK"], ["cuivre", "cuivre", "Cuivre"],
    ["nikkei", "nikkei", "Nikkei 225"], ["toyota", "tm", "Toyota"], ["tlt", "tlt", "TLT"]]) {
    await sec.locator(".value-search").fill(asked);
    await sec.locator(`tbody tr[data-key="${key}"]`).click();
    await expect(page.locator("#detail-title"), asked).toContainText(name);
    for (const fact of ["Cours", "Règle du bot", "Somme minimale", "Où l'acheter", "Dans votre choix de sections", "Position fictive"]) {
      await expect(facts.filter({ hasText: new RegExp(`^${fact}$`) }), `${asked} : ${fact}`).toHaveCount(1);
    }
    await expect(page.locator("#detail-chart canvas").first(), asked).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#detail")).toBeHidden();
  }
  await sec.locator(".value-search").fill("exemple telecom");                                                // une action de la BRVM mène à sa page
  await sec.locator('tbody tr[data-key="brvm_snts"]').click();
  await expect(page).toHaveURL(/#brvm$/);
  expect(errors).toEqual([]);
});

test("graphiques : une valeur de chaque section, et celles que vous ajoutez", async ({ page }) => {
  const errors = watchErrors(page), card = (name) => page.locator("#chart-grid .chart-card", { has: page.locator("h2", { hasText: name }) });
  await page.goto(BASE + "/#charts");
  for (const name of ["Portefeuille fictif de vos sections", "Capital du bot", "Régime BTC", "EUR/USD", "Or", "S&P 500", "Apple"]) {
    await expect(card(name).first(), name).toBeVisible();
  }
  await expect(card("Apple").first().locator(".legend")).toContainText("Niveau d'achat");
  await expect(card("Apple").first().locator(".mini-reading")).toContainText("Clôture du");
  await page.locator("#charts-search").fill("nikkei");
  await page.locator("#charts-found .found-row").first().click();
  await expect(card("Nikkei 225")).toHaveCount(1);
  await page.reload();                                                                               // gardé sur cet appareil
  await expect(card("Nikkei 225")).toHaveCount(1);
  await expect(card("Nikkei 225").locator("canvas").first()).toBeVisible();
  await card("Nikkei 225").getByRole("button", { name: "Retirer ce graphique" }).click();
  await expect(card("Nikkei 225")).toHaveCount(0);
  await expect(page.locator("#detail")).toBeHidden();                                                // retirer n'ouvre pas la fiche
  expect(errors).toEqual([]);
});

test("actualités : chaque article dit de quelles valeurs il parle", async ({ page }) => {
  const errors = watchErrors(page), list = page.locator("#n-list li.news");
  await page.goto(BASE + "/#news");
  await expect(list.first()).toBeVisible();
  const n = await read(page, "/api/news"), press = (key) => page.locator(`[data-news="${key}"]`).click();
  for (const id of Object.keys(TABS)) {
    await press(id);
    await expect(list, id).toHaveCount(n.items.filter((i) => i.sections.includes(id)).length);
  }
  await press("economy");
  await expect(list).toHaveCount(n.items.filter((i) => !i.sections.length).length);
  await press("mine");
  await expect(list).toHaveCount(n.items.filter((i) => i.mine).length);
  await press("all");
  const oil = list.filter({ hasText: "Oil slips" });
  await expect(oil.locator(".news-tags .chip strong")).toHaveText(["Pétrole Brent", "Or"]);
  await oil.locator(".chip", { hasText: "Pétrole Brent" }).click();
  await expect(page.locator("#detail-title")).toContainText("Pétrole Brent");
  await page.keyboard.press("Escape");
  const { sections } = await read(page, "/api/overview");                                            // la meilleure et la pire de chaque section
  await expect(page.locator("#n-up .mover")).toHaveCount(sections.filter((s) => s.best).length);
  await expect(page.locator("#n-down .mover")).toHaveCount(sections.filter((s) => s.worst).length);
  expect(errors).toEqual([]);
});

test("positions : celles de vos sections, puis celles de l'essai du bot", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(BASE + "/#positions");
  const { trial } = await read(page, "/api/overview");
  await expect(page.locator("#sp-table tbody tr[data-key], #sp-table tbody tr.click")).toHaveCount(trial.positions.length);
  await expect(page.locator("#sp-sub")).toHaveText(`${trial.positions.length} dans 6 sections`);
  await expect(page.locator("#p-table tbody tr")).toHaveCount(6);
  await expect(page.locator('.tab[data-tab="positions"] .tab-badge')).toHaveText(String(trial.positions.length + 6));
  const other = trial.positions.find((p) => p.section !== "crypto");
  await page.locator("#sp-table tbody tr", { hasText: other.name }).first().click();
  await expect(page.locator("#detail-title")).toContainText(other.name);
  await expect(page.locator("#detail-stats")).toContainText("Achat fictif le");
  expect(errors).toEqual([]);
});

test("téléphone : trois colonnes, l'avis de la règle sous le nom, rien ne déborde", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(BASE + "/#values");
  const sec = page.locator("#page-values"), first = sec.locator("tbody tr").first();
  await expect(sec.locator("thead th:visible")).toHaveText(["Valeur", "Cours", "1 séance"]);
  await expect(first.locator(".phone-only .tag").first()).toBeVisible();
  await expect(first.locator("td:visible")).toHaveCount(3);
  for (const tab of ["dash", "values", "sections", ...Object.values(TABS), "positions", "charts", "news"]) {
    await page.goto(`${BASE}/#${tab}`);
    await expect(page.locator(`#page-${tab}`)).toBeVisible();
    await page.waitForTimeout(300);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), tab).toBeLessThanOrEqual(0);
  }
  expect(errors).toEqual([]);
});

test.describe("appareil au Kenya", () => {
  test.use({ locale: "en-KE", timezoneId: "Africa/Nairobi" });

  test("les pages des valeurs en anglais, sans un mot de français", async ({ page }) => {
    test.setTimeout(90_000);
    const errors = watchErrors(page);
    for (const tab of ["dash", "values", ...Object.values(TABS), "positions", "charts", "news"]) {
      await page.goto(`${BASE}/#${tab}`);
      await expect(page.locator(`#page-${tab}`)).toBeVisible();
      await expect.poll(async () => (await words(page, "#page-" + tab)).length, { message: tab }).toBeGreaterThan(20);
      await page.waitForTimeout(900);                                                                // les chiffres, puis leur traduction
      expect((await words(page, "#page-" + tab)).filter((x) => FRENCH.test(x)), tab).toEqual([]);
    }
    await page.goto(BASE + "/#values");
    await page.locator("#page-values .value-search").fill("gold");                                   // les noms aussi se cherchent en anglais
    await expect(page.locator('#page-values tbody tr[data-key="or"]')).toContainText("Gold");
    await page.locator('#page-values tbody tr[data-key="or"]').click();
    await expect(page.locator("#detail-stats dt").filter({ hasText: "Where to buy it" })).toHaveCount(1);
    expect((await words(page, "#detail-stats")).filter((x) => FRENCH.test(x))).toEqual([]);
    expect(await shown(page.locator("#detail-title"))).toContain("Gold");
    expect(errors).toEqual([]);
  });
});

test("rien n'est encore lu : c'est dit partout, jamais remplacé par des zéros", async ({ page }) => {
  const errors = watchErrors(page), nothing = { followed: 0, usable: 0, rising: 0, falling: 0, near_count: 0, signals: [], near: [], best: null, worst: null, least: null, entry: null, day: null, open: false };
  await page.route(/\/api\/(overview|values)/, async (route) => {
    const response = await route.fetch(), o = await response.json();
    await route.fulfill({ response, json: { ...o, day: null, count: 0, rows: [], missing: [], stake: [], sections: o.sections.map((s) => ({ ...s, ...nothing })) } });
  });
  await page.goto(BASE + "/#dash");
  await expect(page.locator("#d-all-sub")).toHaveText("pas encore lues");
  await expect(page.locator("#d-six .six-count")).toHaveText(Array(6).fill("pas encore lues"));
  await expect(page.locator("#d-six .six-signal")).toHaveText(Array(6).fill("Première lecture dans le quart d'heure"));
  await expect(page.locator("#d-thoughts li")).toHaveText(Array(6).fill(/Pas encore de lecture\.$/));
  for (const id of ["#d-up", "#d-signals"]) {
    await expect(page.locator(id)).toHaveText("—");
    await expect(page.locator(id + "-sub")).toHaveText("pas encore lues");
  }
  await expect(page.locator("#a-buys")).not.toContainText("Rien à moins de 3 %");
  for (const tab of ["values", ...Object.values(TABS)]) {
    await page.goto(BASE + "/#" + tab);
    const sec = page.locator("#page-" + tab);
    await expect(sec.locator(".market-sub"), tab).toHaveText("pas encore lues");
    await expect(sec.locator('[data-kpi="followed"] strong'), tab).toHaveText("—");
    await expect(sec.locator('[data-kpi="rising"] strong'), tab).toHaveText("—");
    await expect(sec, tab).toContainText("Pas encore de lecture : la première se fait dans le quart d'heure, bot en marche.");
  }
  expect(errors).toEqual([]);
});

// Les textes d'une page, sans les noms propres (jamais traduits) ni les mots des articles eux-mêmes.
const words = (page, selector) => page.evaluate((root) => {
  const it = document.createTreeWalker(document.querySelector(root), NodeFilter.SHOW_TEXT), out = [];
  for (let n = it.nextNode(); n; n = it.nextNode()) {
    const text = n.nodeValue.trim(), near = n.parentElement;
    if (text && !near.closest("[translate='no'], [hidden], .t-title, .news-title, .news-sum, .news-tags .tag")) out.push(text);
  }
  return out;
}, selector);
