"""Les examens de l'École (trendguard/examens.py) : des phrases jamais lues, un
sujet caché à retrouver parmi quatre ; le bot par sa mémoire, le modèle local
seul puis avec les notes du bot ; la correction, et le bulletin."""

from commun_ecole import NOW, course, pupil

from trendguard import cours, cursus, examens
from trendguard import documents as doc

DAY = 86400
# Quatre sujets, ce qu'en dit leur cours, et une phrase que personne n'a lue.
SAID = {
    "Halving": ("Le halving divise par deux la récompense des mineurs de bitcoin tous les quatre ans.",
                "À chaque Halving, la récompense que touchent les mineurs de bitcoin est divisée par deux."),
    "Staking": ("Le staking immobilise des jetons pour valider les blocs d'une chaîne à preuve d'enjeu.",
                "Avec le Staking, des jetons immobilisés servent à valider les blocs et rapportent des intérêts."),
    "Tether": ("Tether émet un jeton stable adossé au dollar, dont les réserves sont discutées.",
               "Le jeton stable de Tether reste adossé au dollar grâce à des réserves de bons du Trésor."),
    "Binance": ("Binance est la plus grande plateforme d'échange de cryptomonnaies au monde.",
                "La plateforme d'échange Binance a payé une amende record aux autorités américaines."),
}


def school(tmp_path, matter="Cryptos", said=SAID):
    """Une bibliothèque et ses cours, chacun avec sa phrase d'examen."""
    lib, courses = doc.Library(str(tmp_path / "lib")), []
    for name, (known, unseen) in said.items():
        c = course(name, [known], [unseen], matter)
        cours.save(lib.root, c)
        lib.add_course(name, cours.text(c), cours.page(c), matter)
        courses.append(c)
    return lib, courses


def test_an_exam_hides_the_name_and_offers_four_subjects_of_the_matter(tmp_path):
    _lib, courses = school(tmp_path)
    paper = examens.paper(courses, "Cryptos", "2027-01-15")
    assert len(paper) == 4 == len({q.answer for q in paper})
    for q in paper:
        assert "____" in q.text and len({k for k, _n in q.choices}) == 4 and q.answer in dict(q.choices)
        assert {k for k, _n in q.choices} == {"halving", "staking", "tether", "binance"}      # les sujets étudiés d'abord
        assert dict(q.choices)[q.answer].lower() not in q.text.lower()
    assert paper == examens.paper(courses, "Cryptos", "2027-01-15")                             # un examen se refait à l'identique
    assert [q.choices for q in paper] != [q.choices for q in examens.paper(courses, "Cryptos", "2027-01-22")]
    assert examens.paper(courses, "Actions", "2027-01-15") == []
    # Un sujet que la phrase nomme n'est jamais proposé ; le programme complète les sujets étudiés.
    alone = examens.paper(courses[:1], "Cryptos", "s")[0]
    assert len(alone.choices) == 4 and "bitcoin" not in {k for k, _n in alone.choices}


def test_the_bot_answers_from_its_library_alone(tmp_path):
    lib, courses = school(tmp_path)
    exam = examens.sit(lib, courses, "Cryptos", NOW)
    assert examens.marks(exam["rows"], "bot") == (4, 4) and examens.marks(exam["rows"], "model") == (0, 0)
    assert examens.said(exam) == "examen, Cryptos : bot 4/4"
    empty = doc.Library(str(tmp_path / "vide"))
    assert examens.by_memory(empty, examens.paper(courses, "Cryptos", "s")[0]) == ""           # sans cours, aucune réponse
    assert examens.sit(lib, courses[:3], "Cryptos", NOW) is None                                # trop peu de questions


def test_the_local_model_is_marked_alone_then_with_the_notes_of_the_bot(tmp_path):
    lib, courses = school(tmp_path)
    asked = []

    def ask(text):
        """Seul, il répond toujours A ; avec les notes du bot, il lit leur premier titre."""
        asked.append(text)
        if "NOTES" not in text:
            return {"reponse": "A"}
        name = text.split("- (", 1)[1].split(")", 1)[0]
        return {"reponse": next(line[0] for line in text.splitlines() if line.endswith(f". {name}")).lower()}
    exam = examens.sit(lib, courses, "Cryptos", NOW, ask)
    alone, helped = (examens.marks(exam["rows"], who) for who in ("model", "notes"))
    assert alone[1] == 4 and alone[0] < 4 and helped == (4, 4) and len(asked) == 8
    assert "avec les notes du bot 4/4" in examens.said(exam)
    q = examens.paper(courses, "Cryptos", "s")[0]
    assert examens.by_model(lambda text: {"reponse": "Z"}, q) == "" and examens.by_model(lambda text: {}, q) == ""
    assert examens.by_model(lambda text: None, q) is None
    # Il cesse de répondre en route : la suite n'est pas notée, et lui n'est pas noté zéro.
    left = [{"reponse": "A"}, {"reponse": "A"}]
    exam = examens.sit(lib, courses, "Cryptos", NOW, lambda text: left.pop() if left else None)
    assert examens.marks(exam["rows"], "model")[1] == 1 and examens.marks(exam["rows"], "bot") == (4, 4)


def test_an_exam_is_corrected_in_the_courses(tmp_path):
    said = {**SAID, "Tether": (SAID["Tether"][0], "Personne ne sait vraiment comment Tether gère ses affaires courantes en Asie.")}
    lib, courses = school(tmp_path, said=said)
    exam = examens.sit(lib, courses, "Cryptos", NOW)
    assert examens.marks(exam["rows"], "bot") == (3, 4) and "1 réponse(s) corrigée(s)" in examens.said(exam)
    fixed = examens.corrected(exam, courses)
    assert [c["fr"] for c in fixed] == ["Tether"] and fixed[0]["exam"] == [] and said["Tether"][1] in cours.text(fixed[0])
    assert "q" not in examens.filed(exam)["rows"][0] and "q" in exam["rows"][0]


def test_each_matter_sits_an_exam_every_week():
    first = examens.due([], NOW)
    assert first == list(cursus.MATTERS)
    exams = [{"at": NOW - 8 * DAY, "matter": "Trading", "rows": []}, {"at": NOW - DAY, "matter": "Finance", "rows": []}]
    late = examens.due(exams, NOW)
    assert late[-1] == "Trading" and "Finance" not in late and len(late) == 7                   # jamais passé : d'abord
    ready = [course(f"Sujet {k}", ["Une phrase."], ["Sujet unique et rare."], "Devises") for k in range(4)]
    assert examens.able(ready, late) == "Devises" and examens.able(ready[:3], late) == ""


def test_the_report_validates_a_level_only_when_it_is_known():
    levels = [{"level": "Licence", "studied": 9, "total": 10}, {"level": "Master", "studied": 2, "total": 10}]
    matters = [{"matter": "Trading", "studied": 11, "total": 20, "levels": levels},
               {"matter": "Finance", "studied": 0, "total": 20, "levels": []}]

    def exam(level, right, asked, at=NOW):
        return {"at": at, "matter": "Trading", "rows": [{"key": "x", "level": level, "bot": k < right, "model": k < 1, "notes": None}
                                                       for k in range(asked)]}
    trading, finance = examens.bulletin([exam("Licence", 7, 10)], matters)
    assert trading["degree"] == "Licence" and trading["bot"] == (7, 10) and trading["model"] == (1, 10) and trading["notes"] == (0, 0)
    assert trading["at"] == NOW and finance["degree"] == "" and finance["at"] is None and finance["bot"] == (0, 0)
    assert examens.bulletin([exam("Licence", 6, 10)], matters)[0]["degree"] == ""                # la moyenne n'y est pas
    assert examens.bulletin([exam("Licence", 4, 4)], matters)[0]["degree"] == ""                 # trop peu de questions
    assert examens.bulletin([exam("Master", 10, 10)], matters)[0]["degree"] == ""                # la licence d'abord
    levels[0]["studied"] = 5
    assert examens.bulletin([exam("Licence", 10, 10)], matters)[0]["degree"] == ""               # la moitié du programme seulement
    old = [exam("Licence", 0, 10, NOW - k * DAY) for k in range(9, 4, -1)] + [exam("Licence", 10, 10)] * examens.LAST
    assert examens.bulletin(old, matters)[0]["bot"] == (40, 40)                                  # les derniers examens seulement


def test_the_bot_sits_its_exams_while_it_learns(tmp_path, monkeypatch):
    lr, clock = pupil(tmp_path, env={"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions"})
    said = {**SAID, "Tether": (SAID["Tether"][0], "Personne ne sait vraiment comment Tether gère ses affaires courantes en Asie.")}
    school(tmp_path, said=said)
    ready, answers = [False], []
    monkeypatch.setattr(lr, "ready", lambda: ready[0])
    monkeypatch.setattr(examens, "asker", lambda env: lambda text: answers.append(text) or {"reponse": "A"})
    st = lr.state()
    assert lr.examine(st) == "" and st["exams"] == []                                           # le modèle local dort : l'examen l'attend
    ready[0] = True
    assert lr.examine(st).startswith("examen, Cryptos : bot 3/4, modèle local seul") and len(answers) == 8
    assert cours.load(lr.lib.root, "tether")["learnt"]                                          # corrigé dans le cours gardé…
    assert any("affaires courantes en Asie" in p["text"] for p in lr.lib.search("Tether affaires Asie", 3))        # … et la bibliothèque
    assert lr.examine(st) == "" and len(st["exams"]) == 1 and "exam_waits" not in st            # une fois par semaine
    lr.save(st)
    row = next(m for m in lr.status()["cursus"]["matters"] if m["matter"] == "Cryptos")
    assert row["bot"] == (3, 4) and row["degree"] == ""
    ready[0], st = False, lr.state()                                                            # il ne revient pas : deux semaines, puis sans lui
    school(tmp_path)
    clock[0] += 8 * DAY
    assert lr.examine(st) == ""
    clock[0] += examens.WAIT
    assert lr.examine(st).startswith("examen, Cryptos : bot 4/4") and st["exams"][-1]["rows"][0]["model"] is None
