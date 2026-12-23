"""Diagnostic du code : mesures reproductibles de sa structure, en lecture
seule.

    python -m research.diagnostic_code

Taille des modules et des fonctions, complexité (nombre de branches), zones
de code répété, noms jamais utilisés ou utilisés par les seuls tests, sens des
dépendances entre paquets, imports en rond ou de seconde main. Ce sont les
mesures de docs/DIAGNOSTIC_CODE.md ; les règles qui en découlent sont vérifiées
par tests/test_structure.py.
"""

from __future__ import annotations

import argparse
import ast
import collections
import functools
import os
import re
import sys
from typing import Any, Dict, Iterable, Iterator, List, Optional, Set, Tuple

import v29
from trendguard.markdown import format_markdown
from trendguard.texte import fr

PACKAGES = ("trendguard", "v29", "panel", "research")
ENTRY = "trendguard_bot.py"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LONG = 25                   # lignes : au-delà, une fonction publique a une docstring
WINDOW = 6                  # lignes identiques d'affilée pour parler de code répété…
MIN_CHARS = 160             # … assez longues pour ne pas être un hasard
BRANCHES = (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.BoolOp, ast.IfExp,
            ast.ExceptHandler, ast.comprehension, ast.AsyncFor, ast.AsyncWith)
TRIVIAL = {"try:", "else:", "finally:", ")", "]", "}", "return", "pass"}
# Appelées par Python, pytest ou le serveur HTTP, jamais par le code du dépôt.
HOOKS = {"main", "do_GET", "do_HEAD", "do_POST", "log_message", "formatTime",
         "handle_starttag", "handle_endtag", "handle_data",          # html.parser (documents.py)
         "pytest_runtest_logreport"}
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


@functools.lru_cache(maxsize=None)
def _tree(source: str) -> ast.Module:
    """Le code lu une seule fois, quelle que soit la mesure."""
    return ast.parse(source)


def _python_files(folder: str) -> List[str]:
    out = []
    for where, _dirs, names in os.walk(folder):
        if "__pycache__" not in where:
            out += [os.path.join(where, n) for n in names if n.endswith(".py")]
    return sorted(out)


def read_sources(root: str) -> Dict[str, str]:
    """Code Python du dépôt, hors tests : chemin relatif → source."""
    paths = [os.path.join(root, ENTRY)] if os.path.exists(os.path.join(root, ENTRY)) else []
    for pkg in PACKAGES:
        paths += _python_files(os.path.join(root, pkg))
    return {os.path.relpath(p, root).replace(os.sep, "/"): _read(p) for p in paths}


def functions(sources: Dict[str, str]) -> List[Dict[str, Any]]:
    """Chaque fonction : fichier, nom, ligne, longueur, nombre de branches
    (complexité) et présence d'une docstring."""
    out = []
    for rel, src in sources.items():
        for node in ast.walk(_tree(src)):
            if isinstance(node, FUNCTION):
                out.append({"file": rel, "name": node.name, "line": node.lineno,
                            "lines": node.end_lineno - node.lineno + 1,
                            "branches": 1 + sum(isinstance(n, BRANCHES) for n in ast.walk(node)),
                            "doc": ast.get_docstring(node) is not None})
    return out


def duplicates(sources: Dict[str, str]) -> List[List[Tuple[str, int]]]:
    """Zones de code répété : WINDOW lignes identiques d'affilée (lignes
    vides, commentaires, ponctuation seule et imports ignorés : deux modules
    peuvent importer les mêmes noms sans répéter de logique) à deux endroits
    au moins. Les emplacements voisins, à dix lignes près, font une seule
    zone."""
    seen: Dict[str, List[Tuple[str, int]]] = collections.defaultdict(list)
    for rel, src in sources.items():
        lines = [(n, re.sub(r"\s+", " ", text.strip()))
                 for n, text in enumerate(src.splitlines(), 1)]
        lines = [(n, t) for n, t in lines
                 if t and not t.startswith(("#", "import ", "from ")) and t not in TRIVIAL]
        for k in range(len(lines) - WINDOW + 1):
            block = "\n".join(t for _n, t in lines[k:k + WINDOW])
            if len(block) >= MIN_CHARS:
                seen[block].append((rel, lines[k][0]))
    zones: Dict[Tuple[Tuple[str, int], ...], List[Tuple[str, int]]] = {}
    for places in seen.values():
        if len(set(places)) > 1:
            zones.setdefault(tuple(sorted({(f, n // 10) for f, n in places})),
                             sorted(set(places)))
    return sorted(zones.values())


def unused_names(sources: Dict[str, str], root: str) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    """Fonctions et classes dont le nom n'apparaît, dans le code, qu'à sa
    définition (HOOKS mis à part) : celles que personne n'appelle, puis celles
    que seuls les tests appellent. Code peut-être mort."""
    def words(texts: Iterable[str]) -> Dict[str, int]:
        return collections.Counter(w for text in texts for w in re.findall(r"[A-Za-z_]\w*", text))
    code = words(sources.values())
    tests = words(_read(p) for p in _python_files(os.path.join(root, "tests")))
    alone = sorted({(node.name, rel) for rel, src in sources.items() for node in ast.walk(_tree(src))
                    if isinstance(node, FUNCTION + (ast.ClassDef,)) and code[node.name] <= 1
                    and node.name not in HOOKS and not node.name.startswith("__")})
    return [x for x in alone if not tests[x[0]]], [x for x in alone if tests[x[0]]]


def dependencies(sources: Dict[str, str]) -> Dict[Tuple[str, str], int]:
    """Imports d'un paquet du projet vers un autre : (de, vers) → nombre de
    modules importés."""
    edges: Dict[Tuple[str, str], int] = collections.Counter()
    for rel, src in sources.items():
        origin = rel.split("/")[0].replace(".py", "")
        targets = set()
        for node in ast.walk(_tree(src)):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                targets.add(node.module)
            elif isinstance(node, ast.Import):
                targets.update(alias.name for alias in node.names)
        for target in targets:
            pkg = target.split(".")[0]
            if pkg in PACKAGES and pkg != origin:
                edges[(origin, pkg)] += 1
    return dict(sorted(edges.items()))


def _module(rel: str) -> str:
    """trendguard/porte.py → trendguard.porte ; trendguard/__init__.py → trendguard."""
    return rel.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def _module_level(body: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """Instructions exécutées au chargement (dans un if ou un try compris, dans
    une fonction ou une classe non)."""
    for node in body:
        yield node
        if not isinstance(node, FUNCTION + (ast.ClassDef,)):
            yield from _module_level(ast.iter_child_nodes(node))


def module_imports(sources: Dict[str, str]) -> Dict[str, List[Tuple[str, str, int, bool]]]:
    """Imports de chaque module : (module importé, nom, ligne, au chargement ?)."""
    out: Dict[str, List[Tuple[str, str, int, bool]]] = {}
    for rel, src in sources.items():
        tree, here = _tree(src), _module(rel)
        folder = (here if rel.endswith("__init__.py") else here.rpartition(".")[0]).split(".")
        loading = {id(n) for n in _module_level(tree.body)}
        rows = out.setdefault(here, [])
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                above = folder[:len(folder) - node.level + 1] if node.level else []
                base = ".".join([*above, *([node.module] if node.module else [])])
                rows += [(base, a.name, node.lineno, id(node) in loading) for a in node.names]
            elif isinstance(node, ast.Import):
                rows += [(a.name, "", node.lineno, id(node) in loading) for a in node.names]
    return out


def import_cycles(sources: Dict[str, str]) -> List[str]:
    """Modules qui s'importent en rond au chargement (ou qui en dépendent) : on
    retire tant qu'on peut ceux qui n'attendent plus personne ; ce qui reste
    tourne en rond."""
    known = {_module(rel) for rel in sources}
    waits: Dict[str, Set[str]] = {m: set() for m in known}
    for here, rows in module_imports(sources).items():
        for base, name, _line, loading in rows:
            target = f"{base}.{name}" if f"{base}.{name}" in known else base
            if loading and target in known and target != here:
                waits[here].add(target)
    while ready := {m for m, targets in waits.items() if not targets}:
        waits = {m: targets - ready for m, targets in waits.items() if m not in ready}
    return sorted(waits)


def second_hand(sources: Dict[str, str]) -> List[str]:
    """Noms importés d'un module qui ne fait lui-même que les importer : on ne
    sait plus où ils sont écrits. Hors du moteur v29 et du point d'entrée, dont
    c'est le rôle."""
    defined: Dict[str, Set[str]] = {}
    for rel, src in sources.items():
        names = defined.setdefault(_module(rel), set())
        for node in _module_level(_tree(src).body):
            if isinstance(node, FUNCTION + (ast.ClassDef,)):
                names.add(node.name)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                names.add(node.id)
    return sorted(f"{here}:{line} importe {name} de {base}"
                  for here, rows in module_imports(sources).items() if here.split(".")[0] != "v29" and "." in here
                  for base, name, line, _loading in rows
                  if name and base in defined and base != "v29" and f"{base}.{name}" not in defined
                  and name not in defined[base])


def measure(root: str = ROOT) -> Dict[str, Any]:
    """Toutes les mesures du dépôt `root`, prêtes à être comparées d'un
    diagnostic à l'autre."""
    sources = read_sources(root)
    funcs = functions(sources)
    sizes = {rel: src.count("\n") + 1 for rel, src in sources.items()}
    ours = [f for f in funcs if not f["file"].startswith("v29/")]
    unused, tested_only = unused_names(sources, root)
    return {
        "modules": len(sources), "lines": sum(sizes.values()), "functions": len(funcs),
        "largest": sorted(sizes.items(), key=lambda kv: -kv[1])[:8],
        "longest": sorted(funcs, key=lambda f: -f["lines"])[:8],
        "complex": sorted(funcs, key=lambda f: -f["branches"])[:8],
        "undocumented": [f for f in ours if f["lines"] >= LONG and not f["doc"]
                         and not f["name"].startswith("_")],
        "duplicates": duplicates(sources),
        "unused": unused, "tested_only": tested_only,
        "dependencies": dependencies(sources),
        "cycles": import_cycles(sources), "second_hand": second_hand(sources),
    }


def render(m: Dict[str, Any]) -> str:
    """Les mesures en Markdown."""
    def where(f: Dict[str, Any]) -> str:
        return f"`{f['file']}:{f['line']}` `{f['name']}`"
    lines = [
        "# Diagnostic du code — mesures", "",
        f"{m['modules']} modules Python, {fr(m['lines'], ',d')} lignes, "
        f"{fr(m['functions'], ',d')} fonctions (hors tests).", "",
        "## Plus gros modules", "", "| Module | Lignes |", "| --- | --- |",
        *[f"| `{rel}` | {fr(n, ',d')} |" for rel, n in m["largest"]], "",
        "## Fonctions les plus longues", "", "| Fonction | Lignes | Branches |",
        "| --- | --- | --- |",
        *[f"| {where(f)} | {f['lines']} | {f['branches']} |" for f in m["longest"]], "",
        "## Fonctions les plus complexes", "", "| Fonction | Branches | Lignes |",
        "| --- | --- | --- |",
        *[f"| {where(f)} | {f['branches']} | {f['lines']} |" for f in m["complex"]], "",
        f"## Fonctions publiques de {LONG} lignes ou plus sans docstring (hors v29)", "",
        *([f"- {where(f)}" for f in m["undocumented"]] or ["Aucune."]), "",
        "## Zones de code répété", "",
        *([f"- {' ; '.join(f'`{f}:{n}`' for f, n in zone[:4])}" for zone in m["duplicates"]]
          or ["Aucune."]), "",
        "## Noms définis, jamais utilisés", "",
        *([f"- `{name}` (`{rel}`)" for name, rel in m["unused"]] or ["Aucun."]), "",
        "## Noms utilisés par les seuls tests", "",
        *([f"- `{name}` (`{rel}`)" for name, rel in m["tested_only"]] or ["Aucun."]), "",
        "## Dépendances entre paquets", "",
        *[f"- `{a}` → `{b}` : {n} module(s) importé(s)"
          for (a, b), n in m["dependencies"].items()], "",
        "## Imports en rond, imports de seconde main", "",
        *([f"- En rond : `{x}`" for x in m["cycles"]] + [f"- {x}" for x in m["second_hand"]] or ["Aucun."]),
    ]
    return format_markdown("\n".join(lines))


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Diagnostic du code TrendGuard (lecture seule)")
    ap.add_argument("--root", default=ROOT, help="dépôt à mesurer (défaut : celui-ci)")
    args = ap.parse_args(argv)
    v29.ensure_utf8_stdio()
    print(render(measure(args.root)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
