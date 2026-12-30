"""
Déménager le bot : son essai et ce qu'il a appris, dans une archive que l'on
ouvre sur une autre machine (docs/SERVEUR.md). De votre PC à votre serveur, ou
l'inverse.

    python trendguard_bot.py demenager                       ce qui partirait, et sa taille
    python trendguard_bot.py demenager exporter [fichier]    l'archive (« - » : vers la sortie du programme)
    python trendguard_bot.py demenager importer <fichier>    la met en place (« - » : depuis son entrée)
    python trendguard_bot.py demenager annuler               remet ce qui était là avant (et l'inverse, si vous insistez)

Partent : l'essai du compte Démo (base, décisions, journal d'audit), ce que le bot
a appris, l'historique des marchés, vos choix, et les réglages qui valent partout.

Ne partent jamais : une clé, un mot de passe, les verrous de l'argent réel et ses
limites, ce qui est propre à une machine (adresses, chemins, modèle local). Les
noms de ce que vous aurez à saisir là-bas sont dits, jamais leurs valeurs.

- Un compte Live en service ne déménage pas : deux bots sur un même compte
  Binance se prendraient leurs ordres.
- Rien n'est effacé : ce que l'archive remplace est rangé dans un dossier à côté ;
  `annuler` échange les deux.
- Une archive est relue entière (tailles, empreintes) avant de toucher à quoi que
  ce soit.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import IO, Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

import v29

from . import autonomy, equipe, manuel, modeles, registre, reglages, reperes, sauvegarde
from .config import (
    GuardConfig,
    change_settings,
    file_settings,
    fixed_at_launch,
    load_guard_config_from_env,
)
from .systeme import GB, folder_size, listens, read_state
from .texte import fr, jour

FORMAT = 1
MANIFEST = "demenagement.json"
BASE = "trendguard_paper.db"
# Les fichiers de l'essai Démo, posés à côté du verrou du bot (autonomy.sidecar).
BESIDE = (".selection.json", ".sections.json", ".evolution.json", ".registre.json", ".modesur.json", ".expert.json",
          ".monde.json", ".incidents.json", ".sre.json", ".rapport.json", ".verification.json", ".audit.jsonl",
          manuel.EXT, reperes.EXT, equipe.EXT, equipe.PURSE_EXT)
MARKETS = ("data_analyste", "data_binance", "data_bourses", "data_brvm", "data_evolution", "data_multi", "data_sections",
           "data_univers")
LEARNT, REPORTS = "data_atelier", "rapports"
YOURS = f"{LEARNT}/fichiers"                   # vos fichiers d'origine : seulement si vous le demandez (--documents)
PASSING = f"{LEARNT}/arrivee"                  # des envois pas finis : jamais
GROUPS = ("L'essai du compte Démo", "Ce que le bot a appris", "L'historique des marchés", "Les rapports")
# Les familles de réglages qui valent sur toute machine, moins ce qui ne vaut que sur celle-ci.
FAMILIES = ("Portefeuille et risque", "Argent fictif (paper)", "Votre pays et votre monnaie", "Autonomie",
            "Veille et noyau de savoir", "Rachelle, Atelier et analyste", "IA en ligne")
STAYS = ("TG_KEEP_AWAKE",)
SECRET = re.compile(r"KEY|SECRET|TOKEN|PASSWORD|LOGIN|USER|PHONE|EMAIL|CHAT_ID|SID")
YOUNG = timedelta(days=7)                      # un essai de moins d'une semaine, sans achat, se remplace sans demander
SPARE = 1.0                                    # Go laissés libres sur le disque
BLOCK = 1 << 20
ASIDE = "avant_demenagement_"


class Refused(ValueError):
    """Le déménagement ne se fait pas : pourquoi, et quoi faire."""


@dataclass(frozen=True)
class Item:
    """Un fichier du bot : son nom dans l'archive, sa place ici, son groupe."""
    name: str
    path: str
    group: str


def places(gcfg: GuardConfig) -> Dict[str, str]:
    """Où chaque chose de l'archive se range sur cette machine : fichiers de
    l'essai Démo, bases partagées, dossiers."""
    db, lock = autonomy.of_mode(gcfg.db_file, "paper"), autonomy.of_mode(gcfg.lock_file, "paper")
    out = {BASE: db, **{f"trendguard_paper{ext}": autonomy.sidecar(lock, ext) for ext in BESIDE},
           "trendguard_veille.db": gcfg.watch_db, "trendguard_savoir.db": gcfg.savoir_db,
           "trendguard_modeles.db": modeles.ledger_path(gcfg.watch_db),
           **{name: os.path.join(v29.FILES_DIR, name) for name in (*MARKETS, LEARNT, REPORTS)}}
    return {name: path for name, path in out.items() if path and path != ":memory:"}


def _group(name: str) -> str:
    top = name.split("/", 1)[0]
    return GROUPS[3] if top == REPORTS else GROUPS[2] if top in MARKETS else GROUPS[0] if top.startswith("trendguard_paper") \
        else GROUPS[1]


def contents(gcfg: GuardConfig, documents: bool = False) -> List[Item]:
    """Ce qui partirait, fichier par fichier."""
    out = []
    for top, path in places(gcfg).items():
        if os.path.isfile(path):
            out.append(Item(top, path, _group(top)))
        for folder, _dirs, names in os.walk(path):
            inside = "/".join([top, *os.path.relpath(folder, path).replace("\\", "/").split("/")]).removesuffix("/.")
            if inside.startswith(PASSING) or (inside.startswith(YOURS) and not documents):
                continue
            out += [Item(f"{inside}/{n}", os.path.join(folder, n), _group(top)) for n in sorted(names)
                    if not n.endswith((".tmp", ".lock", "-wal", "-shm"))]
    return out


def follows(name: str) -> bool:
    """Ce réglage vaut-il sur toute machine ? Jamais une clé, un mot de passe, ni
    un verrou ou une limite de l'argent réel."""
    if SECRET.search(name) or name in STAYS:
        return False
    return any(re.fullmatch(re.sub(r"<\w+>", "[A-Z0-9]+", known), name) for family, rows in reglages.SETTINGS
               if family.startswith(FAMILIES) for known in rows)


def settings(env: Mapping[str, str]) -> Tuple[Dict[str, str], List[str]]:
    """Les réglages qui partent avec leur valeur, et les noms de ceux à saisir
    de nouveau là-bas (clés, mots de passe, adresses), jamais leur valeur."""
    given = {name: value for name, value in env.items() if (value or "").strip()}
    return ({name: value for name, value in given.items() if follows(name)},
            sorted(name for name in given if SECRET.search(name) and reglages.setting(name)))


# ══════════════════════════════════════════════════════════════════════
# Exporter
# ══════════════════════════════════════════════════════════════════════

def _pour(source: IO[bytes], target: IO[bytes], most: Optional[int] = None) -> Tuple[int, str]:
    """Recopie un flux ; sa taille et son empreinte. Au-delà de `most`, s'arrête."""
    size, seen = 0, hashlib.sha256()
    while chunk := source.read(BLOCK):
        size += len(chunk)
        if most is not None and size > most:
            break
        seen.update(chunk)
        target.write(chunk)
    return size, seen.hexdigest()


def _pack(zf: zipfile.ZipFile, item: Item, spare: str) -> Dict[str, Any]:
    """Un fichier dans l'archive. Une base part par une copie que fait SQLite :
    le bot peut continuer à y écrire."""
    path = item.path
    if item.name.endswith(".db"):
        found = sauvegarde.copy_base(path, spare)
        if found != "ok":
            raise Refused(f"La base {item.name} est abîmée ({found[:80]}) : rien n'a été exporté. Commande restaurer-base.")
        path = spare
    info = zipfile.ZipInfo.from_file(path, item.name, strict_timestamps=False)
    info.compress_type = zipfile.ZIP_DEFLATED
    with open(path, "rb") as source, zf.open(info, "w", force_zip64=True) as out:
        size, sha = _pour(source, out)
    return {"name": item.name, "size": size, "sha256": sha}


def export(target: str, documents: bool = False, gcfg: Optional[GuardConfig] = None) -> Dict[str, Any]:
    """Écrit l'archive ; ce qu'elle contient. Refusé si le compte Live est en service."""
    gcfg = gcfg or load_guard_config_from_env()
    if gcfg.run_mode == "live":
        raise Refused("Le compte Live est en service ici : un même compte Binance ne doit jamais avoir deux bots. Revenez en "
                      "Démo (comptes retour), déménagez, puis passez en Live là-bas.")
    kept, redo = settings(file_settings() or {})
    rows: List[Dict[str, Any]] = []
    draft = target + ".tmp"
    with tempfile.TemporaryDirectory(prefix="trendguard_", dir=os.path.dirname(os.path.abspath(target))) as spare:
        try:
            with zipfile.ZipFile(draft, "w", zipfile.ZIP_DEFLATED) as zf:
                for item in contents(gcfg, documents):
                    try:
                        rows.append(_pack(zf, item, os.path.join(spare, "base.db")))
                    except FileNotFoundError:          # le bot l'a effacé entre-temps
                        continue
                told = {"format": FORMAT, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "version": registre.git_version(), "documents": documents, "files": rows, "settings": kept, "redo": redo}
                zf.writestr(MANIFEST, json.dumps(told, ensure_ascii=False, indent=1))
            os.chmod(draft, 0o600)
            autonomy.replace_file(draft, target)
        finally:
            with contextlib.suppress(OSError):
                os.remove(draft)
    return told


# ══════════════════════════════════════════════════════════════════════
# Vérifier et importer
# ══════════════════════════════════════════════════════════════════════

def _allowed(name: str, known: Mapping[str, str]) -> bool:
    """Ce nom désigne-t-il une chose que le bot déménage, et rien d'autre ?"""
    parts = name.split("/")
    return parts[0] in known and all(p and p not in (".", "..") and "\\" not in p and ":" not in p for p in parts)


def manifest(zf: zipfile.ZipFile, known: Mapping[str, str]) -> Dict[str, Any]:
    """Ce que l'archive dit contenir, vérifié contre ce qu'elle contient."""
    try:
        told = json.loads(zf.read(MANIFEST))
        names = {str(f["name"]): int(f["size"]) for f in told["files"]}
        version = int(told["format"])
    except (KeyError, ValueError, TypeError):
        raise Refused("Ce fichier n'est pas une archive du bot (demenager exporter).") from None
    if version > FORMAT:
        raise Refused("Cette archive vient d'une version plus récente du bot : mettez celui-ci à jour d'abord.")
    inside = {i.filename: i.file_size for i in zf.infolist() if i.filename != MANIFEST}
    if inside != names or len(told["files"]) != len(names) or not all(_allowed(n, known) for n in names):
        raise Refused("L'archive ne contient pas ce qu'elle annonce : elle est abîmée. Refaites-la.")
    return dict(told)


def unpack(path: str, known: Mapping[str, str], folder: str = "") -> Dict[str, Any]:
    """Relit l'archive entière, chaque fichier vérifié (taille, empreinte), et
    l'ouvre dans `folder` s'il est donné ; ce qu'elle contient."""
    try:
        with zipfile.ZipFile(path) as zf:
            told = manifest(zf, known)
            need = sum(f["size"] for f in told["files"]) / GB + SPARE
            if folder and need > shutil.disk_usage(folder).free / GB:
                raise Refused(f"Pas assez de place sur le disque : il faut {fr(need, '.1f')} Go libres.")
            for f in told["files"]:
                target = os.path.join(folder, *f["name"].split("/")) if folder else os.devnull
                if folder:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(f["name"]) as source, open(target, "wb") as out:
                    if _pour(source, out, f["size"]) != (f["size"], f["sha256"]):
                        raise Refused(f"L'archive est abîmée ({f['name']}) : rien n'a été modifié. Refaites-la.")
    except (zipfile.BadZipFile, EOFError, NotImplementedError):
        raise Refused("L'archive ne se lit pas, ou n'est pas arrivée entière : rien n'a été modifié.") from None
    return told


def check(path: str) -> Dict[str, Any]:
    """Une archive relue entière, sans rien mettre en place."""
    return unpack(path, places(load_guard_config_from_env()))


def why_keep(gcfg: GuardConfig, now: datetime) -> str:
    """Pourquoi ne pas remplacer l'essai qui est ici, ou « » : il a déjà acheté,
    ou il dure depuis plus d'une semaine."""
    st = read_state(places(gcfg)[BASE])
    trades, held = len(st.get("trades") or []), len((st.get("paper") or {}).get("holdings") or {})
    born = v29._parse_iso(str(st.get("started_at") or ""))
    if trades or held or (born is not None and now - born > YOUNG):
        return (f"Un essai est déjà en cours ici{f' depuis le {jour(born)}' if born else ''} : {trades} trade(s), {held} position(s). "
                "Pour le remplacer (il sera rangé à côté) : ajoutez --remplacer.")
    return ""


@contextlib.contextmanager
def alone(gcfg: GuardConfig) -> Iterator[None]:
    """Le bot et son panneau sont fermés, et le restent le temps de l'opération."""
    if listens("127.0.0.1", v29._env_i("PANEL_PORT", 8765)):
        raise Refused("Le panneau est ouvert : fermez-le, et arrêtez le bot (python trendguard_bot.py stop), puis recommencez.")
    try:
        locks = v29.acquire_instance_locks(gcfg.lock_file, gcfg.db_file)
    except SystemExit:
        raise Refused("Le bot est en marche : arrêtez-le (python trendguard_bot.py stop), attendez une minute, puis "
                      "recommencez.") from None
    try:
        yield
    finally:
        v29.release_locks(locks)


def _units(names: Sequence[str], known: Mapping[str, str]) -> List[str]:
    """Ce que ces fichiers remplacent, d'un bloc : tout l'essai d'ici, un dossier
    de marchés ; dans l'Atelier, chaque dossier à part, et vos fichiers d'origine
    restent où ils sont tant que l'archive n'en apporte pas."""
    out = {"/".join(n.split("/")[:2]) if n.startswith(f"{LEARNT}/") else n.split("/", 1)[0] for n in names}
    if BASE in out:
        out |= {name for name in known if name.startswith("trendguard_paper")}
    if any(n.startswith(f"{LEARNT}/") for n in out) and os.path.isdir(known[LEARNT]):
        out |= {f"{LEARNT}/{n}" for n in os.listdir(known[LEARNT]) if f"{LEARNT}/{n}" not in (YOURS, PASSING)}
    return sorted(out)


def _swap(news: str, old: str, known: Mapping[str, str], units: Sequence[str]) -> None:
    """Met en place ce qui est rangé dans `news` ; ce que cela remplace va dans
    `old`. Au premier obstacle, tout revient comme avant."""
    done: List[Tuple[str, str]] = []            # (d'où, vers où), dans l'ordre

    def move(source: str, target: str) -> None:
        for ext in ("", *sauvegarde.WORKING):          # une base et ses fichiers de travail ne se séparent pas
            if os.path.exists(source + ext):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                autonomy.replace_file(source + ext, target + ext)
                done.append((source + ext, target + ext))
    try:
        for unit in units:
            top, *rest = unit.split("/")
            here = os.path.join(known[top], *rest)
            move(here, os.path.join(old, *unit.split("/")))
            move(os.path.join(news, *unit.split("/")), here)
    except OSError:
        for source, target in reversed(done):
            autonomy.replace_file(target, source)
        raise


def install(path: str, replace: bool = False, gcfg: Optional[GuardConfig] = None, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Met l'archive en place ; ce qu'elle contenait, et où est rangé ce qui
    était là (`aside`)."""
    gcfg, now = gcfg or load_guard_config_from_env(), now or datetime.now(timezone.utc)
    if gcfg.run_mode == "live":
        raise Refused("Le compte Live est en service ici : une archive ne remplace jamais un bot qui tient de l'argent réel.")
    why = "" if replace else why_keep(gcfg, now)
    if why:
        raise Refused(why)
    known = places(gcfg)
    with alone(gcfg), tempfile.TemporaryDirectory(prefix=".demenagement_", dir=v29.FILES_DIR) as folder:
        told = unpack(path, known, folder)
        units = _units([f["name"] for f in told["files"]], known)
        values = {k: str(v) for k, v in dict(told.get("settings") or {}).items() if follows(k) and not fixed_at_launch(k)}
        aside = _exchange(folder, known, units, values, now)
    return {**told, "aside": aside, "applied": sorted(values)}


def _exchange(news: str, known: Mapping[str, str], units: Sequence[str], values: Dict[str, str], now: datetime) -> str:
    """Met en place ce que contient `news`, avec ses réglages, et range ce qui
    était là dans un dossier à côté, d'où `annuler` le reprendra : ce dossier."""
    before = file_settings() or {}
    while os.path.exists(aside := os.path.join(v29.FILES_DIR, f"{ASIDE}{now:%Y-%m-%d_%H%M%S}")):
        now += timedelta(seconds=1)                    # un dossier par déménagement ; `annuler` reprend le dernier
    os.makedirs(aside)
    autonomy.write_json(os.path.join(aside, MANIFEST), {"units": list(units), "settings": {k: before.get(k, "") for k in values}})
    _swap(news, aside, known, units)
    if values:
        change_settings(values)
    return aside


def undo(gcfg: Optional[GuardConfig] = None, now: Optional[datetime] = None) -> str:
    """Remet ce que le dernier déménagement a remplacé ; ce qu'il avait apporté,
    et ce que le bot en a fait depuis, est rangé à son tour : ce dossier-là."""
    gcfg, now = gcfg or load_guard_config_from_env(), now or datetime.now(timezone.utc)
    kept = sorted(n for n in os.listdir(v29.FILES_DIR) if n.startswith(ASIDE) and os.path.isfile(os.path.join(v29.FILES_DIR, n, MANIFEST)))
    if not kept:
        raise Refused("Aucun déménagement à annuler ici.")
    old = os.path.join(v29.FILES_DIR, kept[-1])
    told = autonomy.read_strict(os.path.join(old, MANIFEST))
    known = places(gcfg)
    with alone(gcfg):
        aside = _exchange(old, known, [u for u in told["units"] if _allowed(u, known)],
                          {k: str(v) for k, v in told["settings"].items() if follows(k)}, now)
        os.remove(os.path.join(old, MANIFEST))
        if not folder_size(old):                       # tout en est sorti : il ne reste que des dossiers vides
            shutil.rmtree(old)
    return aside


# ══════════════════════════════════════════════════════════════════════
# La commande
# ══════════════════════════════════════════════════════════════════════

def summary(rows: Sequence[Tuple[str, int]]) -> List[str]:
    """Une ligne par groupe : combien de fichiers, combien de mégaoctets."""
    out = []
    for group in GROUPS:
        sizes = [size for name, size in rows if _group(name) == group]
        if sizes:
            out.append(f"  {group} : {len(sizes)} fichier(s), {fr(sum(sizes) / 1e6, ',.1f')} Mo")
    return out


def _told(kept: Mapping[str, str], redo: Sequence[str]) -> List[str]:
    return ([f"  Réglages qui suivent : {', '.join(sorted(kept))}"] if kept else []) + (
        [f"  À saisir de nouveau là-bas (jamais dans l'archive) : {', '.join(redo)}"] if redo else [])


def look(documents: bool) -> List[str]:
    """Ce qui partirait d'ici."""
    gcfg = load_guard_config_from_env()
    rows = [(i.name, os.path.getsize(i.path)) for i in contents(gcfg, documents)]
    kept, redo = settings(file_settings() or {})
    yours = os.path.join(v29.FILES_DIR, *YOURS.split("/"))
    out = ["Ce qui déménagerait :", *summary(rows), *_told(kept, redo)]
    if not documents and os.path.isdir(yours):
        out.append(f"  Restent ici : les fichiers de votre Atelier ({fr(folder_size(yours) / 1e6, ',.0f')} Mo), avec --documents ils "
                   "partent aussi. Leur texte, déjà lu, part avec ce que le bot a appris.")
    return out


def _export(target: str, documents: bool) -> int:
    """`exporter` ; « - » : l'archive sort du programme, les phrases vont à côté."""
    piped = target == "-"
    say = sys.stderr if piped else sys.stdout
    name = f"demenagement_{datetime.now(timezone.utc):%Y-%m-%d}.zip"
    path = os.path.join(v29.FILES_DIR, f".{name}") if piped else target or os.path.join(v29.FILES_DIR, name)
    try:
        told = export(path, documents)
        for line in ("Dans l'archive :", *summary([(f["name"], f["size"]) for f in told["files"]]), *_told(told["settings"], told["redo"])):
            print(line, file=say)
        if piped:
            with open(path, "rb") as fh:
                shutil.copyfileobj(fh, sys.stdout.buffer)
            sys.stdout.buffer.flush()
        else:
            print(f"✅ {path} ({fr(os.path.getsize(path) / 1e6, ',.1f')} Mo). Aucune clé, aucun mot de passe.")
    finally:
        if piped:
            with contextlib.suppress(OSError):
                os.remove(path)
    return 0


def _import(source: str, replace: bool) -> int:
    """`importer` ; « - » : l'archive arrive par l'entrée du programme."""
    if source != "-":
        told = install(source, replace)
    else:
        with tempfile.TemporaryDirectory(prefix=".demenagement_", dir=v29.FILES_DIR) as folder:
            path = os.path.join(folder, "recu.zip")
            with open(path, "wb") as out:
                shutil.copyfileobj(sys.stdin.buffer, out)
            told = install(path, replace)
    print("\n".join([f"✅ En place, tel qu'au {jour(told['at'])} :", *summary([(f["name"], f["size"]) for f in told["files"]]),
                     *_told(dict.fromkeys(told["applied"], ""), told["redo"]),
                     f"  Ce qui était là est rangé dans {os.path.basename(told['aside'])} (demenager annuler le remet).",
                     "Le bot reprend cet essai à son prochain démarrage. Arrêtez-le là d'où il vient : deux essais se "
                     "suivraient sans se ressembler."]))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """La commande `demenager`."""
    ap = argparse.ArgumentParser(description="Déménager le bot vers une autre machine (docs/SERVEUR.md)")
    ap.add_argument("action", nargs="?", default="voir", choices=("voir", "exporter", "importer", "annuler"))
    ap.add_argument("fichier", nargs="?", default="", help="l'archive ; « - » : la sortie ou l'entrée du programme")
    ap.add_argument("--documents", action="store_true", help="(voir, exporter) avec les fichiers de votre Atelier")
    ap.add_argument("--remplacer", action="store_true", help="(importer) à la place d'un essai déjà commencé, rangé à côté")
    args = ap.parse_args(argv)
    if args.action == "importer" and not args.fichier:
        ap.error("dites quel fichier importer")
    try:
        if args.action == "exporter":
            return _export(args.fichier, args.documents)
        if args.action == "importer":
            return _import(args.fichier, args.remplacer)
        if args.action == "annuler":
            print(f"✅ Comme avant le déménagement. Ce qu'il avait apporté est rangé dans {os.path.basename(undo())}.")
            return 0
        print("\n".join(look(args.documents)))
        return 0
    except (Refused, OSError) as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
