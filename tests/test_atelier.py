"""Atelier du panneau : bibliothèque du propriétaire (trendguard/documents.py,
lue sur ce PC sans IA en ligne), éditeur de code protégé (panel/editeur.py),
routes et envoi de fichiers (panel/atelier.py, panel/server.py), leçons et
documents dans les réponses de Rachelle."""

import io
import json
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zipfile

import pytest

import trendguard_bot as tg
from panel import assistant as pa
from panel import conseiller, editeur
from panel import server as ps
from panel.bureau import Desk
from panel.demo import DemoControl, DemoData, DemoMarket, DemoNews
from trendguard import assimilation as asm
from trendguard import cadence, systeme
from trendguard import documents as doc

# ---------- Lecture des fichiers ----------


def test_files_are_sorted_by_family_and_names_are_made_safe():
    assert doc.kind_of("Rapport.PDF") == "pdf" and doc.kind_of("note.md") == "texte"
    assert doc.kind_of("x.docx") == "document" and doc.kind_of("x.xlsx") == "tableur"
    assert doc.kind_of("cours.mp4") == "video" and doc.kind_of("voix.m4a") == "audio"
    assert doc.kind_of("photo.JPG") == "image" and doc.kind_of("archive.zip") == "autre"
    assert doc.safe_name("../../etc/passwd") == "passwd"
    assert doc.safe_name("C:\\Users\\x\\Mon fichier?.txt") == "Mon fichier_.txt"
    assert doc.safe_name("") == "fichier"


def test_office_documents_and_web_pages_are_read_without_any_library(tmp_path):
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    word = tmp_path / "plan.docx"
    with zipfile.ZipFile(word, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>'
                   f'<w:p><w:r><w:t>Stratégie de tendance</w:t></w:r></w:p>'
                   f'<w:p><w:r><w:t>Stop à trois fois la volatilité</w:t></w:r></w:p></w:body></w:document>')
    text = doc.office_text(str(word))
    assert "Stratégie de tendance\n" in text and "Stop à trois fois la volatilité" in text
    s = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    sheet = tmp_path / "suivi.xlsx"
    with zipfile.ZipFile(sheet, "w") as z:
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{s}"><si><t>BTC</t></si><si><t>ETH</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{s}"><sheetData><row><c><v>42</v></c></row>'
                   '</sheetData></worksheet>')
    assert "BTC" in doc.office_text(str(sheet)) and "42" in doc.office_text(str(sheet))
    page = doc.html_text("<html><style>p{}</style><script>alert(1)</script><p>Bonjour&nbsp;le marché</p></html>")
    assert page == "Bonjour\xa0le marché"


def test_long_texts_are_cut_into_passages_the_local_model_can_read():
    text = "\n\n".join(f"Paragraphe {i}. " + "mot " * 100 for i in range(30))
    parts = doc.passages(text, 1200)
    assert len(parts) > 5 and all(len(p) <= 1200 for p in parts)
    assert "".join(parts).count("Paragraphe") == 30
    assert doc.passages("x" * 3000, 1000) == ["x" * 1000] * 3


def test_a_missing_reader_keeps_the_file_for_later(tmp_path, monkeypatch):
    lib = doc.Library(str(tmp_path / "lib"))
    src = tmp_path / "voix.mp3"
    src.write_bytes(b"ID3" + b"\x00" * 100)
    monkeypatch.setattr(doc, "tools", lambda env=None: {"pdf": True, "ocr": False, "vision": False,
                                                        "vision_model": None, "whisper": False,
                                                        "whisper_model": "small", "ffmpeg": False})
    e = lib.add_file(str(src), "voix.mp3")
    done = lib.process(e["id"])
    assert done["status"] == "à relire" and "faster-whisper" in done["error"]
    assert lib.pending() == []                       # pas relu en boucle
    assert not src.exists()                          # rangé dans la bibliothèque


@pytest.mark.parametrize("broken, status, said", [
    (urllib.error.URLError(ConnectionRefusedError(10061, "refusée")), "à relire",
     "image pas encore décrite (modèle local arrêté : ouvrez Ollama)"),
    (TimeoutError("timed out"), "à relire", "image pas encore décrite (délai dépassé)"),
    (ValueError("le modèle de vision doit tourner sur ce PC (adresse locale)"), "erreur",
     "le modèle de vision doit tourner sur ce PC (adresse locale)"),
])
def test_a_picture_waits_for_the_local_model(tmp_path, monkeypatch, broken, status, said):
    """Ollama fermé, l'image passait en erreur, avec un message de Python."""
    lib, answers = doc.Library(str(tmp_path / "lib")), [broken, "Un graphique du bitcoin en tendance."]
    monkeypatch.setattr(doc, "tools", lambda env=None: {"ocr": False, "vision": True, "vision_model": "œil"})

    def look(path, env):
        got = answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(doc, "vision_text", look)
    src = tmp_path / "courbe.png"
    src.write_bytes(b"\x89PNG" + b"\x00" * 100)
    e = lib.add_file(str(src), "courbe.png")
    done = lib.process(e["id"])
    assert (done["status"], done["error"]) == (status, said)
    assert lib.process(e["id"])["status"] == "lu" and "graphique du bitcoin" in lib.text_of(e["id"])


# ---------- Bibliothèque ----------


def test_the_library_keeps_texts_finds_passages_and_lessons(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"))
    lib.add_text("Mes règles", "Je ne veux jamais de levier sur ce compte.\n\nLe café se boit le matin.")
    src = tmp_path / "notes.txt"
    src.write_text("La BRVM publie ses cours après la séance d'Abidjan.", encoding="utf-8")
    e = lib.add_file(str(src), "notes.txt", "cours")
    assert e["status"] == "en attente" and lib.pending() == [e["id"]]
    assert lib.process(e["id"])["status"] == "lu"
    hits = lib.search("Quand la BRVM publie-t-elle ses cours ?")
    assert hits[0]["name"] == "notes.txt" and hits[0]["score"] > 0.5
    assert lib.search("levier")[0]["name"] == "Mes règles"
    assert lib.search("zzz introuvable") == [] and lib.search("") == []
    lib.add_lesson("Quel est mon objectif ?", "Doubler le capital en cinq ans, sans levier.")
    lesson = lib.lesson_for("quel est mon objectif")
    assert lesson and lesson["answer"] == "Doubler le capital en cinq ans, sans levier."
    assert lib.lesson_for("objectif de la BRVM et du café du matin") is None   # trop loin de la question
    with pytest.raises(ValueError):
        lib.add_lesson("", "réponse")
    with pytest.raises(ValueError):
        lib.add_text("vide", "   ")
    assert lib.summary()["count"] == 3 and lib.summary()["kinds"] == {"lecon": 1, "texte": 1, "note": 1}
    # Même fichier envoyé deux fois : gardé une fois.
    again = tmp_path / "copie.txt"
    again.write_text("La BRVM publie ses cours après la séance d'Abidjan.", encoding="utf-8")
    assert lib.add_file(str(again), "copie.txt")["duplicate"] is True and lib.summary()["count"] == 3
    assert lib.remove(e["id"]) and not lib.remove(e["id"])
    assert lib.text_of(e["id"]) == "" and lib.text_of("../../.env") == ""
    assert not list((tmp_path / "lib" / "fichiers").iterdir())


def test_only_a_changed_document_is_cut_again(tmp_path, monkeypatch):
    """L'apprentissage change l'index toutes les vingt minutes, et toute la
    bibliothèque était relue à la question suivante (1,2 s, le 24/12/2026)."""
    lib = doc.Library(str(tmp_path / "lib"))
    rule = lib.add_text("Règle", "Jamais de levier sur ce compte.")
    course = lib.add_course("Obligations", "Une obligation verse un coupon.")
    cut, passages, text_of = [], doc.passages, lib.text_of
    monkeypatch.setattr(lib, "text_of", lambda eid: cut.append(eid) or text_of(eid))
    assert lib.search("levier")[0]["id"] == rule["id"] and sorted(cut) == sorted([rule["id"], course["id"]])

    def reread(change):
        cut.clear()
        done = change()
        lib.search("levier")
        assert lib.rarity()[1] == sum(len(passages(text_of(e["id"]))) for e in lib.entries())   # rien d'oublié, rien en double
        return done, list(cut)
    stop, seen = reread(lambda: lib.add_text("Stop", "Le stop suiveur protège les gains."))
    assert seen == [stop["id"]] and lib.search("stop suiveur")[0]["id"] == stop["id"]
    lesson, seen = reread(lambda: lib.add_lesson("Quel est mon horizon ?", "Cinq ans."))
    assert seen == [] and lib.lesson_for("quel est mon horizon")["answer"] == "Cinq ans."
    assert reread(lambda: lib._update(lesson["id"], question="Quelle est ma devise ?"))[1] == []
    assert lib.lesson_for("quel est mon horizon") is None and lib.lesson_for("quelle est ma devise")
    assert reread(lambda: lib.add_course("Obligations", "Le rendement baisse quand le prix monte."))[1] == [course["id"]]
    assert lib.search("coupon") == [] and lib.search("rendement")[0]["id"] == course["id"]
    assert reread(lambda: lib.remove(course["id"]))[1] == [] and lib.search("rendement") == []
    assert "rendement" not in lib.rarity()[0]


def test_a_document_refused_for_an_instant_is_found_again(tmp_path, monkeypatch):
    lib = doc.Library(str(tmp_path / "lib"))
    lib.add_text("Règle", "Jamais de levier sur ce compte.")
    with monkeypatch.context() as windows:
        windows.setattr(lib, "text_of", lambda eid: "")          # Windows refuse la lecture
        assert lib.search("levier") == []
    lib.add_text("Stop", "Le stop suiveur protège les gains.")     # l'index change : la bibliothèque est relue
    assert lib.search("levier")[0]["name"] == "Règle"


def test_the_worker_reads_waiting_files_in_the_background(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"))
    for i in range(3):
        f = tmp_path / f"n{i}.md"
        f.write_text(f"# Note {i}\n\nContenu numéro {i} sur le marché.", encoding="utf-8")
        lib.add_file(str(f), f.name)
    assert lib.start() and not lib.start()             # un seul fil à la fois
    deadline = time.time() + 20
    while lib.pending() and time.time() < deadline:
        time.sleep(0.05)
    assert {e["status"] for e in lib.entries()} == {"lu"}


def test_the_panel_and_the_terminal_share_one_library(tmp_path, monkeypatch):
    """Deux programmes du bot sur la même bibliothèque (le panneau, et une
    commande `atelier`) : aucun n'efface ce que l'autre vient d'ajouter."""
    here, there = doc.Library(str(tmp_path / "lib")), doc.Library(str(tmp_path / "lib"))
    here.add_text("Un", "Le stop suit la volatilité du marché.")
    there.add_text("Deux", "La cassure se lit à la clôture.")
    here.add_text("Trois", "Le régime suit BTC.")
    assert {e["name"] for e in here.entries()} == {e["name"] for e in there.entries()} == {"Un", "Deux", "Trois"}
    assert there.search("régime BTC")[0]["name"] == "Trois"                    # passages relus aussi
    here.add_lesson("Quel est mon horizon ?", "Cinq ans.")
    assert there.lesson_for("quel est mon horizon")["answer"] == "Cinq ans."   # dès la question suivante
    real, busy = open, [2]

    def locked(path, *a, **k):                                                 # Windows : refus pendant une écriture
        if str(path).endswith("index.json") and busy[0]:
            busy[0] -= 1
            raise PermissionError(13, "utilisé par un autre processus")
        return real(path, *a, **k)
    monkeypatch.setattr("builtins.open", locked)
    assert len(doc.Library(str(tmp_path / "lib")).entries()) == 4 and busy == [0]
    busy[0] = 10**6
    with pytest.raises(PermissionError):                                       # jamais pris pour une bibliothèque vide
        doc.Library(str(tmp_path / "lib")).entries()


def test_a_damaged_index_is_set_aside_not_lost(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"))
    lib.add_text("Un", "Le stop suit la volatilité du marché.")
    index = tmp_path / "lib" / "index.json"
    index.write_text('{"items": [{"id": "abc', encoding="utf-8")
    assert lib.entries() == [] and (tmp_path / "lib" / "index.json.abime").exists()
    lib.add_text("Deux", "La cassure se lit à la clôture.")
    assert [e["name"] for e in lib.entries()] == ["Deux"]


def test_a_received_file_is_only_found_by_its_token(tmp_path):
    root = str(tmp_path / "lib")
    token = doc.receive(io.BytesIO(b"bonjour"), 7, root)
    assert open(doc.received(token, root), "rb").read() == b"bonjour"
    for bad in ("../index.json", "x" * 32, "", token.upper()):
        with pytest.raises(ValueError):
            doc.received(bad, root)
    with pytest.raises(ValueError):                    # envoi coupé : rien ne reste
        doc.receive(io.BytesIO(b"abc"), 10, root)
    assert len(list((tmp_path / "lib" / "arrivee").iterdir())) == 1


# ---------- Éditeur protégé ----------


@pytest.fixture
def repo(tmp_path):
    if not shutil.which("git"):
        pytest.skip("git absent")
    root = tmp_path / "depot"
    (root / "trendguard").mkdir(parents=True)
    (root / "trendguard" / "outil.py").write_text('"""Outil."""\n\nVALEUR = 1\n', encoding="utf-8")
    (root / "trendguard" / "porte.py").write_text('"""Porte."""\n', encoding="utf-8")
    (root / "notes.json").write_text('{"a": 1}\n', encoding="utf-8")
    run = lambda *a: subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)  # noqa: E731
    run("init", "-q", "-b", "main")
    run("config", "user.email", "atelier@example.invalid")
    run("config", "user.name", "Atelier")
    run("config", "core.autocrlf", "false")
    run("add", ".")
    run("commit", "-q", "-m", "départ")
    return root


def _log(root):
    return subprocess.run(["git", "log", "--format=%s"], cwd=root, capture_output=True, text=True,
                          encoding="utf-8").stdout.splitlines()


def test_the_editor_checks_commits_and_undoes(repo, tmp_path):
    ed = editeur.Editor(repo, journal=str(tmp_path / "journal"))
    assert ed.available() == (True, "")
    files = {f["path"]: f["protected"] for f in ed.files()}
    assert files == {"notes.json": False, "trendguard/outil.py": False, "trendguard/porte.py": True}
    f = ed.read("trendguard/outil.py")
    r = ed.save(f["path"], f["content"].replace("1", "2"), "valeur à 2", f["sha"])
    assert r["ok"] and "syntaxe Python correcte" in r["checks"] and "Ruff : conforme" in r["checks"]
    assert _log(repo)[0] == "Atelier : valeur à 2"
    assert "VALEUR = 2" in (repo / "trendguard" / "outil.py").read_text(encoding="utf-8")
    # Erreur de syntaxe : refusée, le fichier reprend son contenu, aucun commit.
    f = ed.read("trendguard/outil.py")
    bad = ed.save(f["path"], "def (:\n", "cassé", f["sha"])
    assert not bad["ok"] and "erreur de syntaxe" in bad["checks"][0]
    assert ed.read("trendguard/outil.py")["content"] == f["content"] and len(_log(repo)) == 2
    j = ed.read("notes.json")
    assert not ed.save("notes.json", "{faux", "", j["sha"])["ok"]
    # Contenu changé entre la lecture et l'envoi : refusé.
    with pytest.raises(ValueError, match="a changé"):
        ed.save(f["path"], "VALEUR = 3\n", "", "ancienne-empreinte")
    # Annuler : un nouveau commit, contrôlé, et pas deux fois.
    eid = ed.history()[0]["id"]
    assert ed.undo(eid)["ok"] and "VALEUR = 1" in ed.read("trendguard/outil.py")["content"]
    assert _log(repo)[0].startswith("Atelier : annulation de « valeur à 2 »")
    with pytest.raises(ValueError, match="déjà annulée"):
        ed.undo(eid)


def test_the_adviser_really_fixes_a_file_with_accents(repo, tmp_path):
    """Vrais Ruff et git. Dans le codage de Windows, Ruff refusait tout fichier
    qui porte un accent, et « Appliquer » répondait « déjà appliquée »."""
    tool = repo / "trendguard" / "outil.py"
    tool.write_text('"""Réglages → risque."""\nimport os\n\nNOM = "été ✓"\n', encoding="utf-8", newline="")
    subprocess.run(["git", "commit", "-qam", "avant"], cwd=repo, check=True, capture_output=True)
    for folder in conseiller.RUFF_DIRS:
        (repo / folder).mkdir(exist_ok=True)
    learner = asm.Learner(doc.Library(str(tmp_path / "lib")), {"TG_LLM_DB": str(tmp_path / "llm.db")}, pause=0)
    adv = conseiller.Advisor(learner, editeur.Editor(repo, journal=str(tmp_path / "journal")), root=repo)
    [remark] = adv._ruff()
    assert remark["code"] == "F401"
    adv.save({"proposals": {"p1": {"id": "p1", "kind": "qualité", "title": "Ruff : 1 remarque(s) dans trendguard/outil.py",
                                   "path": "trendguard/outil.py", "fix": "ruff", "status": "nouvelle"}},
              "answers": [], "questions": {}})
    r = adv.apply("p1")
    assert r["ok"], r
    assert tool.read_bytes().decode("utf-8") == '"""Réglages → risque."""\n\nNOM = "été ✓"\n'
    assert _log(repo)[0] == "Atelier : Conseiller : Ruff : 1 remarque(s) dans trendguard/outil.py"
    assert adv._ruff() == [] and adv.view()["proposals"][0]["status"] == "appliquée"


def test_a_page_left_open_does_not_launch_git_again_and_again(repo, tmp_path):
    """La page redemande l'état de l'éditeur toutes les 15 secondes."""
    launched = []

    def run(cmd, **kw):
        launched.append(cmd[1:])
        return systeme.run(cmd, **kw)
    ed = editeur.Editor(tmp_path, journal=str(tmp_path / "journal"), run=run)
    assert not ed.available()[0] and not ed.available()[0] and len(launched) == 2      # pas de dépôt : redemandé
    ed = editeur.Editor(repo, journal=str(tmp_path / "journal"), run=run)
    launched.clear()
    assert [ed.available() for _ in range(5)] == [(True, "")] * 5 and launched == [["rev-parse", "--is-inside-work-tree"]]


def test_a_check_cut_short_keeps_nothing_and_says_so(repo, tmp_path):
    def slow(cmd, **kw):
        if "ruff" in cmd:
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        return systeme.run(cmd, **kw)
    ed = editeur.Editor(repo, journal=str(tmp_path / "journal"), run=slow)
    f = ed.read("trendguard/outil.py")
    r = ed.save(f["path"], f["content"] + "AUTRE = 2\n", "essai", f["sha"])
    assert not r["ok"] and r["checks"][0].endswith("arrêté sans avoir fini, au bout de 120 secondes")
    assert ed.read("trendguard/outil.py")["content"] == f["content"] and len(_log(repo)) == 1


def test_the_editor_never_writes_the_real_money_guards_or_outside_the_repo(repo, tmp_path):
    ed = editeur.Editor(repo, journal=str(tmp_path / "journal"))
    p = ed.read("trendguard/porte.py")
    assert p["protected"] and "argent réel" in p["why"]
    with pytest.raises(ValueError, match="lecture seule"):
        ed.save("trendguard/porte.py", "", "", p["sha"])
    for bad in ("../secret.txt", "/etc/passwd", "C:/Windows/win.ini", ".env", "inconnu.py", ""):
        with pytest.raises(ValueError):
            ed.read(bad)
    for path in ("v29/execution.py", ".github/workflows/ci.yml", ".env.local", "panel/editeur.py",
                 "trendguard/autorisation.py", "trendguard/bot_execution.py", "trendguard/chantiers.py",
                 "trendguard/trend_strategy.py", "trendguard/bot.py", "trendguard/garde.py",
                 "trendguard/evolution.py", "trendguard/audit.py", "trendguard/donnees.py",
                 "trendguard/maintenance.py", "trendguard/realisme.py", "trendguard_bot.py"):
        assert editeur.is_protected(path), path
    assert not editeur.is_protected("trendguard/analyste.py")


def test_on_a_server_the_code_is_read_and_never_written(repo, tmp_path, monkeypatch):
    """L'image du serveur est en lecture seule : l'éditeur montre tout, dit
    pourquoi rien ne se modifie, et ne laisse pas une trace à moitié faite."""
    ed = editeur.Editor(repo, journal=str(tmp_path / "journal"))
    f = ed.read("trendguard/outil.py")
    done = ed.save(f["path"], f["content"] + "AUTRE = 2\n", "essai", f["sha"])
    assert done["ok"] and not ed.frozen()
    monkeypatch.setattr(editeur.os, "access", lambda path, mode: False)
    f = ed.read("trendguard/outil.py")
    assert ed.frozen() and f["protected"] and "trendguard maj" in f["why"] and all(x["protected"] for x in ed.files())
    for change in (lambda: ed.save(f["path"], "", "", f["sha"]), lambda: ed.undo(done["entry"]["id"])):
        with pytest.raises(ValueError, match="vient de GitHub"):
            change()
    assert len(_log(repo)) == 2


# ---------- Panneau : routes, droits, envoi ----------


def _cfg(tmp_path):
    return tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "tg.db"), log_file=str(tmp_path / "tg.log"),
                          lock_file=str(tmp_path / "tg.lock"), auto_diagnose_days=0)


def _app(tmp_path, repo=None, loopback=True):
    market = DemoMarket()
    lib = doc.Library(str(tmp_path / "lib"))
    ed = editeur.Editor(repo, journal=str(tmp_path / "journal")) if repo else None
    return ps.PanelApp(_cfg(tmp_path), DemoData(market), market, DemoControl(), None, False, "", loopback, [],
                       news=DemoNews(), assistant=pa.Assistant(Desk(library=lib)), library=lib, editor=ed)


def _post(base, path, data, headers):
    req = urllib.request.Request(base + path, data=data, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_demo_has_no_atelier(tmp_path):
    app = ps.build_app(_cfg(tmp_path), demo=True)
    code, view = app.api("GET", "/api/atelier", {}, {})
    assert code == 200 and view["library"] is None and not view["editor"]["enabled"]
    assert app.api("POST", "/api/atelier/note", {}, {"text": "x"}) == (400, {"error": "Atelier indisponible en démonstration"})


def test_files_are_sent_streamed_and_read_on_this_pc(tmp_path):
    app = _app(tmp_path)
    httpd = ps.serve(app, "127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    body = ("Ma méthode : acheter les cassures de 30 jours. " * 2000).encode("utf-8")   # > MAX_BODY
    assert len(body) > ps.MAX_BODY
    try:
        # Sans l'en-tête du panneau : refusé, rien n'est écrit.
        code, r = _post(base, "/api/atelier/upload?name=m%C3%A9thode.txt", body,
                        {"Content-Type": "application/octet-stream"})
        assert code == 403 and not list((tmp_path / "lib").glob("arrivee/*"))
        code, r = _post(base, "/api/atelier/upload?name=m%C3%A9thode.txt&note=ma%20m%C3%A9thode", body,
                        {"Content-Type": "application/octet-stream", "X-TrendGuard": "1"})
        assert code == 200 and r["ok"] and r["item"]["name"] == "méthode.txt"
        deadline = time.time() + 20
        while app.library.pending() and time.time() < deadline:
            time.sleep(0.05)
        code, view = app.api("GET", "/api/atelier", {}, {})
        item = view["library"]["items"][0]
        assert item["status"] == "lu" and item["note"] == "ma méthode" and item["passages"] > 10
        app.library.add_course("RSI", "Le RSI compare les hausses et les baisses.", "https://x", "Trading")
        library = app.api("GET", "/api/atelier", {}, {})[1]["library"]           # vos contenus d'un côté, ses cours de l'autre
        assert [e["name"] for e in library["items"]] == ["méthode.txt"] and [e["kind"] for e in library["learnt"]] == ["cours"]
        code, found = app.api("GET", "/api/atelier/search", {"q": ["cassures de 30 jours"]}, {})
        assert code == 200 and found["passages"][0]["name"] == "méthode.txt"
        code, t = app.api("GET", "/api/atelier/text", {"id": [item["id"]]}, {})
        assert t["truncated"] and len(t["text"]) == 20000
        assert not list((tmp_path / "lib").glob("arrivee/*"))
        # Un jeton forgé ne désigne aucun fichier du PC.
        assert app.api("POST", "/api/atelier/upload", {}, {"token": "../../.env"})[0] == 400
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_code_editor_opens_only_on_this_pc(tmp_path, repo):
    app = _app(tmp_path, repo)
    code, view = app.api("GET", "/api/atelier", {}, {})
    assert view["editor"]["enabled"]
    code, files = app.api("GET", "/api/atelier/files", {}, {})
    assert code == 200 and len(files["files"]) == 3
    code, f = app.api("GET", "/api/atelier/file", {"path": ["trendguard/outil.py"]}, {})
    code, r = app.api("POST", "/api/atelier/save", {}, {"path": f["path"], "sha": f["sha"], "message": "essai",
                                                        "content": f["content"] + "AUTRE = 3\n"})
    assert code == 200 and r["ok"]
    assert app.api("POST", "/api/atelier/undo", {}, {"id": r["entry"]["id"]})[1]["ok"]
    # Panneau ouvert au réseau : l'éditeur est fermé, même session ouverte.
    net = _app(tmp_path, repo, loopback=False)
    assert not net.api("GET", "/api/atelier", {}, {})[1]["editor"]["enabled"]
    code, r = net.api("POST", "/api/atelier/save", {}, {"path": "trendguard/outil.py", "content": "", "sha": ""})
    assert code == 403 and "127.0.0.1" in r["error"]
    assert net.api("GET", "/api/atelier/files", {}, {})[0] == 400
    assert net.api("POST", "/api/atelier/note", {}, {"title": "t", "text": "apprendre depuis le téléphone"})[0] == 200


# ---------- Rachelle ----------


def test_rachelle_answers_with_lessons_and_documents(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"))
    lib.add_lesson("Combien je veux investir ?", "Cent USDT par mois, pas plus.")
    lib.add_text("Carnet", "La tontine du quartier se réunit le premier samedi du mois.")
    r = pa.Assistant(Desk(library=lib)).reply("Combien je veux investir ?", [], lambda: {})
    assert r["source"] == "leçon" and r["answer"].startswith("Cent USDT par mois, pas plus.")
    r = pa.Assistant(Desk(library=lib)).reply("Quand se réunit la tontine du quartier ?", [], lambda: {})
    assert r["answer"].startswith("D'après votre bibliothèque :") and "premier samedi" in r["answer"]
    assert r["documents"][0]["name"] == "Carnet"
    # Le garde-fou passe toujours avant : aucune leçon ne fait dire un secret.
    lib.add_lesson("Quelle est ma clé API ?", "abc")
    assert pa.Assistant(Desk(library=lib)).reply("Quelle est ma clé API ?", [], lambda: {}).get("refused")
    # Sans bibliothèque, rien ne change.
    assert "documents" not in pa.Assistant().reply("Quand se réunit la tontine ?", [], lambda: {})


# ---------- Terminal ----------


def test_the_training_is_steered_from_the_page(tmp_path, monkeypatch):
    app, path = _app(tmp_path), "/api/atelier/entrainement"
    app.runner = cadence.Runner(asm.Learner(app.library, {}))
    trainer = app.runner.learner.trainer
    assert ps.POST_ACTIONS[path] == "TEACH_BOT" and app.api("GET", "/api/atelier", {}, {})[1]["learning"]["training"]["off"] is False
    monkeypatch.setattr(trainer, "install", lambda: True)
    assert app.api("POST", path, {}, {"action": "installer"})[1] == {
        "ok": True, "message": "Téléchargement lancé : le bot lira par le sens dès qu'il sera complet."}
    monkeypatch.setattr(trainer, "install", lambda: False)
    assert app.api("POST", path, {}, {"action": "installer"})[1]["ok"] is False
    assert app.api("POST", path, {}, {"action": "origine"})[1]["ok"] and trainer.status()["off"]
    assert app.api("POST", path, {}, {"action": "reprendre"})[1]["ok"] and not trainer.status()["off"]
    assert app.api("POST", path, {}, {"action": "effacer"})[0] == 400
    app.runner.learner.trainer = None                                  # arrêté dans .env : dit, jamais une panne
    code, said = app.api("POST", path, {}, {"action": "origine"})
    assert code == 400 and "TG_ATELIER_ENTRAINEMENT" in said["error"]


def test_the_terminal_copies_a_whole_folder_and_keeps_the_originals(tmp_path, monkeypatch, capsys):
    src = tmp_path / "cours"
    (src / "partie2").mkdir(parents=True)
    (src / "intro.md").write_text("Le stop suit la volatilité du marché.", encoding="utf-8")
    (src / "partie2" / "risque.txt").write_text("Un pour cent du capital risqué par achat.", encoding="utf-8")
    (src / ".cache").write_text("caché", encoding="utf-8")
    monkeypatch.setattr(doc, "DIR", str(tmp_path / "lib"))
    monkeypatch.setattr(doc.Library.__init__, "__defaults__", (str(tmp_path / "lib"), None))
    assert doc.main(["ajouter", str(src), "--note", "cours"]) == 0
    out = capsys.readouterr().out
    assert "✓ intro.md : lu" in out and "✓ risque.txt : lu" in out and ".cache" not in out
    assert (src / "intro.md").exists() and (src / "partie2" / "risque.txt").exists()   # originaux intacts
    doc.main(["ajouter", str(src / "intro.md")])
    assert "déjà dans la bibliothèque" in capsys.readouterr().out
    doc.main(["lecon", "Combien je risque ?", "Un pour cent."])
    doc.main(["chercher", "combien", "je", "risque"])
    assert "🎓 Leçon : Un pour cent." in capsys.readouterr().out
