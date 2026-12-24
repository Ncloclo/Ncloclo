// Panneau TrendGuard, les six sections : cryptos, devises, matières premières,
// indices, actions, obligations. Une page chacune, toutes sur le même modèle :
// ce qu'elle contient, six chiffres, puis chaque valeur en carte ou en liste
// (liste.js) et sa fenêtre de détail. La page Cryptos garde en plus celles du
// bot : leur choix et son raisonnement (cryptos.js). Aucun ordre ne part d'ici.

import { $, $$, el, fdate, fpct, fusd, icon, prefs, segGroup, toast, withLoader } from "../core.js";
import { browser } from "../liste.js";
import { register } from "../navigation.js";
import { money } from "../somme.js";
import { names, NOT_YET, readValues, SECTIONS, tone, UNREAD } from "../valeurs.js";
import { renderAssets } from "./cryptos.js";

// Ce que dit l'en-tête de chaque page : son contenu, puis ce qu'il faut savoir.
const TOLD = {
  crypto: ["Toutes les cryptos que Binance échange contre l'USDT, le bitcoin comme les autres.",
    "La règle n'en achète une que si elle s'échange assez (5 millions de dollars par jour) et si le bitcoin est au-dessus de sa moyenne de 150 jours.",
    "Rechercher (bitcoin, SHIB…)"],
  forex: ["Le dollar face à l'euro, à la livre, au yen et à toutes les monnaies suivies, et l'indice du dollar.",
    "Le franc CFA suit l'euro à parité fixe (655,957) : comme les autres monnaies à parité fixe, il est montré sans tendance.",
    "Rechercher (euro, yen, naira…)"],
  commodities: ["Métaux, énergie et produits agricoles, par leurs contrats à terme ou les fonds cotés qui les suivent.",
    "L'or s'achète aussi en jetons sur Binance (PAXG, XAUT).",
    "Rechercher (or, pétrole, cacao…)"],
  indices: ["Les grands indices boursiers du monde et les fonds cotés qui les suivent.",
    "Un indice ne s'achète pas directement : on achète un fonds coté qui le suit.",
    "Rechercher (S&P 500, CAC 40…)"],
  stocks: ["De grandes actions d'Amérique, d'Europe, d'Asie et d'Afrique, et toutes celles de la BRVM, à Abidjan.",
    "Choisies parmi les plus grandes d'aujourd'hui, leur passé est flatté. Celles de la BRVM s'achètent par une SGI, société de bourse agréée.",
    "Rechercher (Apple, Sonatel…)"],
  bonds: ["Des obligations d'États et d'entreprises, par des fonds cotés.",
    "Un fonds d'obligations monte quand les taux baissent, et baisse quand ils montent.",
    "Rechercher (TLT, 10 ans…)"],
};
const KPIS = [["followed", "Valeurs suivies"], ["rising", "En hausse"], ["signals", "Achats possibles"], ["near", "Proches d'un achat"], ["pocket", "Votre poche fictive"], ["least", "Somme minimale"]];

// ---------- Les six chiffres ----------
export function kpis(list) {
  const box = el("div", "kpis by-six market-kpis");
  box.append(...list.map(([key, label]) => {
    const one = el("div", "kpi");
    one.dataset.kpi = key;
    one.append(el("span", "label", label), el("strong", "num", "—"), el("span", "sub"));
    return one;
  }));
  return box;
}
export function tell(box, key, value, sub, cls = "") {
  const one = box.querySelector(`[data-kpi="${key}"]`), node = one.querySelector("strong"), under = one.querySelector(".sub");
  node.textContent = value;
  node.className = "num " + cls;
  if (typeof sub === "string") under.textContent = sub;
  else under.replaceChildren(...sub);
}

// Rien n'est lu : un tiret partout, jamais un zéro qui passerait pour un résultat.
export const blank = (box) => $$("[data-kpi]", box).forEach((one) => tell(box, one.dataset.kpi, "—", ""));

function drawKpis(box, s) {
  const p = s.pocket;
  if (!s.followed) blank(box);
  else {
    tell(box, "followed", String(s.followed), `${s.usable} achetables`);
    tell(box, "rising", String(s.rising), `${s.falling} en baisse`, s.rising > s.falling ? "up" : "");
    tell(box, "signals", String(s.signals.length), s.signals.length ? names(s.signals) : "aucun aujourd'hui", s.signals.length ? "up" : "");
    tell(box, "near", String(s.near_count), s.near_count ? names(s.near) : "à moins de 3 % : aucune");
    tell(box, "least", s.least == null ? "—" : money(s.least), s.entry == null ? "pour la moins exigeante" : `${money(s.entry)} dans votre choix`);
  }
  tell(box, "pocket", !s.on ? "Fermée" : p ? fusd(p.equity) : "—", !s.on ? "à ouvrir dans Vos sections" : p ? `${fpct(p.return_pct)} · positions : ${p.positions}` : "s'ouvre à la prochaine lecture", p && s.on ? tone(p.return_pct) : "");
}

// ---------- Une page ----------
function build({ id, tab, name, icon: sign }) {
  const [what, know, placeholder] = TOLD[id], sec = $("#page-" + tab) || el("section", "page");
  sec.id = "page-" + tab;
  sec.classList.add("market-page");
  sec.dataset.title = name;
  const head = el("div", "card market-head"), top = el("div", "card-head"), title = el("h2", "with-icon"), figures = kpis(KPIS);
  title.append(icon(sign), el("span", "", name));
  top.append(title, el("span", "sub market-sub"));
  head.append(top, el("p", "hint", what), el("p", "sub market-know", know), figures);
  const list = browser({ name: tab, label: `Rechercher : ${name}`, placeholder, view: "cards" });
  sec.prepend(head, list.root);
  if (!sec.isConnected) $("#pages").append(sec);
  return { id, sec, figures, list };
}
async function render(page) {
  const d = await readValues(page.id), s = d.sections.find((x) => x.id === page.id);
  drawKpis(page.figures, s);
  $(".market-sub", page.sec).textContent = s.day ? `clôtures du ${fdate(s.day)}` : NOT_YET;
  page.list.update(d.rows, d.error ? `Lecture ratée : ${d.error}.` : UNREAD);
  if (d.error && d.rows.length) toast(`Marchés : dernière lecture ratée (${d.error}), derniers cours gardés.`, "err");
}

SECTIONS.forEach((section) => {
  const page = build(section);
  if (section.id !== "crypto") { register(section.tab, () => render(page), 60); return; }
  // Cryptos : toutes, ou celles que le bot achète pour de vrai (un essai aujourd'hui).
  const bot = $("#bot-cryptos"), views = segGroup("Voir", [["all", "Toutes les cryptos"], ["bot", "Celles du bot"]], "cview", prefs.get("cryptos:view", "all"));
  const line = el("div", "toolbar crypto-views"), chosen = () => prefs.get("cryptos:view", "all") === "bot";
  const turn = () => {
    bot.hidden = !chosen();
    page.list.root.hidden = chosen();
    $$("button", views).forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.cview === "bot") === chosen())));
  };
  const both = () => Promise.all([render(page), chosen() ? renderAssets() : null]);
  $$("button", views).forEach((b) => b.addEventListener("click", () => {
    prefs.set("cryptos:view", b.dataset.cview);
    turn();
    withLoader(`Cryptos : ${b.textContent}…`, both);
  }));
  line.append(views);
  page.list.root.before(line);
  turn();
  register(section.tab, both, 15);
});
