// La fenêtre de Rachelle, ouverte sur une conversation neuve : le serveur garde
// une demi-heure les réponses de ses agents, et les tests partagent le même.
export async function openRachelle(page) {
  await page.request.post("http://127.0.0.1:8799/api/assistant/talk", { headers: { "X-TrendGuard": "1" }, data: { action: "forget" } });
  await page.locator("#chat-fab").click();
}
