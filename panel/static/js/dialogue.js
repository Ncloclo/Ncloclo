// Panneau TrendGuard : la conversation continue avec le modèle local de ce PC
// (panel/dialogue.py). Un interrupteur au-dessus du chat la met en marche ; la
// réponse écrite de Rachelle, exacte, reste dépliée tant que le modèle lit,
// puis ses phrases s'affichent une à une, déjà vérifiées par le serveur. On
// peut l'arrêter, lui répondre, et retrouver l'échange en revenant.

import { $, api, el, nf, prefs, sleep } from "./core.js";

const FINAL = new Set(["fini", "arrete", "echec"]);
const WARM_EVERY = 30_000;                               // préparer le modèle : une fois au plus par demi-minute
const TALK = { info: null, warmed: 0, watching: false };
// Ce que fait le modèle, dans la barre du chat.
const BAR = {
  pret: "prêt", endormi: "au repos : il se charge quand vous écrivez", ferme: "fermé : il s'ouvre quand vous écrivez",
  arrete: "Ollama est fermé : ouvrez-le depuis le menu Démarrer", ouverture: "Ollama s'ouvre…",
  chargement: "le modèle se charge…", lecture: "il lit…", attente: "il termine autre chose…", ecriture: "il écrit…",
};
// … et sous un message, en attendant ses premiers mots.
const WAITING = {
  attente: "Votre message attend son tour…", ouverture: "Ollama s'ouvre…",
  chargement: "Le modèle se charge dans la mémoire du PC : 40 secondes environ…", lecture: "Le modèle lit votre message…",
  ecriture: "Le modèle écrit…",
};

const bar = el("div", "chat-local");
bar.hidden = true;
const sw = el("input");
sw.type = "checkbox";
sw.setAttribute("role", "switch");
sw.id = "chat-local-on";
const track = el("span", "track");
track.append(el("i"));
const label = el("label", "switch");
label.title = "Parler avec le modèle de votre PC : rien ne sort d'ici, il peut se tromper";
label.append(sw, track, el("b", "", "Modèle local"));
const state = el("span", "chat-local-state");
bar.append(label, state);
$("#chat-log").before(bar);

/** Parle-t-on au modèle local en ce moment ? */
export const talking = () => Boolean(TALK.info && sw.checked);

function show(info) {
  if (!info) return;
  TALK.info = { ...TALK.info, ...info };
  const { state: code, speed, free } = TALK.info;
  const parts = [el("span", "", sw.checked ? BAR[code] || BAR.pret : "éteint")];
  if (sw.checked && code === "pret" && speed) parts.push(el("span", "", `${nf(1).format(speed)} mots par seconde`));
  if (sw.checked && free != null && free < 0.7) parts.push(el("span", "warn", "mémoire du PC presque pleine : fermez des programmes"));
  state.replaceChildren(...parts);
}

/** L'accueil du chat dit s'il y a un modèle à qui parler, et ce qu'il fait. */
export function setTalk(info) {
  TALK.info = info || null;
  bar.hidden = !info;
  if (!info) return;
  sw.checked = prefs.get("modele-local", info.auto ? "1" : "0") === "1";
  show(info);
}
sw.addEventListener("change", () => {
  prefs.set("modele-local", sw.checked ? "1" : "0");
  show({});
});

async function watch() {                                 // jusqu'à ce que le modèle soit prêt
  if (TALK.watching) return;
  TALK.watching = true;
  try {
    for (let i = 0; i < 90; i += 1) {
      const info = await api("/api/assistant/talk");
      show(info);
      if (["pret", "arrete"].includes(info.state)) return;
      await sleep(2000);
    }
  } catch { /* le panneau redémarre : le prochain message le dira */ } finally { TALK.watching = false; }
}

/** Première lettre tapée : Ollama s'ouvre et le modèle lit d'avance. */
export async function warm(lang, history) {
  if (!talking() || Date.now() - TALK.warmed < WARM_EVERY) return;
  TALK.warmed = Date.now();
  try {
    show(await api("/api/assistant/talk", { body: { action: "warm", lang, history } }));
    watch();
  } catch { /* il sera préparé avec le message */ }
}

/** « Effacer » : le modèle et les agents du bot oublient la conversation. */
export async function forget() {
  TALK.warmed = 0;
  try {
    const info = await api("/api/assistant/talk", { body: { action: "forget" } });
    if (TALK.info) show(info);
  } catch { /* panneau relancé : déjà oubliée */ }
}

function ending(turn) {
  const line = el("p", "msg-note local-end");
  const add = (text) => line.append(el("span", "", text));
  add(turn.state === "arrete" ? "Arrêté" : "Modèle local, il peut se tromper");
  if (turn.text) add(`${nf(0).format(turn.words)} mots en ${nf(0).format(turn.seconds)} s`);
  if (turn.removed && turn.text) add(turn.removed > 1 ? `${turn.removed} phrases retirées : ${turn.reasons}` : `1 phrase retirée : ${turn.reasons}`);
  return line;
}

/** Suit un échange sous le message `li` jusqu'à sa fin ; rend l'échange fini,
 * ou null si la conversation a été effacée. `rich` écrit un texte enrichi. */
export async function followTurn(li, first, rich, scroll) {
  let turn = first;
  const bubble = li.querySelector(".bubble");
  const facts = el("details", "msg-facts");
  if (turn.facts) {
    facts.append(el("summary", "", "La réponse écrite, exacte"));
    const body = el("div");
    rich(body, turn.facts);
    facts.append(body);
    facts.open = true;
    li.insertBefore(facts, bubble);
  }
  const work = el("div", "local-work");
  work.setAttribute("aria-live", "off");                 // le compteur bouge sans cesse : pas lu à voix haute
  const doing = el("span");
  const count = el("span", "local-count");
  const stop = el("button", "chip stop", "■ Arrêter");
  stop.type = "button";
  stop.addEventListener("click", async () => {
    stop.disabled = true;
    try { await api("/api/assistant/talk", { body: { action: "stop", id: turn.id } }); } catch { stop.disabled = false; }
  });
  work.append(el("span", "spin"), doing, count, stop);
  bubble.after(work);
  let shown = "";
  const draw = () => {
    if (turn.text !== shown) {
      if (!shown) facts.open = false;                    // sa première phrase : les faits se replient
      shown = turn.text;
      bubble.hidden = !shown;
      bubble.replaceChildren();
      rich(bubble, shown);
      scroll();
    }
    doing.textContent = WAITING[turn.state] || "";
    count.textContent = turn.words ? `${nf(0).format(turn.words)} mots écrits` : "";
    if (!FINAL.has(turn.state)) show({ state: turn.state === "attente" ? TALK.info?.state : turn.state });
  };
  bubble.hidden = true;
  draw();
  while (!FINAL.has(turn.state)) {
    await sleep(turn.state === "ecriture" ? 500 : 1000);
    if (!li.isConnected) return null;
    try {
      turn = await api("/api/assistant/talk?id=" + encodeURIComponent(turn.id));
    } catch (e) {
      turn = { ...turn, state: "echec", why: e.message };
    }
    draw();
  }
  if (!li.isConnected) return null;
  work.replaceWith(turn.state === "echec" ? el("p", "msg-note", `Le modèle local n'a pas répondu : ${turn.why}.`) : ending(turn));
  if (!turn.text) facts.open = true;
  watch();
  return turn;
}
