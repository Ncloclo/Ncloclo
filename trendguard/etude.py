"""L'étude d'une source (docs/ETUDE.md) : des agents spécialisés, sur ce PC, qui
écoutent, regardent, lisent, comprennent, vérifient, testent et jugent la
stratégie de trading que dit une vidéo, un audio, une image ou un document
chargé dans l'Atelier.

1. l'oreille : la transcription horodatée (Whisper, déjà faite par l'Atelier) ;
2. l'œil : des images de la vidéo, leur texte (RapidOCR) et, pour quelques-
   unes, le graphique décrit par le modèle de vision local (figures.py) ;
3. l'analyste et 4. le vérificateur : les règles, chacune avec sa preuve
   (etude_regles.py) ;
5. le traducteur, 6. le testeur et 7. le juge : la stratégie en briques,
   rejouée sur les données du bot, puis jugée (etude_rejeu.py).

Tout reste sur ce PC : ni la source, ni sa transcription, ni ses images ne
partent vers une IA en ligne. Rien n'est téléchargé : seuls les fichiers que
vous chargez sont étudiés. Rien ne change dans le bot : une stratégie « à
étudier » devient une proposition du Conseiller ; une étude reproductible
(research/) puis votre accord restent nécessaires.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from . import autonomy, documents, modeles
from .etude_regles import (
    SYSTEM,
    Line,
    checked,
    chunks,
    extract,
    from_model,
    label,
    merge,
    normalize,
    stamp_of,
    transcript_lines,
    verify,
)
from .etude_rejeu import (
    MIN_TRADES,
    NOTES,
    VERSIONS,
    Market,
    alerts,
    build_spec,
    cell,
    jsonable,
    judge,
    load_market,
    prepare,
    replay,
)
from .figures import frame_times, grab, video_duration
from .texte import jour

DIR = "strategies"                   # analyses, dans le dossier de l'Atelier
PROMPT_ID = "video_strategie"        # invite enregistrée (modeles.PROMPTS)
VISION_FRAMES = 3                    # images décrites par le modèle de vision (lent sur ce PC)
CHUNK_SHARE = 0.45                   # part du contexte du modèle local donnée à un passage
KEEP = 20                            # analyses gardées
# Ce qui ne contient pas de stratégie à comprendre : ce que le bot a lui-même
# appris (synthèses, web, IA), les leçons, les fichiers illisibles.
NOT_ANALYZABLE = documents.DERIVED + ("lecon", "autre")
STEPS = (
    ("oreille", "L'oreille : transcription horodatée (Whisper, sur ce PC)"),
    ("oeil", "L'œil : images de la vidéo, texte à l'écran (RapidOCR), graphique (modèle de vision local)"),
    ("analyste", "L'analyste : règles relevées par motifs et par le modèle local"),
    ("verificateur", "Le vérificateur : chaque règle doit avoir sa preuve dans la vidéo"),
    ("traducteur", "Le traducteur : règles traduites en briques testables (liste fermée)"),
    ("testeur", "Le testeur : stratégie rejouée sur les données du bot (journalier)"),
    ("juge", "Le juge : règle fixée d'avance, face à TrendGuard et à BTC conservé"),
)
VISION_PROMPT = (
    "Image tirée d'une vidéo de trading. 1. Recopie le texte écrit (titres, indicateurs, chiffres). "
    "2. Si un graphique de cours est visible : nomme les indicateurs affichés et leurs réglages (moyennes "
    "mobiles et leurs périodes, RSI, MACD, bandes de Bollinger…), l'unité de temps, et où sont l'achat, le "
    "stop et l'objectif. Réponds en français, brièvement. N'invente rien : ce qui n'est pas visible, dis-le.")


def render_text(rep: Dict[str, Any]) -> str:
    """Le rapport en texte : ce que le bot retient de la vidéo (bibliothèque,
    terminal)."""
    out = [f"Stratégie vue dans « {rep.get('name', '')} » (analysée le {jour(rep.get('date', ''))})"]
    spec = rep.get("spec") or {"entree": [], "sortie": []}
    for role, title in (("entree", "Achat (toutes ensemble)"), ("sortie", "Vente (la première qui se produit)")):
        if spec[role]:
            out.append(f"{title} :")
            for e in spec[role]:
                usual = [k for k, ok in e["dit"].items() if not ok]
                extra = f" [valeur usuelle : {', '.join(usual)}]" if usual and e["par"] != "bot" else ""
                note = f" ({e['note']})" if e.get("note") else ""
                out.append(f"- {e['texte']}{extra}{note}" + (f" — {e['preuve']}" if e.get("preuve") else ""))
    for d in rep.get("ecartees") or []:
        out.append(f"Écartée : {d['regle']} — {d['raison']}")
    for a in rep.get("alertes") or []:
        out.append(f"⚠ {a['titre']} : {a['detail']}" + (f" {a['preuve']}" if a.get("preuve") else ""))
    res, ref = rep.get("resultats"), rep.get("reference")
    if res and ref:
        out.append("Résultats :")
        for name in res["telle_quelle"]["periodes"]:
            parts = [f"{lbl} {cell(res[v]['periodes'].get(name))}" for v, lbl in VERSIONS]
            parts += [f"TrendGuard {cell(ref['trendguard'].get(name))}", f"BTC conservé {cell(ref['btc'].get(name))}"]
            out.append(f"- {name} : " + " ; ".join(parts))
    verdict = rep.get("verdict") or {}
    if verdict:
        out.append("Verdict : " + verdict.get("texte", ""))
    out += list(NOTES)
    return "\n".join(out)


class Analyzer:
    """Les agents vidéo d'une bibliothèque : une analyse à la fois (le
    processeur de ce PC), dans un fil ; chaque étape est écrite dans
    data_atelier/strategies/ pour que le panneau la montre. `ask(système,
    texte)` interroge le modèle local (remplaçable dans les tests) ;
    `on_pass(rapport)` reçoit une stratégie « à étudier » (Conseiller)."""

    def __init__(self, lib: Any, env: Optional[Dict[str, str]] = None,
                 loader: Optional[Callable[[], Tuple[pd.DataFrame, pd.DataFrame]]] = None,
                 run: Callable[..., Any] = subprocess.run,
                 ask: Optional[Callable[[str, str], Optional[Dict[str, Any]]]] = None,
                 post: Optional[Callable[..., Any]] = None, on_pass: Optional[Callable[[Dict[str, Any]], None]] = None,
                 clock: Callable[[], float] = time.time):
        self.lib = lib
        self._env = env
        self.loader = loader or load_market
        self.run = run
        self.ask = ask
        self.post = post
        self.on_pass = on_pass
        self.clock = clock
        self.lock = threading.Lock()
        self.busy: Optional[str] = None
        self.thread: Optional[threading.Thread] = None
        self._market: Optional[Market] = None

    def env(self) -> Dict[str, str]:
        e = self._env if self._env is not None else getattr(self.lib, "env", None)
        return dict(os.environ if e is None else e)

    # ---------- Rapports ----------

    def folder(self) -> str:
        return os.path.join(self.lib.root, DIR)

    def _path(self, eid: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{12}", eid or ""):
            raise ValueError("élément introuvable")
        return os.path.join(self.folder(), f"{eid}.json")

    def report(self, eid: str) -> Dict[str, Any]:
        return autonomy.read_json(self._path(eid))

    def _save(self, rep: Dict[str, Any]) -> None:
        os.makedirs(self.folder(), exist_ok=True)
        autonomy.write_json(self._path(rep["id"]), jsonable(rep))

    def reports(self, n: int = 8) -> List[Dict[str, Any]]:
        """Les dernières analyses, de la plus récente à la plus ancienne ; une
        analyse « en cours » sans fil est marquée interrompue."""
        try:
            names = [f for f in os.listdir(self.folder()) if re.fullmatch(r"[0-9a-f]{12}\.json", f)]
        except OSError:
            return []
        paths = sorted((os.path.join(self.folder(), f) for f in names), key=os.path.getmtime, reverse=True)
        for old in paths[KEEP:]:
            try:
                os.remove(old)
            except OSError:
                pass                                   # fichier ouvert ailleurs : retiré la prochaine fois
        out = []
        for path in paths[:n]:
            rep = autonomy.read_json(path)
            if not rep:
                continue
            if self.lib.get(str(rep.get("id"))) is None:   # vidéo retirée de la bibliothèque
                try:
                    os.remove(path)
                except OSError:
                    pass                               # fichier ouvert ailleurs : retiré la prochaine fois
                continue
            if rep.get("status") == "en cours" and self.busy != rep.get("id"):
                rep["status"] = "interrompue"
            for fr_ in rep.get("frames") or []:
                fr_["texte"], fr_["vision"] = str(fr_.get("texte", ""))[:400], str(fr_.get("vision", ""))[:600]
            out.append(rep)
        return out

    def view(self) -> Dict[str, Any]:
        """Ce que voit le panneau : les analyses, et celle en cours."""
        return {"busy": self.busy, "items": self.reports(), "excluded": list(NOT_ANALYZABLE), "min_trades": MIN_TRADES}

    # ---------- Lancement ----------

    def start(self, eid: str) -> Dict[str, Any]:
        """Lance l'analyse d'un élément lu de la bibliothèque, dans un fil."""
        e = self.lib.get(str(eid or ""))
        if e is None:
            raise ValueError("élément introuvable")
        if e.get("kind") in NOT_ANALYZABLE:
            raise ValueError("cet élément ne contient pas de stratégie à analyser")
        if e.get("status") != "lu":
            raise ValueError("lecture pas finie : attendez que le bot ait lu ce fichier (transcription)")
        with self.lock:
            if self.busy:
                other = (self.lib.get(self.busy) or {}).get("name", "")
                raise ValueError(f"une analyse est déjà en cours (« {other} ») : attendez qu'elle finisse")
            self.busy = e["id"]
        self.thread = threading.Thread(target=self._work, args=(e["id"],), name="atelier-strategie", daemon=True)
        self.thread.start()
        return {"ok": True, "message": f"Analyse de « {e['name']} » lancée : les agents s'affichent au fur et à mesure."}

    def _work(self, eid: str) -> None:
        try:
            self.analyze(eid)
        except Exception as exc:                       # panne d'un agent : écrite dans le rapport, le panneau continue
            rep = self.report(eid)
            if rep:
                rep["status"], rep["error"] = "erreur", f"{type(exc).__name__} : {str(exc)[:300]}"
                for s in rep.get("steps") or []:
                    if s["status"] == "en cours":
                        s["status"] = "échec"
                self._save(rep)
        finally:
            self.busy = None

    def _step(self, rep: Dict[str, Any], sid: str, status: str, detail: str = "") -> None:
        for s in rep["steps"]:
            if s["id"] == sid:
                s["status"], s["detail"] = status, detail
        self._save(rep)

    # ---------- Les agents ----------

    def market(self) -> Market:
        """Les données du bot et ses repères (chargés une fois)."""
        if self._market is None:
            close, volume = self.loader()
            self._market = prepare(close, volume)
        return self._market

    def look(self, rep: Dict[str, Any], path: str, moments: List[float]) -> List[Line]:
        """L'œil : images de la vidéo, leur texte et, pour quelques-unes, le
        graphique décrit par le modèle de vision local."""
        env = self.env()
        tools = documents.tools(env)
        if not tools["ffmpeg"]:
            self._step(rep, "oeil", "sauté", "FFmpeg absent : pas d'images (docs/ATELIER.md)")
            return []
        dur = video_duration(path, self.run)
        if not dur:
            self._step(rep, "oeil", "sauté", "durée de la vidéo illisible")
            return []
        times = frame_times(dur, moments)
        lines: List[Line] = []
        seen = 0
        with tempfile.TemporaryDirectory() as tmp:
            for k, at in enumerate(times):
                self._step(rep, "oeil", "en cours", f"image {k + 1} sur {len(times)}")
                img = os.path.join(tmp, f"image_{k}.jpg")
                try:
                    if not grab(path, at, img, self.run):
                        continue
                    text = documents.ocr_text(img) if tools["ocr"] else ""
                    vision = ""
                    if tools["vision"] and seen < VISION_FRAMES:
                        vision = documents.vision_text(img, env, self.post, prompt=VISION_PROMPT)
                        seen += 1
                except Exception as exc:               # image illisible : les autres sont lues
                    rep["notes"].append(f"image à {stamp_of(at)} illisible : {type(exc).__name__}")
                    continue
                st = stamp_of(at)
                rep["frames"].append({"t": st, "texte": text[:1500], "vision": vision[:1500]})
                lines += [Line(st, x.strip(), "écran") for x in text.splitlines() if x.strip()]
                lines += [Line(st, x.strip(), "vision") for x in vision.splitlines() if x.strip()]
        got = len(rep["frames"])
        what = ", texte lu" if tools["ocr"] else " (RapidOCR absent : texte non lu)"
        what += f", {seen} décrite(s) par le modèle de vision" if seen else ""
        self._step(rep, "oeil", "fait", f"{got} image(s) sur {len(times)}{what}")
        return lines

    def read_with_model(self, rep: Dict[str, Any], lines: List[Line]) -> List[Dict[str, Any]]:
        """L'analyste (modèle local) : passage par passage, ce qu'il relève,
        lu comme une donnée. Rien ne part vers une IA en ligne."""
        env = self.env()
        if self.ask is None and modeles.local_provider(env) is None:
            rep["notes"].append("Modèle local absent : règles relevées par motifs seulement.")
            return []
        size = int(modeles.local_context(env) * modeles.CHARS_PER_TOKEN * CHUNK_SHARE)
        parts = chunks(lines, size)
        out: List[Dict[str, Any]] = []
        for k, part in enumerate(parts):
            self._step(rep, "analyste", "en cours", f"modèle local : passage {k + 1} sur {len(parts)}")
            js = self.ask(SYSTEM, part) if self.ask else _local_json(env, part)
            if js:
                els, notes = from_model(js)
                out += els
                rep["remarques"] += notes
        rep["notes"].append(f"Modèle local : {len(out)} règle(s) proposée(s) sur {len(parts)} passage(s).")
        return out

    def analyze(self, eid: str, say: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
        """Les sept agents, l'un après l'autre, sur un élément lu de la
        bibliothèque ; le rapport est écrit à chaque étape, puis le bot en
        garde la leçon (bibliothèque) et le Conseiller reçoit une stratégie
        « à étudier »."""
        e = self.lib.get(eid)
        if e is None:
            raise ValueError("élément introuvable")
        rep: Dict[str, Any] = {"id": eid, "name": e.get("name", ""), "kind": e.get("kind", ""), "at": self.clock(),
                               "date": time.strftime("%Y-%m-%d", time.localtime(self.clock())), "status": "en cours",
                               "error": "", "steps": [{"id": s, "label": lb, "status": "en attente", "detail": ""}
                                                      for s, lb in STEPS],
                               "frames": [], "notes": [], "remarques": [], "ecartees": [], "alertes": []}
        self._save(rep)

        def tell(sid: str, status: str, detail: str = "") -> None:
            self._step(rep, sid, status, detail)
            if say is not None and status in ("fait", "sauté"):
                say(f"{'✓' if status == 'fait' else '–'} {dict(STEPS)[sid]} : {detail}")
        lines = transcript_lines(self.lib.text_of(eid))
        timed = sum(1 for x in lines if x.stamp)
        tell("oreille", "fait", f"{timed} ligne(s) horodatée(s)" if timed else f"texte du document : {len(lines)} ligne(s)")
        found, _sig = extract(lines)
        if e.get("kind") == "video" and e.get("file"):
            self._step(rep, "oeil", "en cours")
            lines += self.look(rep, os.path.join(self.lib.root, "fichiers", e["file"]),
                               [x["moment"] for x in found if x["moment"] is not None])
            if say is not None:
                say(f"✓ {dict(STEPS)['oeil']} : {len(rep['frames'])} image(s)")
        else:
            tell("oeil", "sauté", "pas d'images : " + ("audio" if e.get("kind") == "audio" else "document"))
        self._step(rep, "analyste", "en cours")
        found, sig = extract(lines)
        proposed = self.read_with_model(rep, lines)
        tell("analyste", "fait", f"{len(found)} règle(s) par motifs, {len(proposed)} par le modèle local")
        self._step(rep, "verificateur", "en cours")
        norm = [normalize(x.text) for x in lines]
        kept: List[Dict[str, Any]] = []
        for el in proposed:
            ok, why = verify(el, lines, norm, found)
            if ok is None:
                rep["ecartees"].append({"regle": label({"type": el["type"], "params": checked(el["type"], el["params"],
                                                                                               {})[0]}), "raison": why})
            else:
                kept.append(ok)
        merged = merge(found, kept)
        tell("verificateur", "fait", f"{len(merged)} règle(s) avec leur preuve, "
                                     f"{len(rep['ecartees'])} écartée(s)")
        spec, dropped = build_spec(merged)
        rep["ecartees"] += dropped
        rep["spec"] = spec
        rep["unites"] = dict(sig["unites"])
        tell("traducteur", "fait", f"{len(spec['entree'])} condition(s) d'achat, {len(spec['sortie'])} de vente")
        results: Optional[Dict[str, Any]] = None
        market: Optional[Market] = None
        if spec["entree"]:
            self._step(rep, "testeur", "en cours", "chargement des données du bot")
            market = self.market()
            self._step(rep, "testeur", "en cours", "rejeu sur chaque période")
            results = replay(spec, market)
            rep["resultats"], rep["reference"] = results, market.reference
            rep["periodes"] = [{"nom": n, "debut": a, "fin": b} for n, a, b in market.periods]
            tell("testeur", "fait", f"{len(market.close.columns)} cryptos, {len(market.periods)} période(s)")
        else:
            tell("testeur", "sauté", "aucune condition d'achat testable")
        rep["alertes"] = alerts(sig, spec, results)
        rep["verdict"] = judge(spec, results, market)
        rep["notes"] += list(NOTES)
        tell("juge", "fait", rep["verdict"]["texte"].split(" :")[0])
        rep["status"] = "fini"
        self._save(rep)
        self.learn(rep)
        if rep["verdict"]["code"] == "a_etudier" and self.on_pass is not None:
            self.on_pass(rep)
        return rep

    def learn(self, rep: Dict[str, Any]) -> None:
        """Le bot garde ce qu'il a compris (règles, preuves, résultats,
        verdict) dans sa bibliothèque, rangé avec la vidéo : Rachelle peut le
        citer. Jamais la règle de trading."""
        self.lib.add_derived("synthese", f"Stratégie vue dans « {rep['name']} »", render_text(rep), source=rep["id"])


def _local_json(env: Dict[str, str], text: str) -> Optional[Dict[str, Any]]:
    from .assimilation import local_json
    return local_json(env, PROMPT_ID, SYSTEM, text)


def cli(lib: Any, which: str, say: Callable[[str], None] = print) -> int:
    """`atelier strategie <identifiant ou nom>` : les agents sur un élément
    de la bibliothèque, dans le terminal."""
    which = (which or "").strip().lower()
    items = [e for e in lib.entries() if e.get("kind") not in NOT_ANALYZABLE and e.get("status") == "lu"]
    e = next((x for x in items if x["id"] == which), None) or next(
        (x for x in items if which and which in str(x.get("name", "")).lower()), None)
    if e is None:
        say("Élément introuvable (ou pas encore lu). Éléments analysables :")
        for x in items[:20]:
            say(f"  {x['id']}  {x.get('name')}")
        return 1
    say(f"Analyse de « {e['name']} »…")
    say("\n" + render_text(Analyzer(lib).analyze(e["id"], say=say)))
    return 0
