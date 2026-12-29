"""L'étude d'exemple des tests navigateur (tests/web/atelier.spec.js) : les
treize agents, les vrais, sur des sources inventées et sur le marché inventé
des tests Python. Les images et le modèle local sont simulés ; rien ne part
sur Internet.

- `vue` : ce que le serveur du panneau enverrait (etude.Analyzer.view) ;
- `textes` : tout ce que les agents peuvent écrire dans le panneau ; le
  navigateur vérifie, avec le vrai traducteur (i18n.js), que chacun a son
  anglais."""

import os
from types import SimpleNamespace

from commun_etude import DOC, EN, FR, RECIPE, add_media, brick, ffmpeg, results, row, synthetic

from panel import atelier, conseiller
from trendguard import (
    autonomy,
    etude,
    etude_agents,
    etude_aiguilleur,
    etude_oeil,
    evolution,
    greffes,
)
from trendguard import documents as doc
from trendguard import etude_alertes as alertes
from trendguard import etude_briques as briques
from trendguard import etude_contradicteur as contradicteur
from trendguard import etude_lecture as lecture
from trendguard import etude_motifs as motifs
from trendguard import etude_professeur as professeur
from trendguard import etude_regles as regles
from trendguard import etude_rejeu as rejeu
from trendguard.commun import strict_json

FLAGS = EN + "[00:03:00] Je risque 5 % de mon capital par trade.\n[00:03:10] Pas de stop.\n"
OUTSIDE = "[00:03:20] Je regarde aussi les zones d'offre et de demande, et le volume.\n"
FOUND = {"entree": [{"type": "cassure", "params": {"jours": 20}, "citation": "casse le plus haut des 20 derniers jours"},
                    {"type": "rsi_sous", "params": {"jours": 14, "seuil": 30}, "citation": "RSI sous 30"}],
         "sortie": [], "remarques": ["« achat en tendance »"]}
QUOTE = "Je vends quand le prix clôture sous le plus bas des 10 derniers jours"
STOP = "Mon stop loss est à 2 fois l'ATR sous mon entrée"
PERIODS = ("2018-2022", "depuis 2023")


def _simulate():
    """FFmpeg, RapidOCR et le modèle de vision, simulés ; PC sur secteur."""
    doc.tools = lambda env=None: {"ffmpeg": True, "ocr": True, "vision": True, "vision_model": "essai"}
    doc.ocr_text = lambda data: "Stop loss 2 ATR" if data.endswith(b"60.000") else ""
    doc.vision_text = lambda data, env, post, prompt: "Graphique journalier, moyenne mobile 200."
    etude.busy_pc = lambda: ""
    etude_agents.on_battery = lambda: False


def _ask(system, text):
    """Le modèle local : il lit deux règles, dont une inventée. Contradicteur,
    il confirme les règles, sauf la vente, qu'il attribue à d'autres traders
    (écartée), et le stop, qu'il dit absent du passage (lu par motifs : gardé,
    l'objection à côté)."""
    if system != contradicteur.SYSTEM:
        return FOUND
    rule = text.split("\n")[0]
    quote, author = ((QUOTE, "autrui") if "plus bas des 10" in rule else (STOP, "absente") if "stop initial" in rule
                     else ("", "suit"))
    return {"citation": quote, "auteur": author, "sens": "inconnu",
            "conditions": ["ma stratégie sur le graphique journalier"] if author == "suit" else []}


def _studies(folder, market, told):
    """Quatre études : un document, un audio plein d'alertes, une recette, une
    vidéo qui dit les mêmes règles que le document."""
    lib = doc.Library(folder, env={})

    class Desk(etude.Analyzer):
        def save(self, rep):                           # chaque pas des agents, aussi ceux qui ne durent pas
            told.update(s["detail"] for s in rep["steps"])
            told.update(rep["notes"])
            super().save(rep)
    desk = Desk(lib, loader=lambda: (market.close, market.volume), run=ffmpeg, ask=_ask)
    desk._market = market
    book = lib.add_text("Un livre", DOC)
    desk.analyze(book["id"])
    desk.ask = None                                    # sans modèle local
    desk.analyze(add_media(lib, "alertes.mp3", "audio", FLAGS)["id"])
    desk.analyze(lib.add_text("Risotto", RECIPE)["id"])
    desk.ask = lambda system, text: None               # modèle muet
    desk.analyze(add_media(lib, "muet.mp3", "audio", FR.replace("reconnue : fr", "reconnue : de"))["id"])
    desk.ask = _ask
    desk.analyze(add_media(lib, "ma-video.mp4", "video", FR + OUTSIDE)["id"])
    return desk


def _view(desk):
    """La vue du panneau, avec un suivi en argent fictif et une file en pause."""
    line = {"cle": "cassure:jours=20:reglage", "texte": "cassure de 20 jours au lieu de 30", "depuis": "2026-11-23", "jours": 120,
            "idee": 4.2, "regle": 3.1, "btc": -6.0, "assez": True, "tient": True}
    autonomy.write_json(os.path.join(desk.folder(), etude.FOLLOWED), {
        "jour": "2026-12-23", "lignes": [line, dict(line, idee=-2.0, tient=False), dict(line, jours=30, assez=False)]})
    view = desk.view()
    view["auto"] = {"on": True, "why": "le PC est sur batterie", "waiting": 2}
    return strict_json(view)


def _judged():
    """Chaque verdict du juge et de l'améliorateur."""
    ref = {p: row(1.0) for p in PERIODS}
    m = SimpleNamespace(periods=[(p, "", "") for p in PERIODS],
                        reference={"trendguard": ref, "trendguard_frais_doubles": ref})
    spec = {"entree": [brick("cassure", jours=20)], "sortie": []}
    out = [rejeu.judge(spec, r, m)["texte"] for r in (results(2, 2, 2, 2), results(0, 0, 0, 0), results(2, 2, 2, 2, trades=3))]
    out.append(rejeu.judge({"entree": [], "sortie": []}, None, None)["texte"])
    out += [t.split(" :")[0] for t in out]
    idea = {"texte": greffes.parse("rsi_sous:jours=14,seuil=30:porte").text, "raison": "épreuve « Plateau » ratée"}
    return out + [greffes.verdict(r)["texte"] for r in ([], [dict(idea, code="ecartee")], [dict(idea, code="a_etudier")])]


def _warned():
    """Chaque alerte du juge, et les notes du traducteur."""
    out = []
    for text, fees in ((FLAGS, 40.0), ("[00:00:05] Mon stop loss est à 0,5 % sous mon entrée, avec du levier, en 4h.", None),
                       ("[00:00:05] Je mets un petit stop, juste sous la mèche.", None),
                       ("J'achète quand le RSI passe sous 30.\nVoici la suite du cours.\n" + "Une phrase.\n" * 6
                        + "J'achète quand le RSI passe sous 20.\nJ'achète quand le RSI est au-dessus de 60.", None)):
        found, sig = regles.extract(lecture.lines_of(text))
        spec, dropped = rejeu.build_spec(regles.merge(found, []))
        w = {"distance_mediane": 1.0, "distance_serree": 1.0, "poids_median": fees, "poids_serre": fees} if fees else None
        out += [x for a in alertes.alerts(sig, spec, {"frais": w} if w else None) for x in (a["titre"], a["detail"])]
        out += [d["raison"] for d in dropped] + [e["note"] for e in spec["sortie"] if e["note"]]
    many = [brick(k, n, **{}) for n, k in enumerate(("cassure", "moyenne_au_dessus", "rsi_sous", "macd_haussier", "momentum_positif"))]
    return out + [d["raison"] for d in rejeu.build_spec(many)[1]]


def _tried(market):
    """Les huit épreuves, sur deux idées, qu'elles les réussissent ou non."""
    b, out = greffes.Bench(market), []
    for key in ("cassure:jours=20:reglage", "rsi_sous:jours=14,seuil=30:porte"):
        for trial in greffes.FIRST + greffes.THEN:
            name, ok, detail = trial(b, greffes.parse(key), 28)
            out += [name, detail, f"épreuve « {name} » ratée"]
    return out + [f"0/7 résolues ; ratées : {' ; '.join(f'{c[0]} : −9,0 % contre −2,0 %' for c in evolution.CRISES)}"]


def texts(desk, market, told):
    """Tout ce que les agents peuvent écrire dans le panneau."""
    out = set(told) | set(_judged()) | set(_warned()) | set(_tried(market))
    out |= {lb for _k, lb in etude_agents.STEPS} | set(rejeu.NOTES) | set(atelier.NOTES) | {etude_agents.OFF_TOPIC}
    out |= {briques.label({"type": k, "params": briques.checked(k, {}, {})[0]}) for k in briques.BRICKS}
    out.add(briques.label(brick("volume_fort", jours=20, fois=1.5)))
    out |= {idea.text for idea in greffes.classics()} | {why for _rx, why in briques.LOOSE.values()} | set(regles.WHY.values())
    for why in [w for _v, w in contradicteur.STANCES.values()] + [contradicteur.OTHER_SIDE]:
        out |= {why, f"contestée par le contradicteur : {why}"}
    out |= {name for name, _rx in professeur.OUTSIDE + professeur.MARKETS + motifs.CONCEPTS}
    out |= {etude_aiguilleur.Survey("", {n: 1 for n, _rx in motifs.CONCEPTS}, 2).text, etude_aiguilleur.Survey("", {}, 0).text}
    for rep in desk.reports():
        out |= {d["raison"] for d in rep["ecartees"]} | {p["nom"] for p in rep.get("fiche") or []}
        out |= {p["detail"] for p in rep.get("fiche") or []} | {r["raison"] for r in (rep.get("greffes") or {}).get("essais") or []}
    out |= {"le PC est sur batterie", "la mémoire du PC est presque pleine (0,4 Go libres)",
            "étude automatique arrêtée (TG_ATELIER_ETUDE=false)", "elle ne change aucun trade du bot", "réussit toutes les épreuves",
            "5 règle(s) confirmée(s), 1 contestée(s), 0 écartée(s), 2 sans avis"}
    lost = etude_oeil.Shot(b"", place="page 12").where, etude_oeil.Shot(b"", stamp="00:01:00").where
    out |= {f"{w} {what} : OSError" for w in lost for what in ("illisible", "non décrite")}
    good = [dict(r, code="a_etudier") for rep in desk.reports() for r in (rep.get("greffes") or {}).get("essais") or []][:2]
    ref = {p: row(1.0) for p in PERIODS}
    adv = conseiller.Advisor(SimpleNamespace(lib=desk.lib, env=lambda: {}))
    for p in adv.propose_study({"id": "a" * 12, "name": "ma-video.mp4", "greffes": {"essais": good, "reference": ref}}):
        out |= {p["title"], p["why"], p["advice"]}
    return sorted(t for t in out if t)


def build(folder):
    """L'exemple entier, dans un dossier vide, et le bureau des études (l'École
    d'exemple s'en sert : exemple_ecole.py)."""
    _simulate()
    market, told = rejeu.prepare(*synthetic()), set()
    desk = _studies(folder, market, told)
    return {"vue": _view(desk), "textes": texts(desk, market, told)}, desk
