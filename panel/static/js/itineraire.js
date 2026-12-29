// Panneau TrendGuard : une question que les agents du bot approfondissent
// (panel/orchestre.py). Sous la réponse immédiate, leur itinéraire ; dès qu'ils
// ont de quoi répondre, la réponse qui s'écrit et se complète d'elle-même ; à
// la fin, la réponse vérifiée à sa place, puis les questions à poser ensuite.

import { UNREACHABLE, api, el, nf, sleep } from "./core.js";

// Chaque agent a son étape : en attente, au travail, fini, rien trouvé, non
// consulté (et pourquoi) ou en échec.
const STEP_ICON = { attente: "○", en_cours: "◔", ok: "✓", vide: "–", saute: "↷", echec: "✗" };
const FINAL = new Set(["ok", "vide", "saute", "echec"]);
const MISSES = 20;                                       // panneau injoignable (PC en veille) : une minute environ
const MOVES = ["wheel", "touchmove", "pointerdown", "keydown"];
const fsec = (ms) => (ms < 1000 ? "< 1 s" : ms < 60000 ? `${nf(1).format(ms / 1000)} s`
  : `${Math.floor(ms / 60000)} min ${String(Math.round((ms % 60000) / 1000)).padStart(2, "0")} s`);
const count = (steps) => [steps.filter((s) => FINAL.has(s.state)).length, steps.length];

function routeBox(li) {
  let box = li.querySelector(".msg-route");
  if (!box) {
    box = el("details", "msg-route");
    box.open = true;
    box.setAttribute("aria-live", "off");                // l'itinéraire bouge souvent : pas lu à chaque étape
    box.append(el("summary"), el("ol"));
    li.insertBefore(box, li.querySelector(":scope > .msg-why, :scope > .chip") || null);
  }
  return box;
}
function renderRoute(box, snap) {
  const steps = snap.steps || [];
  const [done, all] = count(steps);
  box.querySelector("summary").textContent = snap.elapsed != null && snap.state !== "en_cours"
    ? `Itinéraire des agents du bot (${fsec(snap.elapsed * 1000)})`
    : `Les agents du bot cherchent… (${done} sur ${all})`;
  box.querySelector("ol").replaceChildren(...steps.map((s) => {
    const item = el("li", `route-step ${s.state}`);
    item.append(el("span", "route-icon", STEP_ICON[s.state] || "·"), el("span", "route-label", s.label));
    if (FINAL.has(s.state) && s.ms != null) item.append(el("span", "route-ms", fsec(s.ms)));
    if (s.detail) item.append(el("span", "route-detail", s.detail));
    return item;
  }));
}

// La réponse en train de s'écrire : un seul message, complété à chaque étape.
// Elle reste montrée depuis son début tant que la personne n'a pas touché au
// défilement ; ensuite, plus rien ne bouge sous ses yeux.
class Draft {
  constructor(chat) {
    this.chat = chat;
    this.li = null;
    this.text = "";
    this.held = true;
  }

  show(snap, quote) {
    const [done, all] = count(snap.steps || []);
    const label = `Réponse en cours d'écriture… (${done} sur ${all})`;
    if (!this.li) {
      this.li = this.chat.message("bot", snap.draft, { lang: snap.lang, sources: snap.sources, tone: "deep writing", label, quote, top: true });
      this.li.setAttribute("aria-live", "off");          // elle se réécrit : seule la réponse finale est lue à voix haute
      const free = () => { this.held = false; };
      MOVES.forEach((name) => this.li.parentElement.addEventListener(name, free, { once: true, passive: true }));
    } else {
      this.li.querySelector(".msg-deep").textContent = label;
      if (snap.draft !== this.text) {
        const bubble = this.li.querySelector(".bubble");
        bubble.replaceChildren();
        this.chat.rich(bubble, snap.draft, snap.sources);
        this.follow(this.li);
      }
    }
    this.text = snap.draft;
  }

  follow(li) {
    if (this.held && !li.nextElementSibling) this.chat.top(li);
  }

  // La réponse finale prend sa place.
  give(message) {
    const log = this.li.parentElement;
    const at = log.scrollTop;
    this.li.replaceWith(message);
    log.scrollTop = at;
    this.follow(message);
  }

  stop() {
    if (!this.li) return;
    this.li.classList.remove("writing");
    this.li.querySelector(".msg-deep").textContent = "Réponse inachevée";
  }
}

/** Suit la question `job` jusqu'à sa réponse, sous le message `li`. `chat` : ce
    que sait faire la fenêtre (message, rich, top, remember, suggest). */
export async function followJob(li, job, question, chat) {
  const box = routeBox(li);
  const draft = new Draft(chat);
  renderRoute(box, job);
  const t0 = performance.now();
  let quote = "", misses = 0;
  for (;;) {
    if (job.state === "en_cours") await sleep(performance.now() - t0 < 60000 ? 1500 : 3000);
    if (!li.isConnected) return;                         // conversation effacée
    let snap;
    try {
      snap = await api("/api/assistant/job?id=" + encodeURIComponent(job.id));
      misses = 0;
    } catch (e) {
      misses += 1;
      if (e.message === UNREACHABLE && misses < MISSES && job.state === "en_cours") continue;
      box.querySelector("summary").textContent = `Suivi interrompu (${e.message}).`;
      draft.stop();
      return;
    }
    renderRoute(box, snap);
    const moved = Boolean((draft.li || li).nextElementSibling);
    if (moved) quote = question;                         // d'autres messages depuis : rappeler la question
    if (snap.state === "en_cours") {
      if (!snap.draft) continue;
      if (!draft.li) box.open = false;                   // la réponse arrive : l'itinéraire se replie, une fois
      draft.show(snap, quote);
      continue;
    }
    box.open = false;
    const failed = snap.state === "echec";
    const placed = Boolean(draft.li) && !moved;          // elle prend la place de celle qui s'écrivait
    const message = chat.message("bot", snap.answer, { lang: snap.lang, sources: snap.sources, why: snap.why, quote, still: placed, top: !placed,
      tone: failed ? "deep failed" : "deep", label: failed ? "Approfondissement interrompu" : `Réponse approfondie · solidité ${snap.grade || "–"}` });
    if (placed) draft.give(message);
    else if (draft.li) draft.li.remove();
    chat.remember("assistant", snap.answer);
    if (!moved && snap.next && snap.next.length) chat.suggest(snap.next);
    return;
  }
}
