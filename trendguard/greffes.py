"""L'améliorateur et le statisticien (docs/ETUDE.md) : une idée comprise et
vérifiée dans une vidéo, un audio, une image ou un document est greffée sur
la règle de TrendGuard, une à la fois, pour savoir si le bot ferait mieux
avec elle. La stratégie de la source n'est plus seulement jugée en bloc.

Greffes permises (liste fermée, MODES) :
- filtre : le bot n'achète que si la condition de la source est vraie aussi ;
- porte : il achète aussi quand elle est vraie, sans attendre sa cassure
  (momentum positif, marché haussier, historique et liquidité restent exigés) ;
- réglage : le nombre de la source remplace celui du bot (cassure, stop
  initial, stop suiveur) ;
- vente : une vente de plus, à côté des stops du bot ;
- moitié : la moitié vendue à l'objectif, le reste suit la règle du bot.

Épreuves écrites le 23/12/2026, avant toute mesure, dans cet ordre :
1. assez de trades : au moins MIN_TRADES sur 2018-2022 et depuis 2023 ;
2. deux époques : meilleur Calmar que la règle sur 2018-2022 ET depuis 2023,
   avec une marge qui grandit avec le nombre d'idées déjà essayées (5 %
   jusqu'à 10 idées, 7 % jusqu'à 30, 10 % jusqu'à 100, 12 % au-delà : sur
   beaucoup d'essais, l'un finit par mieux faire par hasard), en gardant au
   moins 80 % du rendement. Les idées classiques de docs/GREFFES.md, essayées
   sur les mêmes données, comptent toujours parmi elles ;
3. frais doublés : encore meilleur sur les deux époques ;
4. crises : ne pas perdre plus que la règle dans les crises passées, garder
   90 % des grandes hausses (celles de l'évolution encadrée) ;
5. plateau : ses voisins (nombres × 0,8 et × 1,25) gardent au moins 90 % du
   Calmar de la règle ; sinon c'est un pic trouvé par hasard ;
6. sans sa meilleure crypto : encore meilleur sans celle à qui l'idée doit le
   plus ;
7. tirages appariés : les mêmes blocs de 30 jours tirés au sort 1 000 fois
   pour les deux courbes ; meilleur Calmar au moins 9 fois sur 10 ;
8. hasard : pas de pire baisse plus forte (épreuve de l'évolution encadrée).

La période jamais vue (depuis le gel des paramètres) n'est montrée que pour
information. Une idée qui réussit tout est « à étudier » : une proposition du
Conseiller, avec sa commande d'étude reproductible (research/greffes.py),
puis votre accord. Rien ne change jamais seul dans le bot.

La mémoire des idées (`data_atelier/strategies/idees.json`) garde chaque idée
essayée, ses sources et son résultat : elle n'est pas refaite pour rien, elle
fixe la marge exigée, et elle dit ce que plusieurs sources ont en commun. Une
idée « à étudier » est jugée de nouveau quand la marge exigée grandit.
"""

from __future__ import annotations

import dataclasses
import math
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import autonomy, evolution
from . import etude_briques as briques
from . import etude_rejeu as rejeu
from . import trend_strategy as ts
from .texte import fr, fr_plain, jour

VERSION = 1                          # à augmenter quand une épreuve change : tout est alors remesuré
MEMORY = "idees.json"                # mémoire des idées, à côté des analyses
MIN_TRADES = rejeu.MIN_TRADES
TRIED = (10, 30, 100)                # idées essayées : paliers de la marge exigée (evolution.LEVELS)
NEAR = (0.8, 1.25)                   # voisins d'un nombre (plateau)
SIMS, BLOCK = 1000, 30               # tirages appariés : histoires rejouées, jours par bloc
PAIRED = 90.0                        # part des histoires où l'idée doit faire mieux, en %
SHADOW_DAYS = 90                     # suivi en argent fictif : jours avant d'en dire quelque chose
MOST = 24                            # idées essayées d'une même source, au plus (un livre en dit des dizaines)
Trial = Tuple[str, bool, str]

MODES: Dict[str, Tuple[str, ...]] = {
    "cassure": ("reglage",),
    "moyenne_au_dessus": ("filtre", "porte"),
    "croisement_moyennes": ("filtre", "porte"),
    "rsi_au_dessus": ("filtre", "porte"),
    "bollinger_haute": ("filtre", "porte"),
    "macd_haussier": ("filtre", "porte"),
    "momentum_positif": ("filtre", "porte"),
    # Un volume fort ne dit pas dans quel sens va le prix : un filtre seulement.
    "volume_fort": ("filtre",),
    # Un creux ne se produit pas le jour d'une cassure : pas de filtre.
    "rsi_sous": ("porte",),
    "bollinger_basse": ("porte",),
    "stop_volatilite": ("reglage",),
    "stop_pourcentage": ("reglage",),
    "suiveur_volatilite": ("reglage",),
    "suiveur_pourcentage": ("vente",),
    "objectif_r": ("vente", "moitie"),
    "objectif_pourcentage": ("vente",),
    "sous_moyenne": ("vente",),
    "canal_bas": ("vente",),
    "croisement_inverse": ("vente",),
    "rsi_sortie": ("vente",),
    "macd_baissier": ("vente",),
    "duree": ("vente",),
    # Vendre au retour au-dessus d'une moyenne n'a de sens qu'après un achat
    # sous cette moyenne : le bot, lui, achète des cassures.
    "retour_moyenne": (),
}
MODE_FR = {"filtre": "filtre d'achat", "porte": "achat de plus", "reglage": "réglage", "vente": "vente de plus",
           "moitie": "moitié vendue"}


# ══════════════════════════════════════════════════════════════════════
# Les idées
# ══════════════════════════════════════════════════════════════════════

@dataclasses.dataclass(frozen=True)
class Idea:
    """Une greffe : une brique de la liste fermée, ses nombres, son mode."""
    type: str
    params: Tuple[Tuple[str, float], ...]
    mode: str

    @property
    def key(self) -> str:
        """Clé stable : « rsi_sous:jours=14,seuil=30:porte »."""
        return f"{self.type}:{','.join(f'{k}={v:g}' for k, v in self.params)}:{self.mode}"

    @property
    def element(self) -> Dict[str, Any]:
        """La brique, comme les agents de l'étude la lisent."""
        return {"type": self.type, "params": dict(self.params)}

    @property
    def text(self) -> str:
        """La greffe en une phrase, face à la règle du bot."""
        p, q = ts.TrendParams(), {k: fr_plain(v, 2) for k, v in self.params}
        if self.mode == "reglage":
            return {"cassure": f"cassure de {q.get('jours')} jours au lieu de {p.breakout_n}",
                    "stop_volatilite": f"stop initial à {q.get('multiple')} × la volatilité au lieu de "
                                       f"{fr_plain(p.init_stop_atr)}",
                    "stop_pourcentage": f"stop initial à {q.get('pourcent')} % sous l'achat au lieu de "
                                        f"{fr_plain(p.init_stop_atr)} × la volatilité",
                    "suiveur_volatilite": f"stop suiveur à {q.get('multiple')} × la volatilité au lieu de "
                                          f"{fr_plain(p.trail_atr)}"}[self.type]
        if self.mode == "moitie":
            return f"moitié vendue à {q.get('multiple')} fois le risque, le reste suit la règle du bot"
        said = briques.label(self.element)
        return {"filtre": f"achat du bot seulement si : {said}", "porte": f"achat aussi quand : {said}",
                "vente": f"{said}, en plus des stops du bot"}[self.mode]


def parse(key: str) -> Idea:
    """L'idée d'une clé (`--idee`), dans la liste fermée et ses bornes."""
    parts = str(key or "").strip().split(":")
    if len(parts) != 3 or parts[0] not in briques.BRICKS or parts[2] not in MODES.get(parts[0], ()):
        raise ValueError(f"idée inconnue : {key} (exemple : rsi_sous:jours=14,seuil=30:porte)")
    raw: Dict[str, float] = {}
    for item in filter(None, parts[1].split(",")):
        k, _, v = item.partition("=")
        raw[k] = float(v)
    vals, ok = briques.checked(parts[0], raw, {k: True for k in raw})
    if not all(ok.values()):
        raise ValueError(f"nombre absent ou hors bornes dans l'idée : {key}")
    return Idea(parts[0], tuple(vals.items()), parts[2])


def ideas_of(elements: Sequence[Dict[str, Any]]) -> List[Tuple[Idea, Dict[str, Any]]]:
    """Les greffes à essayer pour les règles vérifiées d'une source : chaque
    brique, dans chacun de ses modes, une fois par réglage. Un nombre que la
    source ne dit pas a sa valeur usuelle (signalée). Le stop ajouté par le
    bot n'est pas une idée de la source."""
    out: Dict[str, Tuple[Idea, Dict[str, Any]]] = {}
    for el in elements:
        if el.get("par") == "bot":
            continue
        for mode in MODES.get(el["type"], ()):
            idea = Idea(el["type"], tuple(el["params"].items()), mode)
            if same_as_rule(idea):
                continue
            out.setdefault(idea.key, (idea, el))
    return list(out.values())


def same_as_rule(idea: Idea) -> bool:
    """Le réglage de la source est déjà celui du bot (cassure de 30 jours…)."""
    p, q = ts.TrendParams(), dict(idea.params)
    now = {"cassure": ("jours", p.breakout_n), "stop_volatilite": ("multiple", p.init_stop_atr),
           "suiveur_volatilite": ("multiple", p.trail_atr)}.get(idea.type)
    return idea.mode == "reglage" and now is not None and q.get(now[0]) == now[1]


def classics() -> List[Idea]:
    """Les idées classiques : toutes les greffes de la liste fermée, à la
    valeur usuelle, sauf le réglage que le bot a déjà (stop initial à 3 × la
    volatilité). Étude du 23/12/2026 : research/greffes.py."""
    out = []
    for kind, modes in MODES.items():
        vals, _ok = briques.checked(kind, {}, {})
        out += [Idea(kind, tuple(vals.items()), mode) for mode in modes]
    return [idea for idea in out if not same_as_rule(idea)]


def neighbours(idea: Idea) -> List[Idea]:
    """Les voisins d'une idée : chacun de ses nombres × 0,8 puis × 1,25, dans
    les bornes de sa brique (arrondi au jour, d'au moins un jour)."""
    out: List[Idea] = []
    q = dict(idea.params)
    for name, lo, hi, _usual in briques.BRICKS[idea.type].params:
        for k in NEAR:
            v = q[name] * k
            if name not in briques.DECIMAL_PARAMS:
                v = float(round(v))
                v = q[name] + (1 if k > 1 else -1) if v == q[name] else v
            r = dict(q, **{name: round(v, 4)})
            if lo <= r[name] <= hi and r.get("courte", 0) < r.get("longue", math.inf) \
                    and r.get("rapide", 0) < r.get("lente", math.inf):
                out.append(Idea(idea.type, tuple(r.items()), idea.mode))
    return out


# ══════════════════════════════════════════════════════════════════════
# La greffe : la boucle du bot, avec une idée de plus
# ══════════════════════════════════════════════════════════════════════

def _hooks(idea: Idea, p: ts.TrendParams, pos: Dict[Any, int]) -> Optional[ts.BacktestHooks]:
    """Les crochets de la boucle du bot pour cette idée (aucun pour un
    réglage qui est un paramètre du bot)."""
    e, q = idea.element, dict(idea.params)
    if idea.mode == "filtre":
        return ts.BacktestHooks(choose=lambda i, snap: {a: s for a, s in snap.items() if rejeu.condition(e, s)})
    if idea.mode == "porte":
        # entry_signal compare la clôture au plus haut des 30 jours : ce niveau
        # passe sous la clôture quand la condition de la source est vraie.
        return ts.BacktestHooks(choose=lambda i, snap: {
            a: dict(s, prior_high=s["close"] * 0.5) if rejeu.condition(e, s) else s for a, s in snap.items()})
    if idea.type == "stop_pourcentage":
        # Le stop du bot vaut clôture − init_stop_atr × volatilité : la
        # volatilité lue à l'achat est celle qui le place à ce pourcentage.
        k = q["pourcent"] / 100 / p.init_stop_atr
        return ts.BacktestHooks(choose=lambda i, snap: {
            a: dict(s, vol=s["close"] * k) if ts._finite(s.get("vol")) else s for a, s in snap.items()})
    if idea.type == "objectif_r":
        return ts.BacktestHooks(take_profit=(q["multiple"], 0.5 if idea.mode == "moitie" else 1.0))
    if idea.mode == "vente":
        def sell(i: int, holdings: Dict[str, ts.Holding], snap: Dict[str, Dict[str, float]]) -> List[Tuple[str, str]]:
            out = []
            for a, h in holdings.items():
                s = snap[a]
                if not ts._finite(s.get("close")):
                    continue
                if idea.type == "suiveur_pourcentage":
                    h.stop = max(h.stop, h.high * (1 - q["pourcent"] / 100))
                    continue
                state = {"entry": h.entry, "qty": h.qty, "risk": h.risk_quote, "i0": pos[h.entry_date],
                         "high": h.high, "stop": h.stop}
                why = rejeu.exit_reason(e, state, s, i)
                if why:
                    out.append((a, why))
            return out
        return ts.BacktestHooks(sell=sell)
    return None


class Bench:
    """Le banc d'essai : la boucle du bot (ts.backtest) sur ses données, avec
    ou sans une idée ; chaque rejeu est gardé en mémoire. `None` : la règle
    du bot. A la forme qu'attendent les épreuves de l'évolution encadrée
    (equity, crises)."""

    def __init__(self, market: rejeu.Market):
        self.market = market
        self.close, self.volume, self.p = market.close, market.volume, market.p
        self.periods = market.periods[:2]
        self.unseen = market.periods[2] if len(market.periods) > 2 else None
        self.start, self.end = self.periods[0][1], self.periods[1][2]
        first, last = self.close.index[0], self.close.index[-1]
        self.crises = [c for c in evolution.CRISES if pd.Timestamp(c[1], tz="UTC") >= first
                       and pd.Timestamp(c[2], tz="UTC") <= last]
        self.pos = {d: i for i, d in enumerate(self.close.index)}
        self._pre: Dict[Any, Any] = {}
        self._memo: Dict[Any, ts.PortfolioResult] = {}

    def params(self, idea: Optional[Idea]) -> ts.TrendParams:
        """Les paramètres du bot, un réglage remplacé par celui de l'idée."""
        if idea is None or idea.mode != "reglage":
            return self.p
        q = dict(idea.params)
        change = {"cassure": lambda: {"breakout_n": int(q["jours"])},
                  "stop_volatilite": lambda: {"init_stop_atr": q["multiple"]},
                  "suiveur_volatilite": lambda: {"trail_atr": q["multiple"]}}.get(idea.type, dict)()
        return dataclasses.replace(self.p, **change)

    def _indicators(self, idea: Optional[Idea], p: ts.TrendParams) -> Any:
        """Indicateurs du bot, et ceux de l'idée (connus à la clôture)."""
        base = ("bot", p.breakout_n)
        if base not in self._pre:
            self._pre[base] = ts.precompute(self.close, self.volume, p)
        cols, reg = self._pre[base]
        e = idea.element if idea is not None else None
        extra = rejeu.needs({"entree": [e], "sortie": []}) if e is not None and idea is not None \
            and idea.mode != "reglage" else []
        if not extra:
            return cols, reg
        for name in extra:
            if name not in self._pre:
                self._pre[name] = {a: rejeu.column(self.close[a].astype(float), name, self.volume.get(a)).values
                                   for a in cols}
        return {a: dict(c, **{n: self._pre[n][a] for n in extra}) for a, c in cols.items()}, reg

    def run(self, idea: Optional[Idea], start: str, end: str, stress: bool = False,
            without: str = "") -> ts.PortfolioResult:
        """Un rejeu : période, frais doublés ou non, sans une crypto ou non."""
        key = (idea.key if idea else "", start, end, stress, without)
        if key not in self._memo:
            p = self.params(idea)
            pre = self._indicators(idea, p)
            if stress:
                p = rejeu.stressed(p)
            universe = [a for a in pre[0] if a != without] if without else None
            self._memo[key] = ts.backtest(self.close, self.volume, p, start, end, universe=universe, pre=pre,
                                          hooks=_hooks(idea, p, self.pos) if idea else None)
        return self._memo[key]

    def period(self, idea: Optional[Idea], k: int, stress: bool = False, without: str = "") -> Dict[str, float]:
        """Les mesures sur la k-ième époque (0 : 2018-2022, 1 : depuis 2023)."""
        _name, a, b = self.periods[k]
        return self.run(idea, a, b, stress, without).metrics

    def equity(self, idea: Optional[Idea]) -> pd.Series:
        """La courbe entière, de 2018 à la fin des données."""
        return self.run(idea, self.start, self.end).equity


# ══════════════════════════════════════════════════════════════════════
# Les épreuves (écrites avant toute mesure)
# ══════════════════════════════════════════════════════════════════════

def margin(tried: int) -> float:
    """La marge exigée sur le Calmar, selon le nombre d'idées essayées."""
    for most, level in zip(TRIED, evolution.LEVELS):
        if tried <= most:
            return level.margin
    return evolution.LEVELS[-1].margin


def _calmar(m: Dict[str, float]) -> float:
    v = m.get("calmar")
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else -math.inf


def trial_trades(b: Bench, idea: Idea, tried: int) -> Trial:
    n = [int(b.period(idea, k).get("trades", 0)) for k in (0, 1)]
    return ("Assez de trades", min(n) >= MIN_TRADES,
            f"{n[0]} sur {b.periods[0][0]}, {n[1]} {b.periods[1][0]} (au moins {MIN_TRADES})")


def trial_epochs(b: Bench, idea: Idea, tried: int) -> Trial:
    more, ok, parts = margin(tried), True, []
    for k, (name, *_r) in enumerate(b.periods):
        c, n = b.period(None, k), b.period(idea, k)
        need = c["calmar"] + more * abs(c["calmar"])
        ok = ok and _calmar(n) >= need and (c["cagr_pct"] <= 0
                                            or n["cagr_pct"] >= evolution.MIN_CAGR_KEEP * c["cagr_pct"])
        parts.append(f"{name} : Calmar {fr(n['calmar'])} contre {fr(c['calmar'])} (exigé {fr(need)}), "
                     f"{fr(n['cagr_pct'], '+.1f')} % par an contre {fr(c['cagr_pct'], '+.1f')} %")
    return "Deux époques", ok, " ; ".join(parts)


def trial_costs(b: Bench, idea: Idea, tried: int) -> Trial:
    ok, parts = True, []
    for k, (name, *_r) in enumerate(b.periods):
        c, n = b.period(None, k, stress=True), b.period(idea, k, stress=True)
        ok = ok and _calmar(n) > _calmar(c)
        parts.append(f"{name} : Calmar {fr(n['calmar'])} contre {fr(c['calmar'])}")
    return "Frais doublés", ok, " ; ".join(parts)


def trial_crises(b: Bench, idea: Idea, tried: int) -> Trial:
    _name, ok, detail = evolution.trial_riddles(b, None, idea, evolution.LEVELS[0])     # type: ignore[arg-type]
    return "Crises passées", ok, detail


def trial_plateau(b: Bench, idea: Idea, tried: int) -> Trial:
    near, weak = neighbours(idea), []
    for nb in near:
        if any(_calmar(b.period(nb, k)) < evolution.PLATEAU_KEEP * _calmar(b.period(None, k)) for k in (0, 1)):
            weak.append(nb.text)
    return ("Plateau", not weak, f"{len(near) - len(weak)} voisin(s) solide(s) sur {len(near)}"
            + (f" (fragiles : {' ; '.join(weak)})" if weak else ""))


def helped_most(b: Bench, idea: Idea) -> str:
    """La crypto à qui l'idée doit le plus : le plus grand gain en R, sur les
    deux époques, entre l'idée et la règle."""
    gain: Dict[str, float] = {}
    for k in (0, 1):
        _n, start, end = b.periods[k]
        for who, sign in ((idea, 1), (None, -1)):
            for t in b.run(who, start, end).trades:
                gain[t["asset"]] = gain.get(t["asset"], 0.0) + sign * float(t["r"])
    return max(sorted(gain), key=lambda a: gain[a]) if gain else ""


def trial_without_best(b: Bench, idea: Idea, tried: int) -> Trial:
    asset = helped_most(b, idea)
    if not asset:
        return "Sans sa meilleure crypto", False, "aucun trade"
    ok, parts = True, []
    for k, (name, *_r) in enumerate(b.periods):
        c, n = b.period(None, k, without=asset), b.period(idea, k, without=asset)
        ok = ok and _calmar(n) > _calmar(c)
        parts.append(f"{name} : Calmar {fr(n['calmar'])} contre {fr(c['calmar'])}")
    return "Sans sa meilleure crypto", ok, f"sans {asset.upper()}, " + " ; ".join(parts)


def paired(ref: pd.Series, new: pd.Series, sims: int = SIMS, block: int = BLOCK, seed: int = 7) -> float:
    """Part (en %) des histoires rejouées où la seconde courbe a le meilleur
    Calmar : les mêmes blocs de jours sont tirés pour les deux."""
    r = pd.concat([ref.pct_change(), new.pct_change()], axis=1).dropna().values
    n = len(r)
    if n <= block:
        return 0.0
    rng = np.random.default_rng(seed)
    better = 0
    for done in range(0, sims, 250):                   # par lots : la mémoire de ce PC
        size = min(250, sims - done)
        starts = rng.integers(0, n - block + 1, size=(size, math.ceil(n / block)))
        at = (starts[..., None] + np.arange(block)).reshape(size, -1)[:, :n]
        curve = np.cumprod(1 + r[at], axis=1)
        peak = np.maximum(np.maximum.accumulate(curve, axis=1), 1.0)
        fall = np.maximum((1 - curve / peak).max(axis=1), 1e-9)
        calmar = (np.maximum(curve[:, -1], 1e-12) ** (365.25 / n) - 1) / fall
        better += int((calmar[:, 1] > calmar[:, 0]).sum())
    return better / sims * 100


def trial_paired(b: Bench, idea: Idea, tried: int) -> Trial:
    share = paired(b.equity(None), b.equity(idea))
    return ("Tirages appariés", share >= PAIRED,
            f"meilleur Calmar dans {fr(share, '.0f')} % des {fr(SIMS, '.0f')} histoires rejouées (exigé {fr(PAIRED, '.0f')} %)")


def trial_luck(b: Bench, idea: Idea, tried: int) -> Trial:
    _name, ok, detail = evolution.trial_luck(b, None, idea, evolution.LEVELS[0])        # type: ignore[arg-type]
    return "Hasard", ok, detail


FIRST: Tuple[Callable[[Bench, Idea, int], Trial], ...] = (trial_trades, trial_epochs)
THEN: Tuple[Callable[[Bench, Idea, int], Trial], ...] = (trial_costs, trial_crises, trial_plateau, trial_without_best,
                                                         trial_paired, trial_luck)


def closeness(b: Bench, idea: Idea, tried: int) -> float:
    """À quel point l'idée approche de la première exigence (1 : atteinte),
    sur sa moins bonne époque."""
    out = []
    for k in (0, 1):
        c = b.period(None, k)["calmar"]
        need = c + margin(tried) * abs(c)
        out.append(_calmar(b.period(idea, k)) / need if need > 0 else 0.0)
    return min(out)


def examine(b: Bench, idea: Idea, tried: int) -> Dict[str, Any]:
    """L'améliorateur puis le statisticien sur une idée. Les six dernières
    épreuves, plus longues, ne sont passées que par une idée qui réussit les
    deux premières ; elle les passe alors toutes, pour une fiche complète."""
    trials = [t(b, idea, tried) for t in FIRST]
    same = all(b.period(idea, k) == b.period(None, k) for k in (0, 1))
    if not same and all(t[1] for t in trials):
        trials += [t(b, idea, tried) for t in THEN]
    failed = [t for t in trials if not t[1]]
    code = "sans_effet" if same else "trop_peu" if not trials[0][1] else "ecartee" if failed else "a_etudier"
    out: Dict[str, Any] = {
        "cle": idea.key, "texte": idea.text, "type": idea.type, "mode": idea.mode, "params": dict(idea.params),
        "code": code, "proche": round(closeness(b, idea, tried), 4), "essayees": tried,
        "raison": ("elle ne change aucun trade du bot" if same else "réussit toutes les épreuves" if not failed
                   else f"épreuve « {failed[0][0]} » ratée"),
        "epreuves": [{"nom": n, "ok": bool(ok), "detail": d} for n, ok, d in trials],
        "periodes": {name: rejeu.summary(b.period(idea, k), start, end)
                     for k, (name, start, end) in enumerate(b.periods)},
        "frais_doubles": {name: rejeu.summary(b.period(idea, k, stress=True), start, end)
                          for k, (name, start, end) in enumerate(b.periods)}}
    if b.unseen is not None:
        name, start, end = b.unseen
        out["periodes"][name] = rejeu.summary(b.run(idea, start, end).metrics, start, end)
    return out


# ══════════════════════════════════════════════════════════════════════
# La mémoire des idées
# ══════════════════════════════════════════════════════════════════════

class Memory:
    """Les idées déjà essayées, leurs sources et leurs résultats. Tout est
    remesuré si les données, la règle du bot ou les épreuves changent."""

    def __init__(self, folder: str):
        self.path = os.path.join(folder, MEMORY)

    def load(self) -> Dict[str, Any]:
        d = autonomy.read_to_rewrite(self.path)
        return d if isinstance(d.get("idees"), dict) else {"idees": {}}

    @staticmethod
    def stamp(b: Bench) -> Dict[str, Any]:
        """Ce dont dépendent les résultats : épreuves, données, règle."""
        return {"version": VERSION, "donnees": b.end, "cryptos": len(b.close.columns),
                "regle": repr(dataclasses.astuple(b.p))}

    def save(self, d: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        autonomy.write_json(self.path, rejeu.jsonable(d))

    def forget(self, source: str) -> None:
        """Une source retirée de la bibliothèque : ses idées restent essayées
        (elles comptent pour la marge), sans son nom."""
        d = self.load()
        mine = [r for r in d["idees"].values() if any(s.get("id") == source for s in r.get("sources") or [])]
        for r in mine:
            r["sources"] = [s for s in r["sources"] if s.get("id") != source]
        if mine:
            self.save(d)

    def tried(self, more: Sequence[Idea] = ()) -> int:
        """Combien d'idées ont été essayées sur ces données : celles des
        sources, les classiques, et `more`. La marge exigée en dépend."""
        return len(set(self.load()["idees"]) | {idea.key for idea in classics()} | {idea.key for idea in more})

    def items(self) -> List[Dict[str, Any]]:
        """Les idées essayées, la plus proche de l'exigence d'abord."""
        return sorted(self.load()["idees"].values(), key=lambda r: (r.get("code") != "a_etudier", -(r.get("proche") or 0)))


def improve(elements: Sequence[Dict[str, Any]], b: Bench, memory: Memory, source: Dict[str, str], today: str,
            tell: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Les idées d'une source (MOST au plus, les premières dites), greffées
    une à une sur la règle du bot : résultats (repris de la mémoire quand rien
    n'a changé), marge exigée et verdict. Écrit la mémoire après chaque idée :
    une coupure ne perd rien."""
    every = ideas_of(elements)
    mine = every[:MOST]
    d = memory.load()
    stamp = Memory.stamp(b)
    if d.get("mesure") != stamp:                       # données, règle ou épreuves changées : à remesurer
        for r in d["idees"].values():
            r["a_refaire"] = True
        d["mesure"] = stamp
    known, tried = d["idees"], memory.tried([idea for idea, _el in mine])
    # Une idée retenue sous une marge plus faible est jugée de nouveau.
    for r in known.values():
        if r.get("code") == "a_etudier" and margin(tried) > margin(int(r.get("essayees") or 0)):
            r["a_refaire"] = True
    results, fresh = [], 0
    for k, (idea, el) in enumerate(mine):
        old = known.get(idea.key)
        if old is None or old.get("a_refaire") or not old.get("epreuves"):
            if tell is not None:
                tell(f"idée {k + 1} sur {len(mine)} : {idea.text}")
            new = examine(b, idea, tried)
            new["sources"] = (old or {}).get("sources", [])
            new["premiere"] = (old or {}).get("premiere") or today
            new["mesuree"] = today
            fresh += old is None
            old = new
        if not any(s.get("id") == source["id"] for s in old["sources"]):
            old["sources"].append({"id": source["id"], "nom": source["nom"], "date": today})
        known[idea.key] = old
        memory.save(d)
        results.append(dict(old, dit=dict(el.get("dit") or {})))
    results.sort(key=lambda r: (r["code"] != "a_etudier", -r["proche"]))
    reference = {name: rejeu.summary(b.period(None, k), start, end) for k, (name, start, end) in enumerate(b.periods)}
    if b.unseen is not None:
        name, start, end = b.unseen
        reference[name] = rejeu.summary(b.run(None, start, end).metrics, start, end)
    return {"essais": results, "nouvelles": fresh, "laissees": len(every) - len(mine), "essayees": tried,
            "marge": margin(tried) * 100, "reference": reference, "verdict": verdict(results)}


def verdict(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Ce que les greffes d'une source apprennent sur la règle du bot."""
    if not results:
        return {"code": "aucune_idee", "texte": "Aucune idée à greffer : la source ne dit aucune règle testable que le "
                "bot n'applique pas déjà."}
    good = [r for r in results if r["code"] == "a_etudier"]
    if good:
        return {"code": "a_etudier", "texte": f"À étudier : {len(good)} idée(s) sur {len(results)} améliore(nt) la règle "
                f"du bot à toutes les épreuves (« {good[0]['texte']} »). Ce n'est pas une garantie de gain : l'étude "
                "reproductible, puis votre accord, restent nécessaires avant tout changement."}
    best = results[0]
    end = f"« {best['texte']} » ({best['raison']})."
    if len(results) == 1:
        return {"code": "regle_tient", "texte": "La règle du bot tient : l'idée essayée ne l'améliore pas à toutes les "
                                                f"épreuves : {end}"}
    return {"code": "regle_tient", "texte": f"La règle du bot tient : aucune des {len(results)} idées essayées ne "
                                            f"l'améliore à toutes les épreuves. La plus proche : {end}"}


# ══════════════════════════════════════════════════════════════════════
# Le suivi en argent fictif : les jours que l'étude n'a pas vus
# ══════════════════════════════════════════════════════════════════════

def follow(memory: Memory, close: Optional[pd.DataFrame], volume: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    """Chaque idée « à étudier », rejouée depuis le lendemain des données de
    son étude, face à la règle du bot et à BTC conservé : des jours que
    personne n'avait vus. `close`, `volume` : l'historique à jour du bot
    (data_evolution, lu sans être rafraîchi). Information seulement."""
    d = memory.load()
    seen = str((d.get("mesure") or {}).get("donnees") or "")
    good = [r for r in d["idees"].values() if r.get("code") == "a_etudier" and not r.get("a_refaire")]
    if close is None or volume is None or not good or not seen:
        return []
    start = (pd.Timestamp(seen) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    end = close.index[-1].strftime("%Y-%m-%d")
    days = (pd.Timestamp(end) - pd.Timestamp(start)).days + 1
    if days < 2:
        return []
    p = ts.TrendParams()
    b = Bench(rejeu.Market(close, volume.reindex(close.index), p, ts.btc_regime(close["btc"], p).values,
                        [("suivi", start, end), ("suivi", start, end)], {}))
    rule = b.run(None, start, end).metrics.get("total_return_pct")
    btc = ts.buy_and_hold(close, ["btc"], start, end).get("total_return_pct")
    out = []
    for r in good:
        got = b.run(parse(r["cle"]), start, end).metrics.get("total_return_pct")
        out.append({"cle": r["cle"], "texte": r["texte"], "depuis": start, "jours": days, "idee": got, "regle": rule,
                    "btc": btc, "assez": days >= SHADOW_DAYS,
                    "tient": got is not None and rule is not None and got >= rule - evolution.PROBATION_TOL})
    return rejeu.jsonable(out)


def render(imp: Dict[str, Any]) -> List[str]:
    """Les greffes en texte (leçon du bot, terminal)."""
    out = ["Idées greffées sur la règle du bot, une à la fois :"]
    ref = imp.get("reference") or {}
    if ref:
        out.append("- règle du bot : " + " ; ".join(f"{n} {rejeu.cell(r)}" for n, r in ref.items()))
    for r in imp.get("essais") or []:
        usual = [k for k, ok in (r.get("dit") or {}).items() if not ok]
        extra = f" [valeur usuelle : {', '.join(usual)}]" if usual else ""
        out.append(f"- {r['texte']}{extra} : " + " ; ".join(f"{n} {rejeu.cell(x)}" for n, x in r["periodes"].items())
                   + f". {r['raison'][:1].upper()}{r['raison'][1:]}.")
    out.append(f"{imp.get('essayees', 0)} idée(s) essayée(s) en tout : marge exigée sur le Calmar de "
               f"{fr(imp.get('marge', 0), '.0f')} %.")
    out.append("Verdict sur la règle du bot : " + (imp.get("verdict") or {}).get("texte", ""))
    return out


def when(d: Dict[str, Any]) -> str:
    """« données jusqu'au 22/11/2026 » : la date des mesures en mémoire."""
    seen = (d.get("mesure") or {}).get("donnees")
    return f"données jusqu'au {jour(seen)}" if seen else ""
