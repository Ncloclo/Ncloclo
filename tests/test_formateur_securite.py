"""Formateur sécurité (trendguard/formateur_securite.py) : un cours défensif,
tiré des ouvrages fournis ; jamais offensif, chaque leçon reliée à une défense
réelle du bot."""

import ast
import pathlib

from trendguard import cli
from trendguard import formateur_securite as fs

MODULE = pathlib.Path(fs.__file__)


def test_curriculum_lists_every_lesson():
    prog = fs.curriculum()
    assert len(prog) == len(fs.LESSONS) >= 10
    codes = [x["code"] for x in prog]
    assert len(codes) == len(set(codes))                     # pas de doublon
    assert all(x["titre"] and x["source"] for x in prog)
    assert "jamais offensif" in fs.summary().lower()


def test_a_lesson_has_the_four_parts():
    x = fs.lesson("injection")
    assert x is not None and all((x.concept, x.mecanisme, x.defense, x.bot))
    page = fs.render_lesson(x)
    for part in ("Ce que c'est", "Comment l'attaque fonctionne", "Comment s'en défendre", "Pour ce bot"):
        assert part in page
    assert fs.lesson("une-lecon-qui-nexiste-pas") is None


def test_the_course_is_defensive_and_names_the_law():
    doc = fs.render()
    assert "Jamais offensif" in doc and "éducatif" in doc
    loi = fs.lesson("loi")
    assert loi is not None and "délit" in loi.mecanisme
    assert "autorisation" in loi.concept and "labo" in loi.defense.lower()
    # Le but déclaré : comprendre, se défendre, enseigner — jamais agir.
    assert "n'exécute aucune attaque" in loi.bot


def test_each_lesson_ties_to_a_real_bot_defense():
    """La valeur du cours : chaque leçon relie l'attaque à une protection que le
    bot possède déjà (plusieurs renvoient aux critères mesurés par cyber.py)."""
    assert all(x.bot.strip() for x in fs.LESSONS)
    cyber_refs = [x for x in fs.LESSONS if "cyber AC-" in x.bot]
    assert len(cyber_refs) >= 4
    # Les défenses clés du bot sont enseignées.
    whole = " ".join(x.bot for x in fs.LESSONS)
    for mark in ("127.0.0.1", ".env", "liste blanche", "mode sûr"):
        assert mark in whole


def test_it_imports_nothing_offensive():
    """Le module n'est que du texte : aucune bibliothèque réseau ou d'exécution,
    aucun exploit prêt à l'emploi."""
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    forbidden = {"socket", "urllib", "requests", "http", "ssl", "paramiko", "scapy",
                 "ftplib", "smtplib", "subprocess", "ctypes", "pty"}
    assert not (names & forbidden), names & forbidden


def test_it_is_a_bot_tool():
    assert cli.TOOLS["formateur"][0] == "formateur_securite"


def test_the_command_shows_the_program_and_one_lesson(capsys):
    assert fs.main([]) == 0
    out = capsys.readouterr().out
    assert "injection" in out and "loi" in out
    assert fs.main(["injection"]) == 0
    assert "défendre" in capsys.readouterr().out
    assert fs.main(["lecon-inconnue"]) == 1                   # leçon inconnue : refus net


def test_the_command_writes_the_course(tmp_path):
    out = tmp_path / "cours.md"
    assert fs.main(["--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Formateur sécurité") and "## Leçons" in text
