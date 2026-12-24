"""Les treize agents d'une étude, l'un après l'autre (docs/ETUDE.md).

Chacun a un seul travail, écrit ce qu'il a fait dans le rapport et passe la
suite au suivant :

1. l'aiguilleur : de quoi parle la source ? hors sujet, l'étude s'arrête ;
2. l'oreille : la parole, horodatée, sans les boucles de Whisper ;
3. le lecteur : les phrases, tableaux et pages scannées d'un document ;
4. l'œil : les vues d'une vidéo, les figures d'un document, une image ;
5. l'analyste : les règles, par motifs puis par le modèle local, sur toute la
   source, passage par passage ;
6. le vérificateur : chaque règle doit avoir sa preuve dans la source ;
7. le contradicteur : le modèle local cherche à réfuter chaque règle ;
8. le traducteur, 9. le testeur, 10. le juge : la stratégie de la source,
   rejouée telle quelle sur les données du bot, puis jugée ;
11. l'améliorateur : chaque idée greffée seule sur la règle du bot ;
12. le statisticien : huit épreuves, écrites avant la mesure ;
13. le professeur : ce que la source ne dit pas, ce que d'autres disent aussi,
    et la leçon que le bot garde.

Ce qu'un outil lent a déjà lu est gardé dans le carnet de la source : une étude
coupée reprend où elle en était. Une panne de l'œil, du modèle local, de
l'améliorateur ou du professeur est écrite et l'étude continue ; le modèle
local muet deux fois de suite n'est plus interrogé, et ce qui lui manque est
redemandé plus tard. Tout reste sur ce PC ; rien ne change dans le bot.
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable, Dict, List, Optional, Set

from . import etude_contradicteur as contradicteur
from . import etude_professeur as professeur
from . import greffes, modeles, systeme
from . import market_watch as mw
from .etude_aiguilleur import READ, survey
from .etude_alertes import alerts, unit_name, units_said
from .etude_briques import checked, label
from .etude_carnet import SUFFIX, Notebook
from .etude_lecture import Line, language, lines_of, norm_of, places, speech
from .etude_oeil import WITH_FIGURES, Eye, NoImages, Shot
from .etude_regles import PASSAGE, SYSTEM, extract, from_model, merge, passages_of, verify
from .etude_rejeu import NOTES, build_spec, judge, replay
from .modele_local import CUT, local_json
from .texte import fr

VERSION = 2                          # forme du rapport : une étude d'une forme plus ancienne est à refaire
PROMPT_ID = "video_strategie"        # invite enregistrée de l'analyste (modeles.PROMPTS)
CHUNK_SHARE = 0.45                   # part du contexte du modèle local donnée à un passage
SILENT = 2                           # silences de suite : le modèle local n'est plus interrogé
LITTLE = 3000                        # caractères : un texte plus court peut laisser l'essentiel à ses images
ANSWER, VIEW = 700, 250              # jetons d'une réponse : analyste, contradicteur
SOUND = ("audio", "video")
SLOW = 40                            # mots par minute : en dessous, l'essentiel est sans doute à l'écran
STEPS = (
    ("aiguilleur", "L'aiguilleur : de quoi parle la source, et mérite-t-elle une étude ?"),
    ("oreille", "L'oreille : transcription horodatée (Whisper, sur ce PC)"),
    ("lecteur", "Le lecteur : phrases, tableaux et pages scannées remis en ordre"),
    ("oeil", "L'œil : images de la vidéo, figures du document (RapidOCR, modèle de vision local)"),
    ("analyste", "L'analyste : règles relevées par motifs, puis par le modèle local, sur toute la source"),
    ("verificateur", "Le vérificateur : chaque règle doit avoir sa preuve dans la source"),
    ("contradicteur", "Le contradicteur : le modèle local relit chaque passage et cherche à réfuter la règle"),
    ("traducteur", "Le traducteur : règles traduites en briques testables (liste fermée)"),
    ("testeur", "Le testeur : stratégie rejouée sur les données du bot (journalier)"),
    ("juge", "Le juge : règle fixée d'avance, face à TrendGuard et à BTC conservé"),
    ("ameliorateur", "L'améliorateur : chaque idée de la source, greffée seule sur la règle du bot"),
    ("statisticien", "Le statisticien : huit épreuves, écrites avant la mesure"),
    ("professeur", "Le professeur : ce que la source ne dit pas, ce que d'autres disent aussi, la leçon"),
)
LABELS = dict(STEPS)
MARKS = {"fait": "✓", "sauté": "–", "échec": "✗"}
OFF_TOPIC = ("Hors sujet : cette source ne parle pas assez de trading pour être étudiée. Rien n'est testé, et le bot "
             "n'en garde aucune leçon.")


class Removed(Exception):
    """La source a été retirée de la bibliothèque : l'étude s'arrête."""


def on_battery() -> bool:
    """Le PC est-il sur batterie ? (Faux s'il ne le dit pas.)"""
    power = systeme.power_source()
    return bool(power) and not power["ac"]


def lesson_name(name: str) -> str:
    """Le nom, dans la bibliothèque, de la leçon tirée d'une source."""
    return f"Stratégie vue dans « {name} »"[:160]


class Study:
    """Une étude en cours, et ce que les agents se passent. `desk` : le bureau
    des études (etude.Analyzer), qui prête la bibliothèque, les réglages, les
    données du bot et la mémoire des idées ; `say` : le terminal ; `alone` :
    personne ne l'a demandée, le modèle local se tait sur batterie."""

    def __init__(self, desk: Any, entry: Dict[str, Any], say: Optional[Callable[[str], None]] = None,
                 alone: bool = False):
        self.desk, self.entry, self.say, self.alone = desk, entry, say, alone
        self.kind = str(entry.get("kind") or "")
        self.env = desk.env()
        self.text = desk.lib.text_of(entry["id"])
        self.book = Notebook(os.path.join(desk.folder(), entry["id"] + SUFFIX))
        now = desk.clock()
        self.rep: Dict[str, Any] = {
            "version": VERSION, "id": entry["id"], "name": entry.get("name", ""), "kind": self.kind, "at": now,
            "date": time.strftime("%Y-%m-%d", time.localtime(now)), "status": "en cours", "error": "",
            "essais": int(desk.report(entry["id"]).get("essais") or 0) + 1,
            "steps": [{"id": s, "label": lb, "status": "en attente", "detail": ""} for s, lb in STEPS],
            "frames": [], "notes": [], "remarques": [], "ecartees": [], "alertes": []}
        self.eye = Eye(self.env, self.book, lambda detail: self.tell("oeil", "en cours", detail), self.rep["notes"],
                       desk.run, desk.post)
        provider = modeles.local_provider(self.env)
        self.model = "essai" if desk.ask is not None else provider.model if provider is not None else ""
        self.silent = self.missed = 0                  # silences de suite, et en tout, du modèle local
        self.why = ""                                  # pourquoi il n'est plus interrogé
        self.lines: List[Line] = []
        self.heard: Dict[str, int] = {}                # mesure de la parole (etude_lecture.speech)
        self.shots: Optional[List[Shot]] = None        # None : pas encore regardées
        self.found: List[Dict[str, Any]] = []
        self.sig: Dict[str, Any] = {}
        self.kept: List[Dict[str, Any]] = []
        self._since: Dict[str, float] = {}

    # ---------- Le parcours ----------

    def tell(self, sid: str, status: str, detail: str = "") -> None:
        """Écrit où en est un agent : dans le rapport (le panneau le montre) et
        dans le terminal quand il a fini."""
        if self.desk.lib.get(self.rep["id"]) is None:
            raise Removed(f"« {self.rep['name']} » a été retirée de la bibliothèque")
        now = self.desk.clock()
        self._since.setdefault(sid, now)
        for s in self.rep["steps"]:
            if s["id"] == sid:
                s["status"], s["detail"], s["s"] = status, detail, round(now - self._since[sid], 1)
        self.desk.save(self.rep)
        if self.say is not None and status in MARKS:
            self.say(f"{MARKS[status]} {LABELS[sid].split(' :')[0]} : {detail}")

    def note(self, text: str) -> None:
        """Une remarque des agents, dite une fois."""
        if text not in self.rep["notes"]:
            self.rep["notes"].append(text)

    def attempt(self, sid: str, work: Callable[[], None]) -> None:
        """Un agent dont la panne n'arrête pas l'étude : elle est écrite."""
        try:
            work()
        except Removed:
            raise
        except Exception as exc:
            self.tell(sid, "échec", mw.friendly_error(exc))

    def run(self) -> Dict[str, Any]:
        """Les treize agents, dans l'ordre ; le rapport est écrit à chaque pas."""
        if not self.route():
            self.rep["verdict"] = {"code": "hors_sujet", "texte": OFF_TOPIC}
            for s in self.rep["steps"]:
                if s["status"] in ("en attente", "en cours"):
                    s["status"], s["detail"] = "sauté", "source hors sujet"
            self.rep["status"] = "fini"
            self.desk.save(self.rep)
            return self.rep
        self.listen()
        self.read()
        self.attempt("oeil", self.look)
        self.analyse()
        self.contradict()
        spec = self.translate()
        self.test_and_judge(spec)
        self.attempt("ameliorateur", self.improve)
        self.attempt("professeur", self.teach)
        self.rep["a_completer"] = self.missed > 0
        self.rep["status"] = "fini"
        self.desk.save(self.rep)
        return self.rep

    # ---------- 1. L'aiguilleur ----------

    def route(self) -> bool:
        """De quoi parle la source ? Un texte court peut laisser l'essentiel à
        ses images (une vidéo sans parole, une diapositive) : l'œil les lit
        alors avant que l'aiguilleur ne tranche."""
        self.tell("aiguilleur", "en cours")
        self.lines, self.heard = speech(lines_of(self.text))
        found = survey(self.lines, language(self.text))
        if not found.worth() and len(self.text) < LITTLE and self.kind in WITH_FIGURES + ("video",):
            self.attempt("oeil", self.see)
            found = survey(self.lines, found.language)
        self.rep["sujet"] = {"langue": found.language, "notions": found.notions, "regles": found.rules,
                             "retenu": found.worth()}
        self.tell("aiguilleur", "fait", found.text)
        if found.language and found.language not in READ:
            self.note(f"Langue reconnue : {found.language}. Les motifs ne lisent que le français et l'anglais : seul le "
                      "modèle local a pu y lire des règles.")
        return found.worth()

    # ---------- 2. L'oreille et 3. le lecteur ----------

    def listen(self) -> None:
        """La parole : ce que Whisper a entendu, et à quel rythme."""
        if self.kind not in SOUND:
            return self.tell("oreille", "sauté", "pas de son dans ce fichier")
        h = self.heard
        again = f", {h['repetees']} répétition(s) de Whisper retirée(s)" if h["repetees"] else ""
        self.tell("oreille", "fait", f"{h['lignes']} ligne(s) horodatée(s), {h['minutes']} minute(s), "
                                     f"{h['mots_minute']} mots par minute{again}")
        if h["minutes"] >= 2 and h["mots_minute"] < SLOW:
            self.note(f"Peu de paroles ({h['mots_minute']} mots par minute) : l'essentiel est peut-être à l'écran, où les "
                      "règles se lisent moins sûrement.")
        return None

    def read(self) -> None:
        """Le texte d'un document : ses phrases, et d'où elles viennent."""
        if self.kind in SOUND:
            return self.tell("lecteur", "sauté", "pas de texte à lire : la parole est déjà transcrite")
        if self.kind == "image":
            return self.tell("lecteur", "sauté", "le texte d'une image est lu par l'œil")
        by = places(self.lines)
        spots = {x.place for x in self.lines if x.place}
        parts = [f"{by.get('texte', 0) + by.get('scan', 0)} phrase(s)"]
        if spots:
            parts.append(f"{len(spots)} page(s), feuille(s), diapositive(s) ou chapitre(s)")
        if by.get("scan"):
            parts.append(f"{len({x.place for x in self.lines if x.source == 'scan'})} page(s) scannée(s) relue(s)")
        self.tell("lecteur", "fait", ", ".join(parts))
        how = str(self.entry.get("how") or "")
        if "non lue" in how or "premières seulement" in how:
            self.note(f"Lecture incomplète : {how}.")
        return None

    # ---------- 4. L'œil ----------

    def see(self) -> None:
        """Les images de la source, et le texte qu'elles portent."""
        self.tell("oeil", "en cours", "recherche des images")
        self.shots = []
        path = os.path.join(self.desk.lib.root, "fichiers", str(self.entry.get("file") or ""))
        try:
            if not self.entry.get("file") or not os.path.isfile(path):
                raise NoImages("texte sans fichier : pas d'images")
            if self.kind == "video":
                said = [f["moment"] for f in extract(self.lines)[0] if f["moment"] is not None]
                self.shots = self.eye.video(path, said)
            elif self.kind in WITH_FIGURES:
                self.shots = self.eye.document(path, self.kind, self.text)
            elif self.kind == "image":
                self.shots = self.eye.picture(path)
            else:
                raise NoImages("pas d'images dans ce genre de fichier")
        except NoImages as why:
            return self.tell("oeil", "sauté", str(why))
        if self.kind == "image":                       # lue, et souvent décrite, par l'Atelier à son arrivée
            for source, name in (("écran", "text"), ("vision", "seen")):
                setattr(self.shots[0], name, "\n".join(x.text for x in self.lines if x.source == source))
        else:
            self.lines += self.eye.read(self.shots, self.known())
        return None

    def known(self) -> Set[str]:
        """Ce que la source a déjà dit ou montré, mot pour mot."""
        return {norm_of(x).strip() for x in self.lines}

    def look(self) -> None:
        """Les images : leur texte, puis les plus parlantes décrites par le
        modèle de vision."""
        if self.shots is None:
            self.see()
        if not self.shots:
            return
        said = [f["moment"] for f in extract(self.lines)[0] if f["moment"] is not None]
        self.lines += self.eye.describe(self.shots, said, self.known())
        self.rep["frames"] = [{"t": s.stamp or s.place, "texte": s.text[:1500], "vision": s.seen[:1500]}
                              for s in self.shots if s.text or s.seen]
        described = sum(1 for s in self.shots if s.seen)
        read = sum(1 for s in self.shots if s.text)
        self.tell("oeil", "fait", f"{len(self.shots)} image(s) regardée(s), {read} avec du texte, {described} décrite(s) "
                                  "par le modèle de vision")

    # ---------- 5. L'analyste et 6. le vérificateur ----------

    def ask(self, prompt_id: str, system: str, text: str, limit: int,
            useful: Callable[[Dict[str, Any]], bool] = bool) -> Optional[Dict[str, Any]]:
        """Une réponse du modèle local, reprise du carnet si elle y est. Coupée
        avant ce qui compte (`useful` faux), elle vaut un silence : elle sera
        redemandée. SILENT silences de suite, ou le PC passé sur batterie
        pendant une étude que personne n'a demandée : il n'est plus interrogé."""
        if not self.model:
            return None

        def make() -> Optional[Dict[str, Any]]:
            if not self.why:
                self.why = "PC sur batterie" if self.alone and on_battery() else (
                    f"trop lent ou arrêté{free_memory()}" if self.silent >= SILENT else "")
            if self.why:
                return None
            got = (self.desk.ask(system, text) if self.desk.ask is not None
                   else local_json(self.env, prompt_id, system, text, limit))
            got = got if got and useful(got) else None
            self.silent = 0 if got is not None else self.silent + 1
            return got
        answer = self.book.once(f"{prompt_id} {self.model} {modeles.prompt_version(system)}", text, make)
        self.missed += answer is None
        return answer

    def analyse(self) -> None:
        """Les règles dites : par motifs, puis par le modèle local, passage par
        passage ; chacune doit avoir sa preuve dans la source."""
        self.tell("analyste", "en cours")
        self.found, self.sig = extract(self.lines)
        proposed: List[Dict[str, Any]] = []
        cover: Dict[str, int] = {}
        if self.model:
            size = min(PASSAGE, int(modeles.local_context(self.env) * modeles.CHARS_PER_TOKEN * CHUNK_SHARE))
            parts, cover = passages_of(self.lines, size)
            cover.update(reponses=0, coupees=0)
            for k, part in enumerate(parts):
                self.tell("analyste", "en cours", f"modèle local : passage {k + 1} sur {len(parts)}")
                js = self.ask(PROMPT_ID, SYSTEM, part, ANSWER)
                if js is None:
                    continue
                cover["reponses"] += 1
                cover["coupees"] += bool(js.get(CUT))
                els, notes = from_model(js)
                proposed += els
                self.rep["remarques"] += [n for n in notes if n not in self.rep["remarques"]]
            if cover["reponses"] < cover["lus"]:
                self.note(f"{cover['lus'] - cover['reponses']} passage(s) sur {cover['lus']} sans réponse du modèle local "
                          f"({self.why or f'trop lent ou arrêté{free_memory()}'}) : ils lui seront redemandés.")
            if cover["lus"] < cover["utiles"]:
                self.note(f"{cover['utiles'] - cover['lus']} passage(s) non donné(s) au modèle local : les {cover['lus']} "
                          "plus riches seulement. Les motifs ont tout lu.")
        else:
            self.note("Modèle local absent : règles relevées par motifs seulement, sans contradicteur.")
        self.rep["couverture"] = cover
        read = f" ; {cover['reponses']} passage(s) lu(s) par lui sur {cover['utiles']}" if cover else ""
        self.tell("analyste", "fait", f"{len(self.found)} règle(s) par motifs, {len(proposed)} par le modèle local{read}")
        self.check(proposed)

    def check(self, proposed: List[Dict[str, Any]]) -> None:
        """Le vérificateur : une règle proposée sans preuve est écartée."""
        self.tell("verificateur", "en cours")
        norm = [norm_of(x) for x in self.lines]
        good = []
        for el in proposed:
            ok, why = verify(el, self.lines, norm, self.found)
            if ok is not None:
                good.append(ok)
                continue
            out = {"regle": label({"type": el["type"], "params": checked(el["type"], el["params"], {})[0]}), "raison": why}
            if out not in self.rep["ecartees"]:
                self.rep["ecartees"].append(out)
        self.kept = merge(self.found, good)
        self.tell("verificateur", "fait", f"{len(self.kept)} règle(s) avec leur preuve, "
                                          f"{len(self.rep['ecartees'])} écartée(s)")

    # ---------- 7. Le contradicteur ----------

    def contradict(self) -> None:
        """Chaque règle relue dans son passage par le modèle local."""
        if not self.kept or not self.model:
            return self.tell("contradicteur", "sauté", "aucune règle à relire" if self.model else "modèle local absent")
        self.tell("contradicteur", "en cours")
        self.kept, dropped = contradicteur.contradict(
            self.kept, self.lines, lambda q: self.ask(contradicteur.PROMPT_ID, contradicteur.SYSTEM, q, VIEW,
                                                      lambda js: bool(contradicteur.stance(js))),
            lambda detail: self.tell("contradicteur", "en cours", detail))
        self.rep["ecartees"] += dropped
        if any((e.get("contre") or {}).get("auteur") == "autrui" for e in self.kept):
            self.note("Aucun achat de cette source n'est celui de son auteur : il raconte la méthode d'un autre, et c'est "
                      "elle qui est étudiée.")
        views = [(e.get("contre") or {}).get("avis") for e in self.kept]
        self.tell("contradicteur", "fait", f"{views.count('tient')} règle(s) confirmée(s), {views.count('contestée')} "
                                           f"contestée(s), {len(dropped)} écartée(s), {views.count('sans avis')} sans avis")
        return None

    # ---------- 8. Le traducteur, 9. le testeur et 10. le juge ----------

    def translate(self) -> Dict[str, Any]:
        """La stratégie de la source, en briques de la liste fermée."""
        spec, dropped = build_spec(self.kept)
        self.rep["ecartees"] += dropped
        self.rep["spec"] = spec
        self.rep["unites"] = {unit_name(u): self.sig["unites"][u] for u in units_said(self.sig)}
        self.tell("traducteur", "fait", f"{len(spec['entree'])} condition(s) d'achat, {len(spec['sortie'])} de vente"
                  if spec["entree"] or spec["sortie"] else "aucune règle testable")
        return spec

    def test_and_judge(self, spec: Dict[str, Any]) -> None:
        """La stratégie entière, rejouée puis jugée par la règle des études."""
        rep, results, market = self.rep, None, None
        if spec["entree"]:
            self.tell("testeur", "en cours", "chargement des données du bot")
            market = self.desk.market()
            self.tell("testeur", "en cours", "rejeu sur chaque période")
            results = replay(spec, market)
            rep["resultats"], rep["reference"] = results, market.reference
            rep["periodes"] = [{"nom": n, "debut": a, "fin": b} for n, a, b in market.periods]
            self.tell("testeur", "fait", f"{len(market.close.columns)} cryptos, {len(market.periods)} période(s)")
        else:
            self.tell("testeur", "sauté", "aucune condition d'achat testable")
        rep["alertes"] = alerts(self.sig, spec, results)
        rep["verdict"] = judge(spec, results, market)
        rep["conditions"] = list(NOTES) if results else []
        self.tell("juge", "fait", rep["verdict"]["texte"].split(" :")[0])

    # ---------- 11. L'améliorateur et 12. le statisticien ----------

    def improve(self) -> None:
        """Chaque idée de la source, greffée seule sur la règle du bot, puis
        passée aux épreuves."""
        if not greffes.ideas_of(self.kept):
            self.tell("ameliorateur", "sauté", "aucune idée à greffer")
            return self.tell("statisticien", "sauté", "aucune idée à éprouver")
        self.tell("ameliorateur", "en cours", "chargement des données du bot")
        bench = greffes.Bench(self.desk.market())
        got = greffes.improve(self.kept, bench, self.desk.memory(), {"id": self.rep["id"], "nom": self.rep["name"]},
                              self.rep["date"], lambda detail: self.tell("ameliorateur", "en cours", detail))
        self.rep["greffes"] = got
        n = len(got["essais"])
        self.tell("ameliorateur", "fait", f"{n} idée(s) greffée(s) sur la règle du bot, dont {got['nouvelles']} "
                                          "essayée(s) pour la première fois")
        if got["laissees"]:
            self.note(f"{got['laissees']} idée(s) non essayée(s) : les {n} premières dites seulement.")
        far = sum(1 for r in got["essais"] if len(r["epreuves"]) > len(greffes.FIRST))
        good = sum(1 for r in got["essais"] if r["code"] == "a_etudier")
        self.tell("statisticien", "fait", f"{far} idée(s) passent les deux premières épreuves, {good} les passent toutes "
                                          f"(marge exigée : {fr(got['marge'], '.0f')} %)")
        return None

    # ---------- 13. Le professeur ----------

    def teach(self) -> None:
        """La leçon, rangée dans la bibliothèque avec la source : Rachelle la
        cite. Jamais la règle de trading."""
        rep = self.rep
        self.tell("professeur", "en cours")
        rep["fiche"] = professeur.sheet(rep["spec"], self.sig, self.lines)
        rep["hors_liste"] = professeur.outside(self.lines, {e["type"] for e in self.kept})
        rep["liens"] = professeur.links(rep.get("greffes") or {}, rep["id"])
        self.desk.lib.add_derived("synthese", lesson_name(rep["name"]), professeur.lesson(rep), source=rep["id"])
        self.tell("professeur", "fait", professeur.summary(rep))


def free_memory() -> str:
    """« ; mémoire libre du PC : 0,4 Go », ou rien si elle ne se lit pas."""
    free = (systeme.pc_resources() or {}).get("ram_free")
    return "" if free is None else f" ; mémoire libre du PC : {fr(free, '.1f')} Go"
