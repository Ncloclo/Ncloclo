"""Rapports écrits en Markdown (docs/*_ETAT.md, études) : mis en forme selon les
règles du dépôt, écrits avec des fins de ligne LF, affichés.
"""

from __future__ import annotations

import re
import textwrap
from typing import List

_MD_DELIM = re.compile(r"^\|(\s*:?-+:?\s*\|)+\s*$")

_MD_LIST = re.compile(r"^((?:[-*+]|\d+\.)\s+)")

_MD_GLUE = re.compile(r" (?=[:;!?»])|(?<=«) ")   # typographie française


def format_markdown(text: str, width: int = 80) -> str:
    """Met en forme le Markdown généré selon les règles markdownlint du dépôt
    (.markdownlint.jsonc) : lignes de texte repliées à `width` caractères,
    séparateurs de tableau espacés (« | --- | »), blocs de code typés,
    ligne vide avant une liste. Les
    tableaux, titres et blocs de code ne sont pas repliés ; le rendu est
    identique (un retour à la ligne simple ne coupe pas un paragraphe)."""
    out: List[str] = []
    in_code = False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            if not in_code and stripped == "```":
                line = line.replace("```", "```text", 1)
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue
        if _MD_DELIM.match(stripped):
            cols = stripped.strip("|").split("|")
            out.append("| " + " | ".join(
                (":" if c.strip().startswith(":") else "") + "---"
                + (":" if c.strip().endswith(":") else "") for c in cols) + " |")
            continue
        # Liste collée à un paragraphe (MD032) : ligne vide insérée.
        if (_MD_LIST.match(line) and out and out[-1].strip()
                and not _MD_LIST.match(out[-1]) and not out[-1].startswith(
                    (" ", "|", "#", ">"))):
            out.append("")
        if (len(line) <= width or stripped.startswith(("|", "#"))
                or not stripped):
            out.append(line)
            continue
        prefix, rest = ("> ", line[2:]) if line.startswith("> ") else ("", line)
        indent = rest[:len(rest) - len(rest.lstrip(" "))]
        rest = rest[len(indent):]
        m = _MD_LIST.match(rest)
        marker = m.group(1) if m else ""
        # Espace insécable provisoire : « : », « ; »… ne se retrouvent jamais
        # seuls en début de ligne.
        body = _MD_GLUE.sub("\u00a0", rest[len(marker):])
        wrapped = textwrap.wrap(body, width=width,
                                initial_indent=prefix + indent + marker,
                                subsequent_indent=prefix + indent
                                + " " * len(marker),
                                break_long_words=False, break_on_hyphens=False)
        out.extend(w.replace("\u00a0", " ") for w in wrapped)
    return "\n".join(out)


def write_markdown(path: str, text: str) -> None:
    """Écrit un rapport Markdown mis en forme (format_markdown), en UTF-8 avec
    des fins de ligne LF, comme le reste du dépôt."""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(format_markdown(text) + "\n")


def show_report(text: str, out: str = "") -> None:
    """Affiche un rapport et, avec `out`, l'écrit aussi en Markdown."""
    if out:
        write_markdown(out, text)
    print(text)
