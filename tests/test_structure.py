"""Règles de structure du code (docs/ARCHITECTURE.md), vérifiées à chaque
envoi : sens des dépendances, modules et fonctions longues documentés."""
import ast
import pathlib
import re
import shutil

import pytest

import conftest
from research import diagnostic_code as dc
from trendguard.markdown import format_markdown
from trendguard.texte import decimales_prix, en, fr, fr_plain, jour, jour_heure, prix, quantite

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROJECT = {"trendguard", "panel", "research", "v29"}
# Qui a le droit d'importer qui (docs/ARCHITECTURE.md, « Dépendances »).
ALLOWED = {"trendguard": {"v29"}, "panel": {"trendguard", "v29"},
           "research": {"trendguard", "v29"}, "v29": set()}
LONG = 25                   # lignes : au-delà, une fonction publique a une docstring


def _modules(*packages):
    for pkg in packages:
        for path in sorted((ROOT / pkg).rglob("*.py")):
            yield pkg, path, ast.parse(path.read_text(encoding="utf-8"))


def _imported(tree):
    """(ligne, paquet du projet) pour chaque import absolu d'un module."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module.split(".")[0]
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name.split(".")[0]


def test_dependencies_go_one_way():
    """research et panel s'appuient sur trendguard, trendguard sur v29, jamais
    l'inverse. Seule exception : la ligne de commande lance le panneau."""
    wrong = []
    for pkg, path, tree in _modules(*ALLOWED):
        rel = path.relative_to(ROOT).as_posix()
        for line, target in _imported(tree):
            if target in PROJECT and target != pkg and target not in ALLOWED[pkg] \
                    and (rel, target) != ("trendguard/cli.py", "panel"):
                wrong.append(f"{rel}:{line} importe {target}")
    assert not wrong, wrong


def test_every_script_of_the_panel_opens_without_the_network():
    """sw.js garde l'interface pour l'ouvrir hors ligne : un script oublié la
    laisserait blanche. Les langues au dictionnaire partiel se chargent à la
    demande."""
    static = ROOT / "panel" / "static"
    shell = (static / "sw.js").read_text(encoding="utf-8")
    scripts = {"/" + p.relative_to(static).as_posix() for p in (static / "js").rglob("*.js")}
    scripts -= {f"/js/i18n/{lang}.js" for lang in ("ar", "de", "es", "pt", "ru", "zh")}
    assert not {s for s in scripts if f'"{s}"' not in shell}


def test_every_module_says_what_it_is_for():
    missing = [path.relative_to(ROOT).as_posix() for _pkg, path, tree in _modules(*ALLOWED)
               if ast.get_docstring(tree) is None]
    assert not missing, missing


def test_every_module_has_its_line_in_the_map():
    """docs/ARCHITECTURE.md dit le rôle de chaque module, dans la partie de
    son paquet : un module ajouté sans sa ligne ne se retrouve plus."""
    parts = {p.split("\n", 1)[0]: p for p in
             (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8").split("\n## ")}
    missing = []
    for pkg, path, _tree in _modules(*ALLOWED):
        part = next(text for title, text in parts.items() if f"`{pkg}/`" in title)
        if path.name != "__init__.py" and f"`{path.name}`" not in part:
            missing.append(path.relative_to(ROOT).as_posix())
    assert not missing, missing


def test_long_public_functions_are_documented():
    """Toute fonction publique de 25 lignes ou plus dit ce qu'elle fait (le
    moteur v29, stable, est laissé tel quel)."""
    missing = []
    for _pkg, path, tree in _modules("trendguard", "panel", "research"):
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and not node.name.startswith("_") \
                    and node.end_lineno - node.lineno + 1 >= LONG \
                    and ast.get_docstring(node) is None:
                missing.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno} {node.name}")
    assert not missing, missing


def test_no_very_long_function():
    """Au-delà de 100 lignes, une fonction se découpe en étapes nommées. Trois
    restent entières, exprès : la boucle de la règle gelée, la décision du jour
    et l'achat, où chaque contrôle se lit dans l'ordre."""
    whole = {"trendguard/trend_strategy.py backtest", "trendguard/bot.py daily_decision",
             "trendguard/bot_execution.py _execute_entry"}
    long = {f"{f['file']} {f['name']}" for f in dc.functions(dc.read_sources(str(ROOT)))
            if f["lines"] > 100 and not f["file"].startswith("v29/")}
    assert long == whole, long ^ whole


def test_french_numbers_come_from_one_function():
    """Virgule décimale, espace des milliers, signe moins : trendguard.texte.fr,
    pas un remplacement local (le laboratoire garde le sien, qui écrit aussi
    « 0,00 » pour −0,00)."""
    local = []
    for _pkg, path, _tree in _modules("trendguard", "panel", "research"):
        rel = path.relative_to(ROOT).as_posix()
        if rel in ("trendguard/texte.py", "trendguard/strategy_lab.py"):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(f'.replace("{a}", "{b}")' in line
                   for a, b in ((".", ","), (",", " "), ("-", "−"))):
                local.append(f"{rel}:{n}")
    assert not local, local


def test_french_number_writing():
    assert fr(1234.5, ",.1f") == "1 234,5" and fr(-0.5) == "−0,50" and fr(2.1, "+.1f") == "+2,1"
    assert [en(1234.5, ",.1f"), en(-0.5), en(-0.04, "+.1f")] == ["1,234.5", "−0.50", "+0.0"]      # Rachelle en anglais
    # Un nombre arrondi à zéro n'a pas de signe : jamais « −0,0 % ».
    assert [fr(-0.001, ".1f"), fr(-0.04, "+.1f"), fr(-0.06, ".1f"), fr(float("-inf"), ".1f")] == [
        "0,0", "+0,0", "−0,1", "−inf"]
    # Colonnes alignées : la largeur demandée reste la même sans le signe.
    assert [fr(-0.04, "6.1f"), fr(-0.001, ">8.2f"), fr(-0.001, "+9.2f"), fr(-2.5, "6.1f")] == [
        "   0,0", "    0,00", "    +0,00", "  −2,5"]
    # Dates à la française ; prix minuscules (PEPE) avec quatre chiffres significatifs.
    assert [jour("2026-11-24"), jour("2026-11-24T01:11:28+00:00"), jour(None), jour("hier")] == [
        "24/11/2026", "24/11/2026", "", "hier"]
    assert [jour_heure("2026-10-01T00:31:00+00:00"), jour_heure("2026-10-01 09:05 UTC"),
            jour_heure("2026-10-01"), jour_heure(None), jour_heure("bientôt")] == [
        "01/10/2026 à 00:31", "01/10/2026 à 09:05", "01/10/2026", "", "bientôt"]
    # Environ quatre chiffres significatifs, comme fpx dans le panneau.
    assert [decimales_prix(x) for x in (84_000.0, 150.0, 2.5, 0.25, 0.05, 0.0000046, 0.0)] == [
        0, 1, 3, 4, 5, 9, 4]
    # Jamais de puissance de dix : « 4,6e−06 » et « 2,173913e+08 » avec '.6g' et '.8g'.
    assert [prix(x) for x in (84_123.4, 150.35, 2.5123, 0.0000046)] == [
        "84 123", "150,3", "2,512", "0,000004600"]
    assert [quantite(x) for x in (217_391_304.3478, 0.00012, 5.0)] == ["217 391 300", "0,00012", "5"]
    assert fr(0.0000046, f".{decimales_prix(0.0000046)}f") == "0,000004600"
    # Écrit en entier : ni décimale inutile, ni puissance de dix, ni bruit des flottants.
    assert [fr_plain(x) for x in (0.00001, 84000.10, 5.0, -0.5, -1e-12, 353.70000000000005)] == [
        "0,00001", "84 000,1", "5", "−0,5", "0", "353,7"]


def test_a_finding_about_the_pc_is_worded_once():
    """Alimentation, disque, mémoire : le rapport quotidien écrit le constat,
    le centre de sécurité du panneau le reprend (mêmes seuils, mêmes mots)."""
    for words in ("SUR BATTERIE", "Go libres sur", "réservés aux programmes"):
        where = [path.relative_to(ROOT).as_posix() for _pkg, path, _tree in _modules("trendguard", "panel")
                 if words in path.read_text(encoding="utf-8")]
        assert len(where) == 1 and where[0].startswith("trendguard/report_"), (words, where)


def test_bot_files_are_read_and_written_by_one_pair_of_functions():
    """Les fichiers JSON du bot (superviseur, évolution, rapport, sélection,
    pause des alertes) : autonomy.read_json et autonomy.write_json."""
    own = []
    for _pkg, path, _tree in _modules("trendguard"):
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        if rel != "trendguard/autonomy.py" and ("json.dump(" in text or "os.replace(" in text):
            own.append(rel)
    assert not own, own


def test_a_state_file_read_loosely_is_never_rewritten():
    """`autonomy.read_json` rend du vide quand le fichier est occupé ou abîmé :
    c'est fait pour l'affichage. Réécrire ce vide effacerait l'état ; pour
    modifier un fichier : `autonomy.read_to_rewrite`. Exceptions : deux caches
    que le bot sait refaire en entier."""
    caches = {"trendguard/courtiers.py load_markets", "trendguard/etude.py follow"}
    risky = set()
    for _pkg, path, tree in _modules("trendguard", "panel", "v29"):
        for f in ast.walk(tree):
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                calls = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                         for n in ast.walk(f) if isinstance(n, ast.Call)}
                if "read_json" in calls and calls & {"write_json", "write_text"}:
                    risky.add(f"{path.relative_to(ROOT).as_posix()} {f.name}")
    assert risky == caches, risky ^ caches


def test_programs_are_launched_by_one_function():
    """Le panneau n'a pas de console : un programme lancé sans précaution y
    ouvre une fenêtre noire, et ce qu'il écrit se perd. Une commande passe par
    `systeme.run` (du texte) ou `systeme.quiet` (des octets) ; ne lancent
    eux-mêmes que ceux qui démarrent un programme qui reste (le bot, son
    superviseur, le panneau, l'environnement propre, le lanceur d'un serveur)."""
    own = {"trendguard/systeme.py", "trendguard/autonomy.py", "trendguard/environnement.py", "trendguard/service.py", "panel/control.py"}
    launch = {"subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput"},
              "os": {"system", "popen", "startfile"}}
    direct = set()
    for _pkg, path, tree in _modules("trendguard", "panel", "v29"):
        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.attr in launch.get(n.value.id, ()) \
                    or isinstance(n, ast.ImportFrom) and {a.name for a in n.names} & launch.get(n.module or "", set()):
                direct.add(path.relative_to(ROOT).as_posix())
    assert direct == own, direct ^ own


def test_a_swallowed_failure_says_why():
    """Un `except` large qui ne fait rien de l'erreur (pass, continue, valeur
    vide) porte son explication en commentaire, ou rend le message : sans elle,
    une vraie panne passe inaperçue."""
    quiet = (ast.Pass, ast.Continue, ast.Break)
    plain = (ast.Constant, ast.Dict, ast.List, ast.Tuple, ast.Name)
    silent = []
    for _pkg, path, tree in _modules(*ALLOWED):
        lines = path.read_text(encoding="utf-8").splitlines()
        for h in ast.walk(tree):
            if not isinstance(h, ast.ExceptHandler):
                continue
            broad = h.type is None or any(isinstance(x, ast.Name) and x.id in ("Exception", "BaseException")
                                          for x in ast.walk(h.type))
            told = h.name and any(isinstance(x, ast.Name) and x.id == h.name for b in h.body for x in ast.walk(b))
            says_nothing = all(isinstance(b, quiet) or isinstance(b, ast.Return)
                               and (b.value is None or isinstance(b.value, plain)) for b in h.body)
            if broad and says_nothing and not told and not any("#" in x for x in lines[h.lineno - 2:h.end_lineno]):
                silent.append(f"{path.relative_to(ROOT).as_posix()}:{h.lineno}")
    assert not silent, silent


def _exported(text):
    """Les noms que ce script donne aux autres."""
    names = set(re.findall(r"^export (?:async )?(?:function\*?|const|let|class) ([\w$]+)", text, re.M))
    for line in re.findall(r"^export (?:const|let) (.*)$", text, re.M):                  # « export let a = 1, b = 2 »
        names |= set(re.findall(r"(?:^|, )([\w$]+) = ", line))
    for group in re.findall(r"^export (?:const |let )?\{([^}]*)\}", text, re.M):
        names |= {part.split(" as ")[-1].split(":")[-1].strip() for part in group.split(",") if part.strip()}
    return names


def test_every_name_a_script_asks_for_is_given_by_the_other():
    """Un nom que l'autre fichier ne donne plus arrête tout le panneau : une page
    vide, sans message. ESLint ne le voit pas ; Chrome, si, mais bien plus tard
    (une fonction déplacée de valeurs.js à core.js, 30/12/2026)."""
    root = ROOT / "panel" / "static" / "js"
    given = {p.resolve(): _exported(p.read_text(encoding="utf-8")) for p in root.rglob("*.js")}
    asked, wrong = 0, []
    for path in given:
        for names, source in re.findall(r"^import \{([^}]*)\} from \"(\.[^\"]+)\"", path.read_text(encoding="utf-8"), re.M):
            other = (path.parent / source).resolve()
            for name in (n.split(" as ")[0].strip() for n in names.split(",") if n.strip()):
                asked += 1
                if name not in given.get(other, set()):
                    wrong.append(f"{path.relative_to(root.resolve()).as_posix()} demande {name} à {source}")
    assert asked > 500 and wrong == []


def test_code_diagnostic_finds_repeats_unused_names_and_imports(tmp_path):
    block = "\n".join(f"    total_{i} = compute_something(first_argument, second_argument, {i})"
                      for i in range(6))
    for pkg in ("trendguard", "research", "tests"):
        (tmp_path / pkg).mkdir()
    (tmp_path / "trendguard" / "a.py").write_text(
        f'"""A."""\nfrom research import b\n\n\ndef used():\n{block}\n\n\n'
        "def never_called():\n    return used()\n", encoding="utf-8")
    (tmp_path / "research" / "b.py").write_text(
        f'"""B."""\nfrom trendguard.a import used\nfrom trendguard.a import b\n\n\ndef other():\n{block}\n', encoding="utf-8")
    (tmp_path / "tests" / "test_b.py").write_text("from research.b import other\n",
                                                  encoding="utf-8")
    m = dc.measure(str(tmp_path))
    assert (m["modules"], m["functions"]) == (2, 3)
    assert m["dependencies"] == {("research", "trendguard"): 1, ("trendguard", "research"): 1}
    assert m["unused"] == [("never_called", "trendguard/a.py")] and m["tested_only"] == [("other", "research/b.py")]
    assert m["cycles"] == ["research.b", "trendguard.a"]                      # a et b s'importent l'un l'autre
    assert m["second_hand"] == ["research.b:3 importe b de trendguard.a"]     # a ne fait que l'importer
    assert [sorted(f for f, _line in zone) for zone in m["duplicates"]] == [
        ["research/b.py", "trendguard/a.py"]]
    text = dc.render(m)
    assert "never_called" in text and format_markdown(text) == text


def test_code_diagnostic_of_this_repository():
    """Le dépôt lui-même : rien d'inutilisé hors du moteur v29, le bot
    n'importe pas les études, aucun import en rond, et chaque nom s'importe du
    module qui le définit."""
    m = dc.measure(str(ROOT))
    assert m["modules"] > 50 and not m["undocumented"]
    assert ("trendguard", "research") not in m["dependencies"]
    unused = [f"{name} ({rel})" for name, rel in m["unused"] if not rel.startswith("v29/")]
    assert not unused, f"jamais utilisés (à retirer, ou à ajouter à HOOKS) : {unused}"
    # Écrits pour être contrôlés : l'enveloppe des contrats, les actions critiques du panneau et leur auteur.
    tested = {name for name, rel in m["tested_only"] if not rel.startswith("v29/")}
    assert tested == {"actor_type", "critical_actions", "envelope"}, tested
    assert not m["cycles"] and not m["second_hand"], (m["cycles"], m["second_hand"])


def test_no_real_internet_address_is_published():
    """Le dépôt est public : aucune adresse Internet réelle (celle du PC du
    propriétaire, par exemple) dans les fichiers publiés. Seules les adresses
    privées, locales et d'exemple (192.0.2.x, 198.51.100.x, 203.0.113.x)
    sont permises."""
    import ipaddress
    import shutil
    import subprocess
    if not shutil.which("git") or not (ROOT / ".git").exists():
        return
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    found = []
    for name in files:
        path = ROOT / name
        if path.suffix.lower() in {".png", ".ico", ".db", ".pdf", ".woff2"} or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])", text):
            try:
                ip = ipaddress.ip_address(m.group(1))
            except ValueError:
                continue
            if ip.is_global:
                found.append(f"{name} : {m.group(1)}")
    assert not found, "adresses réelles publiées : " + ", ".join(found)


def test_no_test_can_touch_the_files_of_the_bot(tmp_path):
    """La garde de conftest.py : un dossier du bot ne s'efface pas (demandé sans
    rien effacer) ; un dossier d'essai du même nom, si, même sous Linux où ses
    fichiers s'effacent un à un à partir du dossier ouvert."""
    with pytest.raises(RuntimeError, match="data_atelier"):
        conftest._guard("shutil.rmtree", (str(ROOT / "data_atelier"), None))
    conftest._refused.clear()
    (tmp_path / "data_atelier" / "cours").mkdir(parents=True)
    (tmp_path / "data_atelier" / "trendguard_savoir.db").write_text("x", encoding="utf-8")
    shutil.rmtree(tmp_path / "data_atelier")
    assert not conftest._refused and not (tmp_path / "data_atelier").exists()
