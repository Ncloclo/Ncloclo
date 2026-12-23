"""Outils communs aux tests des agents d'étude (trendguard/etude*.py) : des
sources inventées, un marché inventé, et les passages d'une vraie vidéo."""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd

from trendguard import etude_briques as briques
from trendguard import etude_contradicteur as contradicteur
from trendguard import etude_lecture as lecture
from trendguard import etude_regles as regles

FR = """[langue reconnue : fr]
[00:00:05] Bonjour, aujourd'hui je vous montre ma stratégie sur le graphique journalier.
[00:01:10] J'achète quand le prix casse le plus haut des 20 derniers jours
[00:01:30] et que la moyenne mobile 50 est au-dessus de la moyenne mobile 200.
[00:02:00] Mon stop loss est à 2 fois l'ATR sous mon entrée.
[00:02:40] Je vends quand le prix clôture sous le plus bas des 10 derniers jours.
[00:03:10] Je risque 1 % de mon capital par trade, pas plus. Rien n'est garanti.
"""
EN = """[langue reconnue : en]
[00:00:03] This RSI strategy has a 95% win rate, guaranteed profits.
[00:00:40] Buy when the RSI 2 drops below 10 and price is above the 200-day moving average.
[00:01:20] Sell when the close is back above the 5-day moving average.
[00:02:00] I trade it on the 15 minute chart with 10x leverage.
[00:02:30] If it goes against you, double your position.
"""
DOC = """J'achète quand le prix casse le plus haut des 20 derniers jours
et que la moyenne mobile 50 est au-dessus de la moyenne mobile 200.
Je vends sous le plus bas des 10 derniers jours."""
RECIPE = "Faites revenir les oignons dix minutes.\nAjoutez le riz, puis le bouillon.\nServez chaud."


def synthetic(seed=7, names=("btc", "eth", "xrp", "doge")):
    """Un marché inventé de 2017 à la fin de 2026 : les périodes des études
    du bot (2018-2022, depuis 2023, jamais vue) y sont toutes."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2017-01-01", "2026-12-20", freq="D", tz="UTC")
    close = {}
    for k, a in enumerate(names):
        drift = rng.normal(0.0004, 0.0006, len(idx) // 200 + 1).repeat(200)[: len(idx)]
        close[a] = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.035 + 0.005 * k, len(idx))))
    close = pd.DataFrame(close, index=idx)
    return close, pd.DataFrame(1e8, index=idx, columns=list(names))


def local_model(entree=(), sortie=(), remarques=(), auteur="suit", citation=""):
    """Un modèle local d'essai : à l'analyste, il répond ces règles ; au
    contradicteur, ce que l'auteur en fait. `demandes` : ce qu'il a reçu."""
    def ask(system, text):
        ask.demandes.append((system, text))
        if system == contradicteur.SYSTEM:
            return {"citation": citation, "auteur": auteur, "sens": "inconnu", "conditions": []}
        return {"entree": list(entree), "sortie": list(sortie), "remarques": list(remarques)}
    ask.demandes = []
    return ask


def add_media(lib, name, kind, text):
    """Un fichier de la bibliothèque déjà lu : `text`, sa transcription ou le
    texte lu dans l'image."""
    with open(lib.path("fichiers", "essai-" + name), "wb") as fh:
        fh.write(b"octets de " + name.encode("utf-8"))
    e = lib._new(name=name, kind=kind, file="essai-" + name, status="lu")
    return lib._update(e["id"], **lib._write_text(e["id"], text))


def ffmpeg(cmd, **kw):
    """Un FFmpeg d'essai : trois vues différentes, une par minute."""
    if "-skip_frame" in cmd:
        small = np.random.default_rng(1).integers(0, 255, (3, 36, 64), np.uint8)
        return SimpleNamespace(stdout=small.tobytes(), stderr=b"pts_time:0\npts_time:60\npts_time:120\n")
    return SimpleNamespace(stdout=b"image a " + cmd[cmd.index("-ss") + 1].encode(), stderr=b"")


def read(text):
    found, sig = regles.extract(lecture.lines_of(text))
    return {e["type"]: e for e in found}, found, sig


def brick(kind, line=0, **params):
    vals, ok = briques.checked(kind, params, {k: True for k in params})
    return {"type": kind, "params": vals, "dit": ok, "preuve": "", "ligne": line, "pos": 0, "par": "motifs",
            "note": "", "moment": None}


def kinds(text):
    found, _sig = regles.extract(lecture.lines_of("[00:00:05] " + text))
    return {f["type"]: f["params"] for f in found}


def found_in(text):
    """Les règles lues dans un texte (parole, page, tableau ou image), par genre."""
    found, _sig = regles.extract(lecture.lines_of(text))
    return {f["type"]: f for f in found}


def row(calmar, trades=40):
    return {"calmar": calmar, "trades": trades, "cagr": 10.0, "baisse_max": -10.0}


def results(c1, c2, s1, s2, trades=40):
    one = {"periodes": {"2018-2022": row(c1, trades), "depuis 2023": row(c2, trades)},
           "frais_doubles": {"2018-2022": row(s1, trades), "depuis 2023": row(s2, trades)}}
    return {"telle_quelle": one, "avec_regime": json.loads(json.dumps(one)), "frais": None}


# Extraits d'une vraie vidéo (offre et demande, en 5 minutes), essai du
# 22/12/2026 ; Whisper y entend « Skyrimward » pour « risk reward ».
REAL = """[langue reconnue : fr]
[00:00:34] Ça avec une précision chirurgicale,
[00:00:36] permettant d'obtenir de très bons ratios Skyrimward.
[00:03:11] Et pour identifier la structure de marché,
[00:03:13] je vais simplement observer les sommets et les creux.
[00:03:15] Dans une tendance haussière,
[00:03:16] on va généralement retrouver des sommets et des creux de plus en plus haut.
[00:03:30] Le premier, c'est le BOS.
[00:03:31] Breakout structure, c'est une cassure de structure
[00:03:34] qui vient confirmer une continuation de tendance.
[00:11:47] Si vous voulez être plutôt conservateur,
[00:11:48] vous pouvez simplement attendre
[00:11:50] que le marché vienne rejeter une fois, deux fois
[00:11:52] avec 2 à 3 bougies d'indécision
[00:11:54] à l'intérieur de votre zone,
[00:11:56] ici en 5 minutes timeframe
[00:11:57] et de préférence
[00:11:58] sur une session avec énormément de volatilité.
[00:12:18] Après, ma stratégie va être simple.
[00:12:19] Toujours chercher entre 3 à 5 euros sur Esquerryward
[00:12:22] full close sur ma position
[00:12:24] avec un stop loss assez serré
[00:12:26] juste au-dessus de ma bougie de réjection
[00:12:28] ou alors juste au-dessus de mon niveau de supply.
[00:13:38] Et avec ces différentes clôtures partielles,
[00:13:40] selon le setup et selon l'impulsion que j'obtiens,
[00:13:42] je cherche toujours généralement
[00:13:44] à obtenir un ratio risk & reward full close
[00:13:47] entre 3 à 5.
[00:17:27] Par exemple
[00:17:28] dans le cas d'un achat
[00:17:29] je veux rechercher
[00:17:30] un MSS haussier
[00:17:31] avant une cassure
[00:17:32] d'un sommet
[00:17:33] court terme significatif.
[00:19:10] Par exemple
[00:19:10] si je risque 1
[00:19:11] pour un objectif
[00:19:12] de 3.
[00:19:13] Alors je suis sur un ratio
[00:19:14] théorique
[00:19:14] de 1 pour 3.
"""


def real_lines():
    """Des passages de la vraie transcription (Whisper), tels quels, chacun
    jusqu'à une fin de phrase."""
    lines = lecture.lines_of(REAL) + [lecture.Line("00:12:23", "Stop:5,24(0,122）524,", "écran")]   # l'œil (RapidOCR)
    return lines, [lecture.norm_of(x) for x in lines]
