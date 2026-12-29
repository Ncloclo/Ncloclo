"""Quand le bot apprend (trendguard/cadence.py) : sans arrêt quand personne ne
se sert du PC, plus doucement sinon ; études et cycles chacun leur tour ; une
panne se dit, et n'arrête rien."""

from types import SimpleNamespace

from commun_ecole import pupil

from trendguard import cadence, systeme


def test_the_pace_follows_the_pc():
    mains, battery = {"ac": True, "battery_pct": 80}, {"ac": False, "battery_pct": 80}
    assert cadence.pace(400, mains, cadence.AWAY)[0] == cadence.ALONE               # personne : presque sans arrêt
    assert cadence.pace(400, mains, 10)[0] == 400                                   # quelqu'un travaille : autant de repos que de travail
    assert cadence.pace(20, mains, 10)[0] == cadence.BESIDE and cadence.pace(20, None, None)[0] == cadence.BESIDE       # rien de connu : prudent
    assert cadence.pace(5000, battery, 9999)[0] == cadence.BATTERY and "batterie" in cadence.pace(1, battery, None)[1]
    assert "sans arrêt" in cadence.pace(1, None, 9999)[1] and "au ralenti" in cadence.pace(1, mains, 0)[1]
    rest, why = cadence.measured(1)
    assert rest in (cadence.ALONE, cadence.BESIDE, cadence.BATTERY) and why
    idle = systeme.idle_seconds()
    assert idle is None or idle >= 0


def test_studies_and_learning_take_turns():
    """Le modèle local ne répond qu'à une demande à la fois : une étude, puis
    un cycle ; rien pendant une étude."""
    done, todo = [], ["a", "b"]
    learner = SimpleNamespace(lib=SimpleNamespace(start=lambda: done.append("lecture")),
                              cycle=lambda: done.append("cycle"))
    studies = SimpleNamespace(busy=None, auto=lambda: todo.pop(0) if todo else None)
    r = cadence.Runner(learner, studies=studies)
    assert [r.step() for _ in range(5)] == ["étude lancée", "cycle", "étude lancée", "cycle", "cycle"]
    studies.busy = "a"
    assert r.step() == "étude en cours" and done.count("cycle") == 3 and done.count("lecture") == 6
    assert cadence.Runner(learner).step() == "cycle"                               # sans agents d'étude


def test_a_learning_thread_that_fails_says_so_once(tmp_path, monkeypatch):
    """Le fil d'apprentissage ne s'arrête jamais, mais sa panne se lit dans le
    journal de l'Atelier, une seule fois tant qu'elle dure."""
    lr, _c = pupil(tmp_path)
    r, turns = cadence.Runner(lr, first=0, rest=lambda spent: (0, "essai")), []

    def step():
        turns.append(1)
        if len(turns) == 4:
            r.stop.set()
        if len(turns) != 3:                                            # une panne, guérie au troisième pas
            raise RuntimeError("bibliothèque illisible")
    monkeypatch.setattr(r, "step", step)
    r._loop()
    told = [x["text"] for x in lr.state()["log"] if "en panne" in x["text"]]
    assert len(turns) == 4 and len(told) == 2 and all("bibliothèque illisible" in x for x in told)
    # Rien ne peut s'écrire : le fil continue, et réessaiera.
    monkeypatch.setattr(lr, "save", lambda st: (_ for _ in ()).throw(OSError("disque plein")))
    r.tell(ValueError("autre panne"))
    assert "autre panne" not in r.failure


def test_the_terminal_shows_the_school(tmp_path):
    lr, _ = pupil(tmp_path)
    lr.cycle()
    lines = []
    cadence.show(cadence.Runner(lr).status(), lines.append)
    text = "\n".join(lines)
    assert "École : 1 cours sur 285 sujets" in text and "Obligations" in text and "pas encore d'examen" in text
