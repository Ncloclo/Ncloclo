// Page « Atelier » du panneau (pages/atelier.js), en démonstration : la page
// s'ouvre depuis le menu et depuis la barre de Réglages, dit que l'Atelier
// est indisponible en démonstration et garde l'éditeur fermé. La carte « Ce
// que le bot étudie » (etudes.js), cachée en démonstration, montre les études
// des vrais agents (exemple_etude.py, écrit par build_sample.py) ; tout ce
// qu'ils peuvent écrire a son anglais.
import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { overflowing } from "./debord.js";

const BASE = "http://127.0.0.1:8799";
const SAMPLE = JSON.parse(readFileSync(new URL("./.out/etude.json", import.meta.url), "utf8"));
const VIDEO = SAMPLE.vue.items[0];
// Des mots français, accents compris : ce qui ne doit pas rester en anglais.
const FRENCH = /[àâçéèêëîïôûùœ]|\b(?:le|la|les|des|du|une?|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre|vos|aux|cette|ces|qui|elle|ou|par|chaque|aucune?|depuis|selon|jours?|contre|fois|vente|achat|moyenne|cassure|baisse|hausse|marge)\b/i;

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => { try { localStorage.setItem("tg:wait", "0"); } catch { /* bloqué */ } });
});

// Un PC avec sa bibliothèque et ses agents : la réponse du serveur, complétée.
async function atelier(page, studies) {
  const state = { studies, posted: [] };
  await page.route("**/api/atelier", async (route) => {
    const res = await route.fetch(), json = await res.json();
    json.library = {
      tools: { pdf: true, ocr: true, vision: false, whisper: true, ffmpeg: true },
      summary: { count: 2, yours: 2, bytes: 25_000_000, passages: 40 }, kinds: { video: "vidéo", lecon: "leçon" }, learnt: [],
      items: [{ id: VIDEO.id, name: VIDEO.name, kind: "video", status: "lu", size: 25_000_000, added: "2026-12-22T09:00:00+00:00", passages: 39 },
        { id: "0f0f0f0f0f0f", name: "Une leçon", kind: "lecon", status: "lu", size: 120, added: "2026-12-22T09:00:00+00:00", passages: 1 }],
    };
    json.studies = state.studies;
    await route.fulfill({ response: res, json });
  });
  await page.route("**/api/atelier/etudier", async (route) => {
    const body = route.request().postDataJSON();
    state.posted.push(body);
    if (body.id) state.studies = { ...state.studies, busy: body.id };
    await route.fulfill({ json: { ok: true, message: body.tout ? "Toute la bibliothèque est en file." : "Étude lancée." } });
  });
  return state;
}
const openAll = (page) => page.evaluate(() => document.querySelectorAll("#at-studies details").forEach((d) => { d.open = true; }));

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
  const notes = page.locator("#page-atelier .at-notes li");
  await expect(notes).toHaveCount(9);
  await expect(notes.nth(5)).toContainText("Entraînement");
  await expect(notes.nth(7)).toContainText("aucune vidéo n'est téléchargée");
  await expect(notes.last()).toContainText("TG_ATELIER_ETUDE=false");
  await expect(page.locator("#at-learn")).toBeHidden();                    // l'École (ecole.spec.js) : pas en démonstration
  await expect(page.locator("#at-lib")).toBeHidden();                      // vos contenus : pas en démonstration
  await expect(page.locator("#cs-card")).toBeHidden();                     // conseiller : pas en démonstration
  await expect(page.locator("#at-studies")).toBeHidden();                  // agents d'étude : pas en démonstration
  await expect(page.locator(".tab[data-tab='atelier']")).toHaveAttribute("aria-current", "page");
  expect(errors).toEqual([]);
});

test("atelier : une étude montre ses agents, ses preuves, ses résultats et ses idées", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await atelier(page, SAMPLE.vue);
  await page.goto(BASE + "/#atelier");
  const card = page.locator("#at-studies"), one = card.locator(".vs-one").first();
  await expect(card.locator(".vs-one")).toHaveCount(SAMPLE.vue.items.length);
  await expect(one.locator(".at-item-top")).toContainText("🎬 " + VIDEO.name);
  await expect(one.locator(".at-item-top")).toContainText("une idée à étudier");
  await expect(one.locator(".vs-steps li")).toHaveCount(13);               // les treize agents, repliés une fois fini
  await expect(one.locator(".vs-steps")).toBeHidden();
  await one.getByText("Le parcours des agents").click();
  await expect(one.locator(".vs-steps")).toBeVisible();
  // Les règles, leur preuve et l'avis du contradicteur.
  const buy = one.locator(".vs-rules").first(), sell = one.locator(".vs-rules").nth(1);
  await expect(buy.locator(".vs-proof").first()).toHaveAttribute("translate", "no");   // la citation reste telle quelle
  await expect(buy).toContainText("clôture au-dessus du plus haut des 20 jours précédents");
  await expect(buy).toContainText("confirmée par le contradicteur");
  await expect(buy).toContainText("Condition que la source ajoute, non testée :");
  await expect(sell).toContainText("contestée par le contradicteur");       // lue par motifs : gardée, l'objection à côté
  await expect(sell).toContainText("le passage ne dit pas cette règle");
  await expect(sell).toContainText("dite à 2 endroits");                    // le stop : dit, et montré à l'écran
  // La fiche, et ce que la liste fermée ne teste pas.
  await expect(one.locator(".vs-sheet li")).toHaveCount(8);
  await expect(one.locator(".vs-sheet li").first()).toContainText("Quand acheter");
  await expect(one.locator(".vs-outside .tag")).toHaveText(["zones d'offre et de demande", "volume"]);
  // La stratégie entière, puis chaque idée greffée.
  const whole = one.locator(".vs-table").first(), grafts = one.locator(".vs-table").nth(1);
  await expect(whole.locator("thead th")).toHaveText(["Période", "Telle quelle", "Avec le régime du bot", "TrendGuard", "BTC conservé"]);
  await expect(whole.locator("tbody tr")).toHaveCount(5);                   // 3 périodes, puis 2 avec des frais doublés
  await expect(whole.locator("tbody tr").first().locator("td").last()).not.toContainText("trades");   // BTC conservé : aucun trade
  const unseen = whole.locator("tbody tr").nth(2);                         // moins d'un an : le total, ni Calmar ni rythme annuel
  await expect(unseen.locator("td").nth(3)).toContainText("% sur la période");
  await expect(unseen).not.toContainText("Calmar");
  await expect(unseen).not.toContainText("par an");
  await expect(one.locator(".vs-flags li", { hasText: "au moins 30 trades par période" }).first()).toBeVisible();
  await expect(grafts.locator("tbody tr")).toHaveCount(1 + VIDEO.greffes.essais.length);
  await expect(grafts.locator("tbody tr").first()).toContainText("Règle du bot");
  const best = grafts.locator("tbody tr").nth(1);                          // la meilleure idée d'abord, ses huit épreuves
  await best.getByText("Épreuves réussies : 8 sur 8").click();
  await expect(best.locator(".vs-rules li")).toHaveCount(8);
  await expect(best.locator(".vs-rules li").last()).toContainText("Hasard");
  await expect(one.locator(".vs-verdict").last()).toContainText("Ce n'est pas une garantie de gain");
  const dropped = one.locator("details", { hasText: "Règles écartées (2)" }).last();   // une inventée, une prêtée à d'autres
  await dropped.locator("summary").click();
  await expect(dropped.locator("li")).toHaveCount(2);
  await expect(dropped.locator("li").last()).toContainText("l'auteur raconte ce que font d'autres, sans la reprendre");
  await expect(dropped.locator("li").last().locator(".vs-proof")).toHaveAttribute("translate", "no");
  for (const title of ["Images lues (", "Idées dites aussi par d'autres sources ("]) await expect(one.getByText(title)).toBeVisible();
  await expect(card.locator(".vs-one", { hasText: "Risotto" })).toContainText("hors sujet");
  await expect(card.locator(".vs-one", { hasText: "alertes.mp3" }).locator(".alert-list li").first()).toContainText("Promesse de gain");
  expect(errors).toEqual([]);
});

test("atelier : la file, la mémoire des idées, le suivi et les boutons", async ({ page }) => {
  const state = await atelier(page, SAMPLE.vue);
  await page.goto(BASE + "/#atelier");
  const head = page.locator("#at-studies .vs-overview"), lib = page.locator("#page-atelier .at-list");
  await expect(head).toContainText("Étude automatique : 2 fichier(s) à regarder, un à la fois. En pause : le PC est sur batterie.");
  await expect(head).toContainText(`${SAMPLE.vue.ideas.count} idée(s) de vos sources essayée(s) sur la règle du bot`);
  await expect(head.locator(".vs-rules > li", { hasText: "Depuis le 23/11/2026" })).toHaveCount(3);
  await expect(head).toContainText("trop tôt pour juger");
  await head.getByText("Les idées les plus proches de l'exigence").click();
  await expect(head.getByText("achat aussi quand : moyenne 50 jours au-dessus de la moyenne 200 jours")).toBeVisible();
  await expect(lib.locator(".at-item").nth(1).getByRole("button", { name: "Étudier" })).toHaveCount(0);   // une leçon : non
  await page.getByRole("button", { name: "Étudier toute la bibliothèque" }).click();
  await expect(page.locator(".toast", { hasText: "Toute la bibliothèque" })).toBeVisible();
  await lib.locator(".at-item").first().getByRole("button", { name: "Étudier" }).click();
  await expect(page.locator(".toast", { hasText: "Étude lancée" })).toBeVisible();
  await expect(lib.locator(".at-item").first().getByRole("button", { name: "Étude en cours…" })).toBeDisabled();
  expect(state.posted).toEqual([{ tout: true }, { id: VIDEO.id }]);
  await expect(head.getByText("achat aussi quand : moyenne 50 jours au-dessus de la moyenne 200 jours")).toBeVisible();   // volet gardé ouvert
});

test("atelier : un rapport de la première version, et un téléphone", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const old = { ...VIDEO, steps: VIDEO.steps.filter((s) => !["aiguilleur", "lecteur", "contradicteur", "ameliorateur", "statisticien", "professeur"].includes(s.id)) };
  ["version", "greffes", "fiche", "hors_liste", "liens", "sujet", "couverture", "a_completer"].forEach((k) => delete old[k]);
  await atelier(page, { ...SAMPLE.vue, items: [old, VIDEO], follow: [], auto: { on: false, why: "", waiting: 0 }, ideas: { ...SAMPLE.vue.ideas, count: 0, best: [] } });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(BASE + "/#atelier");
  await expect(page.locator("#at-studies .vs-one")).toHaveCount(2);
  await expect(page.locator("#at-studies .vs-one").first().locator(".vs-steps li")).toHaveCount(7);
  await expect(page.locator("#at-studies .vs-one").first().locator(".vs-verdict")).toHaveCount(1);
  await expect(page.locator("#at-studies .vs-overview")).toHaveText("Étude automatique arrêtée (TG_ATELIER_ETUDE=false dans .env).");
  await openAll(page);
  expect(await overflowing(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("atelier : tout ce que les agents écrivent a son anglais", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("tg:langue", "en"));
  await atelier(page, SAMPLE.vue);
  await page.goto(BASE + "/#atelier");
  await expect(page.locator("#at-studies h2")).toHaveText("What the bot studies");
  await expect(page.locator("#at-studies .vs-one")).toHaveCount(SAMPLE.vue.items.length);
  const out = await page.evaluate(async (texts) => {
    const { t } = await import("/js/i18n.js");
    return texts.map((x) => [x, t(x)]);
  }, SAMPLE.textes);
  expect(out.length).toBeGreaterThan(250);
  expect(out.filter(([, en]) => FRENCH.test(en.replace(/"[^"]*"/g, ""))).map(([fr]) => fr)).toEqual([]);
  await openAll(page);
  const shown = await page.evaluate(() => {
    const it = document.createTreeWalker(document.querySelector("#at-studies"), NodeFilter.SHOW_TEXT), found = [];
    for (let n = it.nextNode(); n; n = it.nextNode()) if (!n.parentElement.closest("[translate='no']")) found.push(n.nodeValue.trim());
    return found.filter(Boolean);
  });
  expect(shown.length).toBeGreaterThan(300);
  // Une remarque libre du modèle local reste entière (l'appareil la traduit) :
  // jamais une phrase dont seul un mot serait en anglais.
  const free = SAMPLE.vue.items.flatMap((s) => s.remarques || []);
  expect(free.length).toBeGreaterThan(0);
  expect(shown).toEqual(expect.arrayContaining(free));
  expect(shown.filter((x) => FRENCH.test(x) && !free.includes(x))).toEqual([]);
});
