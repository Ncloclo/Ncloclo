// Tests dans deux navigateurs : Chromium (celui de Playwright) et Google
// Chrome (celui installé : les machines Ubuntu de GitHub l'ont d'origine).
// Chaque test passe dans les deux : la page d'animation (page d'exemple de
// tests/web/build_sample.py) et le panneau de contrôle en démonstration,
// sans réseau. Sur un PC sans le Chromium de Playwright : --project chrome.
import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

const ROOT = fileURLToPath(new URL("../..", import.meta.url));

export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.js",
  timeout: 30_000,
  expect: { timeout: 10_000 },                    // un PC chargé dessine une page en plus de cinq secondes
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  // Un appareil en Côte d'Ivoire, comme celui de l'utilisateur : le panneau
  // reconnaît le pays et la langue de l'appareil (geo.js), et la machine de
  // GitHub est réglée en anglais, fuseau UTC. Les tests de langue changent
  // de pays eux-mêmes (langues.spec.js).
  use: { viewport: { width: 1280, height: 900 }, locale: "fr-CI", timezoneId: "Africa/Abidjan" },
  projects: [
    { name: "chromium", use: { browserName: "chromium" } },
    { name: "chrome", use: { browserName: "chromium", channel: "chrome" } },
  ],
  webServer: {
    command: "python trendguard_bot.py panel --demo --port 8799 --no-open",
    cwd: ROOT,
    url: "http://127.0.0.1:8799/api/health",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
