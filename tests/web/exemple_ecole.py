"""L'École d'exemple des tests navigateur (tests/web/atelier.spec.js) : le vrai
apprenti (trendguard/assimilation.py), sur la bibliothèque de l'exemple des
études, un web et un modèle local simulés. Rien ne part sur Internet.

- `vue` : ce que le serveur du panneau enverrait (panel/atelier.py) ;
- `textes` : tout ce que l'École peut écrire dans le panneau ; le navigateur
  vérifie, avec le vrai traducteur (i18n.js), que chacun a son anglais."""

import os
import re
from types import SimpleNamespace

from commun_ecole import NOW, Web, course
from commun_sens import Net

from panel import atelier, conseiller
from trendguard import (
    assimilation,
    cadence,
    cours,
    cursus,
    documents,
    entrainement,
    examens,
    exercices,
    identification,
    modeles,
    programme,
    recoupement,
    toile,
    youtube,
)
from trendguard.commun import strict_json
from trendguard.enquete_sources import silence

HEAD = "Cours pour apprendre l'analyse des marchés : définition, exemple, puis exercice. "
RSI = HEAD + ("Le RSI est un indicateur qui mesure la vitesse des mouvements du prix. Un RSI au-dessus de 70 signale un marché suracheté. "
              "Le RSI donne toujours un signal fiable dans une forte tendance. L'inventeur du RSI habitait une maison bleue près du port.")
TAUGHT = ("Le RSI est un indicateur qui mesure la vitesse et l'ampleur des mouvements du prix.",
          "Un RSI au-dessus de 70 signale un marché suracheté, en dessous de 30 un marché survendu.",
          "Dans une forte tendance, le RSI donne souvent un signal trompeur, jamais fiable à lui seul.")
CRASH = HEAD + "Le krach de 1929 est une chute des actions américaines, suivie d'une longue crise bancaire et d'une hausse du chômage."
ORDERS = ("Tu dois créer le module de risque du marché. Construis les tests, implémente la stratégie, puis génère les contrats de données. "
          "Le code doit être typé. Livrables : fichiers à créer, workflow de la volatilité. ") * 3
NEWS = ("Paris, le 27 décembre 2026. La Bourse a terminé en hausse ce lundi, a annoncé Reuters. Selon les analystes, l'action a gagné 3 % "
        "hier après la publication des résultats trimestriels. La séance de mardi sera suivie de près par les marchés. ") * 2
SHEET = "date;ouverture;cloture;volume\n" + "\n".join(f"2026-11-{d:02d};{100 + d};{101 + d};{5000 + d}" for d in range(1, 29))
# De quoi reconnaître un sujet à deux mots de sa leçon, comme dans un vrai cours.
WORDS = ("marge coupon échéance dividende séance carnet notation inflation récolte stockage convexité garantie contrepartie arbitrage "
         "quorum validateur sommet couverture dépôt budget réserve quota pipeline raffinage mandat prospectus fiducie escompte").split()


# ══════════════════════════════════════════════════════════════════════
# Le modèle local et l'École, simulés
# ══════════════════════════════════════════════════════════════════════

def _model(env, prompt_id, system, text, limit=700):
    """Le modèle local : il résume, contrôle (une affirmation sur « toujours »
    est contredite, mots exacts à l'appui) et passe l'examen, mieux avec les
    cours du bot sous les yeux."""
    if prompt_id == "atelier.comprendre":
        said = [s for s in re.split(r"(?<=\.)\s+", text) if len(s) > 30 and "Cours pour" not in s]
        return {"resume": " ".join(said[:4]), "notions": ["vitesse des prix", "marché suracheté"], "nature": "cours",
                "questions": [{"q": "Que mesure le RSI ?", "r": "la vitesse des mouvements du prix"}]}
    if prompt_id == recoupement.PROMPT_ID:
        read = re.findall(r"(\d+)\. AFFIRMATION : (.*?)\nEXTRAIT : (.*?)(?=\n\n|\Z)", text, re.S)
        return {"avis": [{"n": int(n), "dit": "contredit" if "toujours" in claim else "rien", "citation": shown.split(" […] ")[0]}
                         for n, claim, shown in read]}
    names = re.findall(r"^([A-D])\. (.+)$", text, re.M)
    noted = next((x for x, name in names if f"({name})" in text), None)
    return {"reponse": noted or "ABCD"[len(text) % 4]}


class Pupil(assimilation.Learner):
    """Un apprenti dont tout ce qu'il écrit dans son journal est retenu."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.told = set()

    def note(self, st, text):
        self.told.add(text)
        super().note(st, text)


def _simulate():
    """Le modèle local, là et libre ; le reste du web, muet."""
    here = {"up": lambda env: True, "resting": lambda env, now: None, "guest": lambda env: False,
            "gives_way": lambda env: False, "spoken_to": lambda: False, "local_json": _model}
    for name, value in here.items():
        setattr(assimilation, name, value)
    recoupement.local_json = examens.local_json = _model
    modeles.local_provider = lambda env=None: SimpleNamespace(name="local", label="Modèle local")


def _taught(lr, st):
    """Une partie du programme déjà étudiée, inégale selon les matières ; un
    cours sur trois répond mal à sa question d'examen."""
    shares = dict(zip(programme.MATTERS, (1.0, 0.6, 0.5, 0.45, 0.7, 0.4, 0.55, 0.8)))
    for m, (matter, share) in enumerate(shares.items()):
        mine = [s for s in programme.SUBJECTS if s.matter == matter and s.level == "Licence"]
        for k, s in enumerate(mine[:max(examens.FEWEST + 1, round(share * len(mine)))]):
            pair, asked = (f"{WORDS[n % len(WORDS)]} et {WORDS[(n + 9 + m) % len(WORDS)]}" for n in (k, k + (k % 3 == 0)))
            c = course(s.fr, [f"{s.fr} se comprend par {pair}, regardés ensemble à chaque séance."],
                       [f"Les analystes regardent {s.fr} à travers {asked} avant toute décision."], matter=matter, key=cursus.key(s.fr))
            cours.save(lr.lib.root, c)
            lr.lib.add_course(c["fr"], cours.text(c), cours.page(c), matter)
            cursus.note(st.setdefault("cursus", {}), c["key"], NOW, 3)
    c = course("RSI", TAUGHT, key=cursus.key("RSI"))
    cours.save(lr.lib.root, c)
    lr.lib.add_course(c["fr"], cours.text(c), cours.page(c), "Trading")
    cursus.extend(st["cursus"], ["Prime de terme"], "Obligations", level="Doctorat")


def _contents(lib, folder):
    """Vos contenus : un de chaque nature, et une leçon."""
    path = os.path.join(folder, "cours.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write(SHEET)
    e = lib.add_file(path, "cours.csv")
    lib.process(e["id"])
    lib.add_text("Le RSI expliqué", RSI)
    lib.add_text("Le krach de 1929", CRASH)
    for name in ("PROMPT ÉTAPE 11 _ RISK ENGINE", "PROMPT ÉTAPE 71 _ RISQUE", "Consignes pour l'assistant"):
        lib.add_text(name, ORDERS + name)
    lib.add_text("Dépêche du lundi", NEWS)
    lib.add_lesson("Quelle est la distance du stop de TrendGuard ?", "Trois fois la volatilité du jour, jamais moins.")


def _exam_season(lr, st):
    """Chaque matière passe son examen, deux semaines de suite."""
    clock = lr.clock
    for week in (0, 1):
        lr.clock = lambda week=week: NOW + week * examens.EVERY + 60
        while (said := lr.examine(st)):
            lr.note(st, said)
    lr.clock = clock


def _trained(lr, st):
    """Le bot s'entraîne sur ces cours : un réseau simulé, les questions d'un
    modèle local simulé, et des seuils à la taille de l'exemple."""
    entrainement.ENOUGH, entrainement.SUBJECTS = 40, 10
    entrainement.writer = lambda env: exercices.Writer("essai", lambda text: {
        "fr": [f"Que faut-il savoir de {' '.join(text.split('PHRASE : ')[1].split()[4:9])} au juste ?"]})
    lr.trainer = entrainement.Trainer(lr.lib, Net(), lr.clock, lambda: 0.0)
    for _ in range(3):
        lr.note(st, lr.practise(st))


# ══════════════════════════════════════════════════════════════════════
# Ce qui peut s'écrire
# ══════════════════════════════════════════════════════════════════════

def _silent(url, *more):
    raise TimeoutError(url)


def _troubles(folder, lr, st):
    """Ce que dit le journal quand le web, une IA ou le PC fait défaut."""
    out, e = set(), next(x for x in lr.own() if x["name"] == "Le RSI expliqué")
    good, model, web = lr.fetch, assimilation.local_json, lr.web
    lr.fetch, lr.web = _silent, toile.Toile(folder, lr.env, get=_silent, post=_silent, sleep=lambda s: None)
    out |= {lr.study(st), lr.research(st, e)}
    lr.fetch, lr.web = Web(empty=True), None
    out.add(lr.study(st))
    lr.fetch, lr.web = good, web
    assimilation.local_json = lambda *a, **kw: None                          # trop lent : le modèle ne rend rien
    out |= {lr.understand(st, e), recoupement.said("Le RSI expliqué", {"rows": [], "model": False})}
    fresh = lr.lib.add_text("Un texte de plus", CRASH + " Les banques ont fermé leurs guichets pendant des semaines.")
    out.add(lr.understand(st, fresh))
    lr.lib.remove(fresh["id"])
    assimilation.local_json = model
    for step in ("programme", "lecture", "recherche", "questions aux IA", "contrôle", "exercices", "examen", "entraînement"):
        out |= {f"{step} en échec : {why}" for why in ("délai dépassé", "réseau injoignable", "données illisibles (format inattendu)")}
    out |= {f"apprentissage en panne : {why}" for why in ("OSError : disque plein", "réseau injoignable")}
    out |= {f"recherche de « RSI » reportée à demain ({why})" for why in (assimilation.DAY_IS_FULL, "YouTube sans réponse")}
    out |= {"cherché « RSI / Relative strength index » : 4 trouvaille(s)", "interrogé 2 IA sur « rsi, tendance »",
            "Claude injoignable : clé API refusée", "budget du jour atteint (1,00 $) : Claude, GPT en pause jusqu'à demain",
            "12 trouvaille(s) du web hors sujet retirée(s)", "exercices : 12 réussi(s), 3 raté(s)"}
    out |= {"12 texte(s) lu(s) par le sens ; 30 question(s) d'exercice écrite(s) sur 11 phrase(s)",
            "entraîné sur 299 questions : 222 bonnes réponses sur 395, contre 192 avant ; couche gardée",
            *(f"entraîné sur 299 questions : 222 bonnes réponses sur 395, contre 192 avant ; {way} ; couche gardée" for way in entrainement.EXERCISES.values()),
            "Les exercices du modèle local l'améliorent : ils ont servi.",
            "Les exercices du modèle local, essayés aussi, ne l'amélioraient pas : cette couche s'en passe.",
            "entraîné sur 299 questions : 190 bonnes réponses sur 395, contre 192 avant ; pas mieux, couche écartée"}
    out |= {f"Le téléchargement a échoué ({why}). Rien d'incomplet n'est gardé : vous pouvez recommencer." for why in (
        "délai dépassé", "réseau injoignable", "écriture impossible", "reçu incomplet ou différent de celui qui a été essayé ; rien n'est gardé")}
    out |= {f"programme : « RSI » sera repris ({why})" for why in (
        "pas de réponse à temps", "en panne (OSError)",
        silence("YouTube", youtube.Unavailable("panne", "YouTube ne répond pas (réseau injoignable)."))[0])}
    return out


def _read_how():
    """Comment chaque famille de fichiers a été lue, ou ce qui manque pour la
    lire : les vrais messages de documents.extract, ses outils simulés."""
    keep = {n: getattr(documents, n) for n in ("tools", "read_text_file", "html_text", "office_text", "pdf_text", "ocr_text", "vision_text",
                                               "media_text")}
    full = {"pdf": True, "ocr": True, "vision": True, "vision_model": "essai", "whisper": True, "whisper_model": "small", "ffmpeg": True}
    pages = {"scannees": 0, "texte": 3, "lues": 0}
    out = {"aucun texte trouvé", "page scannée 3 sur 12", *documents.KIND_FR.values(), "git est introuvable sur ce PC",
           "le dossier du bot n'est pas un dépôt git"}

    def read(kind, name="x", **changed):
        documents.tools = lambda env=None: {**full, **changed}
        try:
            out.add(documents.extract(name, kind, {})[1])
        except documents.MissingTool as e:
            out.add(str(e))
    for name in keep:
        setattr(documents, name, lambda *a, **kw: "du texte")
    for kind in ("texte", "page", "document", "image", "audio", "zzz"):
        read(kind)
    read("texte", "vieux.doc")
    read("image", ocr=False, vision=False)
    read("audio", whisper=False)
    read("audio", ffmpeg=False)
    read("pdf", pdf=False)
    for text, counts, ocr in (("a", {}, True), ("", {"scannees": 9}, False), ("a", {"scannees": 9}, False), ("a", {"scannees": 9, "lues": 9}, True),
                              ("a", {"scannees": 400, "lues": documents.SCAN_PAGES}, True)):
        documents.pdf_text = lambda *a, text=text, counts=counts, **kw: (text, {**pages, **counts})
        read("pdf", ocr=ocr)
    documents.read_text_file = lambda path: "\x00" * 50
    read("autre")
    for name, value in keep.items():
        setattr(documents, name, value)
    return out


def _paces():
    return {why for power, idle in ((None, 0.0), ({"ac": False}, 0.0), ({"ac": True}, 1e6))
            for _rest, why in [cadence.pace(1.0, power, idle)]}


def _proposed(lr):
    """Les propositions de l'École au Conseiller."""
    out = set()
    found = course("Prime de terme", ["La prime de terme rémunère le risque de taux."], matter="Obligations",
                   level="Approfondissements", key=cursus.key("Prime de terme"))
    part = found["parts"][0]
    found["parts"] = [dict(part, id=f"p{k}", voices=2) for k in range(cours.SOLID)]
    cours.save(lr.lib.root, found)
    adv = conseiller.Advisor(lr, None)
    adv._school(lambda kind, title, why, advice, *rest, **kw: out.update((kind, title, why, advice)))
    return {x for x in out if not x.startswith("PROMPT")}                    # les noms de vos consignes restent tels quels


def _replies(page, lr):
    """Ce que répond la page quand vous dites ce qu'est un contenu, et pourquoi
    son éditeur est fermé."""
    first = lr.own()[0]
    out = {page.atelier_nature({"id": first["id"], "nature": "cours"})["message"],
           page.atelier_nature({"id": first["id"], "nature": ""})["message"], page.atelier_nature({"id": "zz"})["message"],
           *(page.atelier_training({"action": a})["message"] for a in ("installer", "origine", "reprendre")),
           "Téléchargement lancé : le bot lira par le sens dès qu'il sera complet."}
    page.editor, page.loopback = object(), False
    return out | {"C'est noté : son étude par les treize agents commence.", page.editor_state()[1]}


# ══════════════════════════════════════════════════════════════════════
# L'exemple
# ══════════════════════════════════════════════════════════════════════

def build(folder, desk):
    """L'exemple entier, sur la bibliothèque et les études de `desk`
    (exemple_etude.py)."""
    _simulate()
    lib = desk.lib
    _contents(lib, folder)
    lr = Pupil(lib, {"TG_LLM_DB": os.path.join(folder, "llm.db")}, fetch=Web(), clock=lambda: NOW, pause=0, values=lambda: ())
    lr.web = None                                            # Wikipédia et arXiv seulement
    with lr.session() as st:
        _taught(lr, st)
        for _ in range(3):
            lr.note(st, lr.study(st))
        _exam_season(lr, st)
        lr.note(st, lr.identify(st, lr.own()))
        for e in lr.own():
            if identification.settled(e, st["docs"][e["id"]])[0] in identification.LEARNT:
                lr.note(st, lr.understand(st, e))
                lr.note(st, lr.control(st, e))
        quiz = [q for q in st["quiz"].values() if (lib.get(q["source"]) or {}).get("name") == "Le RSI expliqué"]
        for q in quiz:                                       # celui-ci est su ; les autres attendent leurs exercices
            q.update(right=3, wrong=0)
        for q in st["quiz"].values():
            if (lib.get(q["source"]) or {}).get("name") == "Le krach de 1929":
                q.update(right=1, wrong=4)
        lr.exercise(st)
        _trained(lr, st)
    lib.add_text("Une note toute neuve", "Un texte que le bot n'a pas encore regardé.")
    page = atelier.AtelierRoutes()
    page.library, page.runner, page.studies, page.advisor = lib, cadence.Runner(lr, studies=desk), desk, None
    page.editor, page.loopback, page.demo = None, True, False
    page.runner.why = cadence.pace(1.0, {"ac": True}, 1e6)[1]
    view = strict_json(page.atelier_view())
    with lr.session() as st:
        told = _troubles(folder, lr, st)
    texts = set(lr.told) | told | _read_how() | _paces() | _proposed(lr) | _replies(page, lr) | set(programme.MATTERS) | set(programme.LEVELS)
    return {"vue": view, "textes": sorted(t for t in texts if t)}
