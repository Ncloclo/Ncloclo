"""
Programme d'études du bot en finance et en trading (docs/ATELIER.md).

Sans aucun document de son propriétaire, l'apprentissage continu
(assimilation.py) n'avait rien à apprendre. Le bot suit désormais un cursus
de niveau universitaire, sujet par sujet : il lit l'article de Wikipédia en
français, puis en anglais, et les résumés d'articles de recherche en finance
quantitative d'arXiv (catégorie q-fin), en fait un « cours » de sa
bibliothèque, puis le comprend, s'exerce et le revoit comme un document.

Le programme s'élargit seul : les notions qu'il découvre dans un cours
deviennent de nouveaux sujets (au plus EXTRA_MAX), et chaque cours est relu
tous les REFRESH_DAYS jours. Un sujet resté sans source revient bien plus tôt :
Internet coupé pendant une heure en faisait perdre trois pour 90 jours.

Ce que le bot n'apprend pas ainsi : la règle de trading. Un cours ne change
jamais une règle du bot ; seule une étude hors échantillon (research/) le
peut. Sources publiques seulement (pas de « dark web ») : ce qui est lu est
marqué « à vérifier ».
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

REFRESH_DAYS = 90            # un cours est relu (mis à jour) tous les 90 jours
EXTRA_MAX = 300              # sujets ajoutés par le bot lui-même, au plus
STUDY_DAY = 24               # cours étudiés par jour, au plus
STUDY_CALLS = 6              # lectures du web d'un cours (2 Wikipédia × 2 + arXiv)
COURSE_CHARS = 30000         # longueur d'un cours, au plus
ARTICLE_CHARS = 14000        # part d'un article de Wikipédia dans un cours

# (thème, sujet en français, sujet en anglais) : de la théorie des marchés à la
# gestion du risque, dans l'ordre où un étudiant les rencontre.
PROGRAMME: Tuple[Tuple[str, str, str], ...] = (
    ("Marchés", "Marché financier", "Financial market"),
    ("Marchés", "Hypothèse d'efficience du marché", "Efficient-market hypothesis"),
    ("Marchés", "Microstructure des marchés", "Market microstructure"),
    ("Marchés", "Carnet d'ordres", "Order book"),
    ("Marchés", "Fourchette de prix", "Bid–ask spread"),
    ("Marchés", "Liquidité de marché", "Market liquidity"),
    ("Marchés", "Teneur de marché", "Market maker"),
    ("Marchés", "Glissement (finance)", "Slippage (finance)"),
    ("Marchés", "Coût de transaction", "Transaction cost"),
    ("Théorie", "Marche aléatoire (finance)", "Random walk hypothesis"),
    ("Théorie", "Modèle d'évaluation des actifs financiers", "Capital asset pricing model"),
    ("Théorie", "Modèle à trois facteurs de Fama et French", "Fama–French three-factor model"),
    ("Théorie", "Théorie moderne du portefeuille", "Modern portfolio theory"),
    ("Théorie", "Frontière efficiente", "Efficient frontier"),
    ("Théorie", "Modèle de Black-Litterman", "Black–Litterman model"),
    ("Théorie", "Finance comportementale", "Behavioral finance"),
    ("Théorie", "Théorie des perspectives", "Prospect theory"),
    ("Théorie", "Bulle spéculative", "Economic bubble"),
    ("Stratégies", "Suivi de tendance", "Trend following"),
    ("Stratégies", "Momentum (finance)", "Momentum investing"),
    ("Stratégies", "Retour à la moyenne (finance)", "Mean reversion (finance)"),
    ("Stratégies", "Moyenne mobile", "Moving average"),
    ("Stratégies", "Analyse technique", "Technical analysis"),
    ("Stratégies", "Arbitrage", "Arbitrage"),
    ("Stratégies", "Arbitrage statistique", "Statistical arbitrage"),
    ("Stratégies", "Cointégration", "Cointegration"),
    ("Stratégies", "Trading algorithmique", "Algorithmic trading"),
    ("Stratégies", "Trading à haute fréquence", "High-frequency trading"),
    ("Stratégies", "Finance quantitative", "Quantitative analysis (finance)"),
    ("Risque", "Volatilité (finance)", "Volatility (finance)"),
    ("Risque", "Valeur à risque", "Value at risk"),
    ("Risque", "Expected shortfall", "Expected shortfall"),
    ("Risque", "Ratio de Sharpe", "Sharpe ratio"),
    ("Risque", "Ratio de Sortino", "Sortino ratio"),
    ("Risque", "Perte maximale (finance)", "Drawdown (economics)"),
    ("Risque", "Critère de Kelly", "Kelly criterion"),
    ("Risque", "Gestion du risque", "Risk management"),
    ("Risque", "Diversification (finance)", "Diversification (finance)"),
    ("Risque", "Parité des risques", "Risk parity"),
    ("Risque", "Ordre stop", "Stop-loss order"),
    ("Risque", "Effet de levier", "Leverage (finance)"),
    ("Statistique", "Modèle ARCH", "Autoregressive conditional heteroskedasticity"),
    ("Statistique", "Série temporelle", "Time series"),
    ("Statistique", "Méthode de Monte-Carlo", "Monte Carlo methods in finance"),
    ("Statistique", "Surapprentissage", "Overfitting"),
    ("Statistique", "Dragage de données", "Data dredging"),
    ("Statistique", "Validation croisée", "Cross-validation (statistics)"),
    ("Statistique", "Changement de régime", "Markov switching multifractal"),
    ("Produits", "Contrat à terme", "Futures contract"),
    ("Produits", "Option (finance)", "Option (finance)"),
    ("Produits", "Modèle de Black-Scholes", "Black–Scholes model"),
    ("Produits", "Lettres grecques (finance)", "Greeks (finance)"),
    ("Produits", "Contrat à terme perpétuel", "Perpetual futures"),
    ("Produits", "Fonds négocié en bourse", "Exchange-traded fund"),
    ("Cryptoactifs", "Bitcoin", "Bitcoin"),
    ("Cryptoactifs", "Ethereum", "Ethereum"),
    ("Cryptoactifs", "Cryptomonnaie stable", "Stablecoin"),
    ("Cryptoactifs", "Finance décentralisée", "Decentralized finance"),
    ("Cryptoactifs", "Plateforme d'échange de cryptomonnaies", "Cryptocurrency exchange"),
    ("Macroéconomie", "Politique monétaire", "Monetary policy"),
    ("Macroéconomie", "Courbe des taux", "Yield curve"),
    ("Macroéconomie", "Inflation", "Inflation"),
    ("Macroéconomie", "Indice de volatilité", "VIX"),
    ("Macroéconomie", "Cycle économique", "Business cycle"),
    ("Macroéconomie", "Matières premières", "Commodity market"),
    ("Macroéconomie", "Marché des changes", "Foreign exchange market"),
    ("Macroéconomie", "Rapport Commitments of Traders", "Commitments of Traders"),
    ("Macroéconomie", "El Niño", "El Niño–Southern Oscillation"),
    ("Régulation", "Manipulation de marché", "Market manipulation"),
    ("Régulation", "Délit d'initié", "Insider trading"),
    ("Régulation", "Autorité des marchés financiers", "Securities commission"),
)


# Mots de tous les jours que Wikipédia range sous un autre nom : ses titres
# français et anglais (vérifiés le 23/12/2026).
_TREND = ("Tendance (économie)", "Market trend")
USUAL: Dict[str, Tuple[str, str]] = {
    "staking": ("Preuve d'enjeu", "Proof of stake"), "take profit": ("Ordre de bourse", "Order (exchange)"),
    "analyse fondamentale": ("Analyse financière", "Fundamental analysis"),
    "brvm": ("Bourse régionale des valeurs mobilières", "BRVM"),
    **dict.fromkeys(("bear market", "bull market", "bull run", "bearish", "bullish", "baissier", "haussier"), _TREND),
}


def key(text: str) -> str:
    """Clé d'un sujet : minuscules, sans accents ni ponctuation."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _bare(text: str) -> str:
    """Clé d'un nom sans sa précision entre parenthèses ni ses pluriels
    (« Contrats à terme » : « contrat a terme »)."""
    return " ".join(w.rstrip("s") or w for w in key(re.sub(r"\(.*?\)|–", " ", text)).split())


def named(question: str) -> Optional[Tuple[str, str]]:
    """La notion que nomme une question (programme, ou mot courant de
    `USUAL`) : ses titres français et anglais chez Wikipédia. La plus précise
    l'emporte (« arbitrage statistique » avant « arbitrage »)."""
    text = f" {_bare(question)} "
    names = [(name, fr, en) for _theme, fr, en in PROGRAMME for name in {_bare(fr), _bare(en)}]
    names += [(name, *titles) for name, titles in USUAL.items()]
    found = [(len(name), fr, en) for name, fr, en in names if f" {name} " in text]
    return max(found)[1:] if found else None


def topics(state: Dict[str, Any]) -> List[Dict[str, str]]:
    """Le programme puis les sujets que le bot y a ajoutés lui-même."""
    base = [{"key": key(fr), "theme": th, "fr": fr, "en": en} for th, fr, en in PROGRAMME]
    known = {t["key"] for t in base}
    extra = [t for t in state.get("extra") or [] if isinstance(t, dict) and t.get("key") not in known]
    return base + extra


def _vain(course: Dict[str, Any]) -> int:
    """Essais de suite restés sans aucune source (un sujet noté sans source
    ni compte, comme avant le 23/12/2026, en vaut un)."""
    return int(course.get("tries") or (0 if course.get("found") else 1))


def note(state: Dict[str, Any], topic: str, now: float, found: int) -> None:
    """Retient l'étude d'un sujet (sa clé) : quand, et avec combien de
    sources. Sans aucune, le cours d'avant reste et l'essai est compté."""
    done = state.setdefault("done", {})
    before = done.get(topic)
    done[topic] = {"at": now, "found": found} if found else {
        "at": now, "found": (before or {}).get("found", 0), "tries": (_vain(before) if before else 0) + 1}


def _back(course: Dict[str, Any]) -> float:
    """Quand un sujet revient : REFRESH_DAYS jours après son cours ; resté
    sans source (web coupé, page introuvable), dès le lendemain, puis deux
    fois plus tard à chaque essai vain."""
    vain = _vain(course)
    days = min(2 ** (vain - 1), REFRESH_DAYS) if vain else REFRESH_DAYS
    return float(course.get("at") or 0) + days * 86400


def next_topic(state: Dict[str, Any], now: float) -> Optional[Dict[str, str]]:
    """Le prochain sujet : d'abord ceux restés sans source dont l'attente est
    finie, puis ceux jamais étudiés (programme, puis sujets ajoutés), enfin le
    cours à relire depuis le plus longtemps."""
    done = state.get("done") or {}
    every = topics(state)
    seen = [(not _vain(done[t["key"]]), _back(done[t["key"]]), k) for k, t in enumerate(every) if done.get(t["key"])]
    due = min((x for x in seen if x[1] <= now), default=None)
    if due and not due[0]:
        return every[due[2]]
    return next((t for t in every if not done.get(t["key"])), every[due[2]] if due else None)


def extend(state: Dict[str, Any], notions: List[str], theme: str) -> int:
    """Les notions découvertes dans un cours deviennent des sujets (au plus
    EXTRA_MAX en tout). Rend le nombre de sujets ajoutés."""
    extra = state.setdefault("extra", [])
    known = {t["key"] for t in topics(state)}
    added = 0
    for n in notions:
        n = re.sub(r"\s+", " ", str(n)).strip(" .;:,-")
        k = key(n)
        if len(extra) >= EXTRA_MAX or not k or k in known or not 3 <= len(n) <= 80 or len(k.split()) > 6:
            continue
        extra.append({"key": k, "theme": theme, "fr": n, "en": ""})
        known.add(k)
        added += 1
    return added


def progress(state: Dict[str, Any], now: float) -> Dict[str, Any]:
    """Le programme en chiffres, pour le panneau : un sujet resté sans source
    n'est pas étudié."""
    done = state.get("done") or {}
    every = topics(state)
    nxt = next_topic(state, now)
    return {"total": len(every), "studied": sum(1 for t in every if (done.get(t["key"]) or {}).get("found")),
            "added": len(state.get("extra") or []), "next": nxt["fr"] if nxt else None}
