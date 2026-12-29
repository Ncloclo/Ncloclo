// L'École du bot dans l'Atelier (js/ecole.js, js/contenus.js) : le bulletin des
// huit matières, le parcours de chacun de vos contenus entre les cinq agents,
// votre mot sur ce qu'il est, et ce que le bot a appris seul, à part. L'état
// vient du vrai apprenti sur un web simulé (exemple_ecole.py, écrit par
// build_sample.py) ; tout ce que l'École peut écrire a son anglais.
import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { overflowing } from "./debord.js";

const BASE = "http://127.0.0.1:8799";
const SAMPLE = JSON.parse(readFileSync(new URL("./.out/ecole.json", import.meta.url), "utf8"));
const VIEW = SAMPLE.vue, SCHOOL = VIEW.learning.cursus;
const named = (name) => VIEW.library.items.find((e) => e.name === name);
// Des mots français, accents compris : ce qui ne doit pas rester en anglais.
const FRENCH = /[àâçéèêëîïôûùœ]|\b(?:le|la|les|des|du|une?|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre|vos|aux|cette|ces|qui|elle|ou|par|chaque|aucune?|depuis|selon|jours?|contre|fois|vente|achat|cours|sujet|contenu|matière|rien)\b/i;
const outside = (text) => text.replace(/"[^"]*"|“[^”]*”/g, "");      // hors des citations et des noms

async function open(page, { lang = "fr", view = VIEW } = {}) {
  const state = { view, posted: [] };
  await page.addInitScript((l) => { try { localStorage.setItem("tg:wait", "0"); localStorage.setItem("tg:langue", l); } catch { /* bloqué */ } }, lang);
  await page.route("**/api/atelier", async (route) => {
    const res = await route.fetch(), json = await res.json();
    await route.fulfill({ response: res, json: { ...json, ...state.view, editor: json.editor } });
  });
  await page.route("**/api/atelier/text?*", (route) => route.fulfill({ json: { text: "Le texte retenu.", chars: 16, truncated: false } }));
  for (const path of ["nature", "cycle", "entrainement"]) {
    await page.route(`**/api/atelier/${path}`, async (route) => {
      state.posted.push([path, route.request().postDataJSON()]);
      await route.fulfill({ json: { ok: true, message: "C'est noté : le bot en tient compte dès son prochain cycle." } });
    });
  }
  await page.goto(BASE + "/#atelier");
  await expect(page.locator("#at-learn .ec-bulletin tbody tr").first()).toBeVisible();
  return state;
}

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });   // une lecture encore en route

test("école : le bulletin des huit matières, les examens et le journal", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const state = await open(page), card = page.locator("#at-learn"), table = card.locator(".vs-table").first();
  await expect(card.locator("h2")).toHaveText("L'École du bot");
  await expect(card.locator(".ec-pace")).toHaveText("Rythme du moment : sans arrêt : personne ne se sert du PC");
  await expect(table.locator("tbody tr td:first-child")).toHaveText(["Trading", "Finance", "Cryptos", "Devises", "Matières premières", "Indices", "Actions", "Obligations"]);
  const [first, second] = [table.locator("tbody tr").nth(0), table.locator("tbody tr").nth(1)], trading = SCHOOL.matters[0];
  await expect(first.locator("td").nth(1)).toHaveText(`${trading.studied} / ${trading.total}`);
  await expect(first.locator("td").nth(2)).toContainText("Licence");                      // presque tout étudié, 70 % réussis
  await expect(second.locator("td").nth(2)).toHaveText("pas encore");
  await expect(first.locator("td").nth(3)).toContainText(`${trading.bot[0]} / ${trading.bot[1]}`);
  await expect(first.locator("td").nth(3)).toContainText(`${Math.round((100 * trading.bot[0]) / trading.bot[1])} %`);
  await expect(card).toContainText("Répondre au hasard donne une bonne réponse sur quatre");
  await card.getByText("Les cours, niveau par niveau").click();
  await expect(card.locator(".vs-table").nth(1).locator("thead th")).toHaveText(["Matière", "Licence", "Master", "Doctorat", "Approfondissements"]);
  await expect(card.locator(".ec-figures")).toContainText(`Le bot a étudié ${SCHOOL.studied} sujet(s) sur ${SCHOOL.total}, dont ${SCHOOL.added} qu'il a découverts lui-même.`);
  await expect(card.locator(".ec-figures")).toContainText(`Prochain cours : ${SCHOOL.next}`);
  await card.getByText("Ce qu'il vient de faire").click();
  await expect(card.locator(".ec-log li")).toHaveCount(VIEW.learning.log.length);
  await card.getByRole("button", { name: "Apprendre maintenant" }).click();
  await expect(page.locator(".toast", { hasText: "C'est noté" })).toBeVisible();
  await expect(card.locator(".ec-log li").first()).toBeVisible();                         // volet gardé ouvert
  expect(state.posted).toEqual([["cycle", {}]]);
  expect(errors).toEqual([]);
});

test("école : chaque contenu a son parcours, et votre mot passe d'abord", async ({ page }) => {
  const state = await open(page), lib = page.locator("#at-lib"), rsi = named("Le RSI expliqué");
  const own = lib.locator("> .at-list > .at-item"), one = own.filter({ hasText: rsi.name });
  await expect(own).toHaveCount(VIEW.library.items.length);
  await expect(lib.locator(".at-sum")).toContainText(`${VIEW.library.items.length} contenu(s) de vous, ${VIEW.library.summary.count - VIEW.library.items.length} appris par le bot`);
  // Trier par nature.
  await expect(lib.locator(".at-filters button").first()).toHaveText(`Tous${VIEW.library.items.length}`);
  await lib.locator(".at-filters button", { hasText: "Consignes de construction" }).click();
  await expect(own).toHaveCount(3);
  await expect(own.getByRole("button", { name: "Étudier" })).toHaveCount(0);              // des consignes ne sont pas une stratégie
  await expect(lib.locator(".at-filters button[aria-pressed='true']")).toContainText("Consignes de construction");
  await lib.locator(".at-filters button", { hasText: "Tous" }).click();
  // Les cinq agents, et la preuve de chaque avis.
  await one.getByText("Son parcours").click();
  const steps = one.locator(".ec-route > .vs-steps > li, .ec-route > li");
  await expect(steps).toHaveCount(5);
  await expect(steps.nth(0)).toContainText("d'après ses signes");
  await expect(steps.nth(1)).toContainText("compris par le modèle local");
  await expect(steps.nth(2)).toContainText("2 affirmation(s) confirmée(s), 1 contredite(s), 1 sans source");
  await expect(steps.nth(4)).toContainText("Une source dit le contraire d'une de ses affirmations");
  await steps.nth(2).getByText("Les preuves").click();
  const denied = steps.nth(2).locator("li", { hasText: "contredite" });
  await expect(denied.locator("p").last()).toHaveText("« Dans une forte tendance, le RSI donne souvent un signal trompeur, jamais fiable à lui seul. »");
  await expect(denied.locator("p").last()).toHaveAttribute("translate", "no");
  await expect(denied.locator("a")).toHaveAttribute("href", /^https:\/\/fr\.wikipedia\.org\//);
  // Dire soi-même ce que c'est.
  await steps.nth(0).locator("select").selectOption({ label: "technique de trading" });
  await expect(page.locator(".toast", { hasText: "C'est noté" })).toBeVisible();
  expect(state.posted).toEqual([["nature", { id: rsi.id, nature: "technique" }]]);
  const routes = structuredClone(VIEW.routes);
  Object.assign(routes[rsi.id], { nature: "technique", by: "vous", advice: { code: "etude_a_venir" } });
  state.view = { ...VIEW, routes };
  await page.reload();
  await one.getByText("Son parcours").click();
  await expect(steps.nth(0).locator("select")).toHaveValue("technique");
  await expect(steps.nth(0)).toContainText("c'est votre choix");
  await expect(steps.nth(4)).toContainText("Les treize agents l'étudieront");
});

test("école : les conseils des autres natures, et ce que le bot a appris seul", async ({ page }) => {
  await open(page);
  const lib = page.locator("#at-lib"), own = lib.locator("> .at-list > .at-item");
  for (const [name, said] of [["PROMPT ÉTAPE 11 _ RISK ENGINE", "docs/MOTEUR_RISQUE.md"], ["PROMPT ÉTAPE 71 _ RISQUE", "voyez le Conseiller"],
    ["Dépêche du lundi", "Une actualité vieillit vite"], ["cours.csv", "Rachelle peut y chercher un chiffre"], ["Risotto", "Sans rapport avec la finance"],
    ["Le krach de 1929", "le bot rate encore des questions"], ["Une note toute neuve", "Le bot dira ce que c'est"]]) {
    const one = own.filter({ hasText: name });
    await one.getByText("Son parcours").click();
    await expect(one.locator(".ec-route")).toContainText(said);
  }
  await expect(own.filter({ hasText: "Quelle est la distance du stop" }).getByText("Son parcours")).toHaveCount(0);   // une leçon : apprise telle quelle
  await expect(lib.locator(".at-learnt .at-item").first()).toBeHidden();
  await lib.getByText("Ce que le bot a appris seul").click();
  await expect(lib.locator(".at-learnt .at-item")).toHaveCount(VIEW.library.learnt.length);
  await expect(lib.locator(".at-learnt").getByRole("button", { name: "Étudier" })).toHaveCount(0);
  await lib.locator(".at-learnt .at-item").first().getByText("Voir le texte retenu").click();
  await expect(lib.locator(".at-learnt pre")).toHaveText("Le texte retenu.");
});

test("entraînement : ce que le bot apprend, ses notes avec et sans la couche, et l'origine à portée de clic", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const state = await open(page), card = page.locator("#at-train"), T = VIEW.learning.training, run = T.runs.at(-1);
  await expect(card.locator("h2")).toHaveText("L'entraînement du bot");
  await expect(card.locator(".en-net")).toContainText(`encore ${T.library.left} à lire`);
  await expect(card.locator(".en-net")).toContainText(`${T.exercises} question(s)`);
  await expect(card.locator(".en-layer")).toContainText("en service : elle fait mieux que le réseau seul");
  const rows = card.locator("tbody tr");
  await expect(rows.locator("td:first-child")).toHaveText(["Questions de débutant", "Questions des cours", "Phrases d'examen"]);
  await expect(rows.nth(1).locator("td").nth(1)).toHaveText(`${run.before.course[0]} / ${run.before.course[1]}`);
  await expect(rows.nth(1).locator("td").nth(2)).toHaveText(`${run.after.course[0]} / ${run.after.course[1]}`);
  await expect(card.locator(".en-last")).toContainText(run.exercises ? "ils ont servi" : "cette couche s'en passe");
  await expect(card.locator(".en-last")).toContainText(`sur ${run.used} questions`);
  await card.getByText("Les entraînements précédents").click();
  await expect(card.locator("li")).toHaveCount(T.runs.length);
  await expect(card.getByRole("button")).toHaveText(["Revenir à l'origine"]);
  await card.getByRole("button", { name: "Revenir à l'origine" }).click();
  await expect(page.locator(".toast", { hasText: "C'est noté" })).toBeVisible();
  expect(state.posted).toEqual([["entrainement", { action: "origine" }]]);
  // Mise de côté ; puis, sans le réseau : l'installer, le voir arriver, ou lire pourquoi il n'est pas venu.
  const show = async (changed) => {
    state.view = { ...VIEW, learning: { ...VIEW.learning, training: { ...T, ...changed } } };
    await page.reload();
    await expect(card.locator(".en-layer")).toContainText("Couche entraînée");
  };
  await show({ off: true, in_use: false });
  await expect(card.locator(".en-layer")).toContainText("mise de côté");
  await expect(card.getByRole("button")).toHaveText(["Reprendre la couche entraînée"]);
  // Les outils sont dits présents : l'état de démonstration, lui, dit ce qui manque sur la machine qui passe les essais.
  const absent = { missing: "réseau à installer", tools: "", in_use: false, runs: [], library: { read: 0, left: 0 } };
  await show({ ...absent, failed: "réseau injoignable" });
  await expect(card.locator(".en-net")).toContainText("le bot cherche par les mots seulement");
  await expect(card.locator(".en-net")).toContainText("Le téléchargement a échoué (réseau injoignable)");
  await expect(card.locator("table")).toHaveCount(0);
  await card.getByRole("button", { name: "Installer (346 Mo)" }).click();
  await expect.poll(() => state.posted.at(-1)).toEqual(["entrainement", { action: "installer" }]);
  await show({ ...absent, installing: "43 %" });
  await expect(card.locator(".en-net")).toHaveText("Téléchargement du réseau : 43 %");
  await expect(card.getByRole("button")).toHaveCount(0);
  await show({ ...absent, tools: "onnxruntime" });
  await expect(card.locator(".en-net")).toContainText("Outils à installer d'abord sur ce PC : onnxruntime");
  await expect(card.getByRole("button")).toHaveCount(0);
  state.view = { ...VIEW, learning: { ...VIEW.learning, training: null } };                  // arrêté dans .env : pas de carte vide
  await page.reload();
  await expect(page.locator("#at-learn .ec-bulletin tbody tr").first()).toBeVisible();
  await expect(card).toBeHidden();
  expect(errors).toEqual([]);
});

test("école : sur un téléphone, rien ne déborde", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  await page.evaluate(() => document.querySelectorAll("#at-learn details, #at-train details, #at-lib details").forEach((d) => { d.open = true; }));
  await expect(page.locator("#at-lib .at-learnt .at-item").first()).toBeVisible();
  expect(await overflowing(page)).toEqual([]);
});

test("école : tout ce qu'elle écrit a son anglais", async ({ page }) => {
  await open(page, { lang: "en" });
  await expect(page.locator("#at-learn h2")).toHaveText("The bot's School");
  const said = await page.evaluate(async (texts) => {
    const { t } = await import("/js/i18n.js"), { ADVICE, NATURES } = await import("/js/ecole.js");
    return [...texts, ...Object.values(NATURES), ...Object.values(ADVICE).map((a) => a[2])].map((x) => [x, t(x)]);
  }, SAMPLE.textes);
  expect(said.length).toBeGreaterThan(90);
  expect(said.filter(([, en]) => FRENCH.test(outside(en)))).toEqual([]);
  await page.evaluate(() => document.querySelectorAll("#at-learn details, #at-train details, #at-lib details").forEach((d) => { d.open = true; }));
  await expect(page.locator("#at-lib pre").first()).toBeVisible();
  const shown = await page.evaluate(() => {                                               // la page entière, sauf vos mots et le code
    const it = document.createTreeWalker(document.querySelector("#page-atelier"), NodeFilter.SHOW_TEXT), found = [];
    for (let n = it.nextNode(); n; n = it.nextNode()) if (!n.parentElement.closest("[translate='no'], pre")) found.push(n.nodeValue.trim());
    return found.filter(Boolean);
  });
  expect(shown.length).toBeGreaterThan(400);
  const free = VIEW.studies.items.flatMap((s) => s.remarques || []);                      // mots libres du modèle local : l'appareil les traduit
  expect([...new Set(shown.filter((x) => FRENCH.test(outside(x)) && !free.includes(x)))]).toEqual([]);
});
