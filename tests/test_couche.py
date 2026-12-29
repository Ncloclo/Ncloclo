"""La couche de neurones que le bot entraîne (trendguard/couche.py) : elle
apprend vraiment, elle se garde, et une couche abîmée n'est jamais employée."""

import numpy as np

from trendguard import couche, sens

TRAPS = 8


def task(subjects=60, per=4, seed=3):
    """Des questions qui dévient toutes du même côté, vers des phrases qui
    attirent tout et ne répondent à rien (sujet -1) : ce que la couche doit
    comprendre sur certains sujets, et appliquer aux autres."""
    rng = np.random.default_rng(seed)
    centers, traps = sens.unit(rng.normal(size=(subjects, sens.DIM))), sens.unit(rng.normal(size=(TRAPS, sens.DIM)))
    key = np.repeat(np.arange(subjects), per)

    def about(shift):
        return (centers[key] + shift + 0.02 * rng.normal(size=(len(key), sens.DIM))).astype(np.float32)
    questions = sens.unit(about(1.4 * traps[rng.integers(TRAPS, size=len(key))]))
    return key, questions, np.concatenate([key, np.full(TRAPS, -1)]), np.concatenate([sens.unit(about(0)), traps.astype(np.float32)])


def lesson(key, questions, of, phrases):
    right = key[:, None] == of[None, :]
    return couche.Lesson(questions, phrases, right, np.ones_like(right))


def found(key, moved, of, phrases):
    return float((of[(moved @ phrases.T).argmax(axis=1)] == key).mean())


def test_a_layer_changes_nothing_until_it_has_learnt():
    _key, q, _of, _p = task(subjects=4)
    fresh = couche.Layer()
    np.testing.assert_allclose(fresh(q), q, atol=1e-5)
    assert fresh.size == 2 * sens.DIM * couche.RANK
    assert couche.fit(couche.Lesson(q[:1], q[:1], np.ones((1, 1), dtype=bool), np.ones((1, 1), dtype=bool)), 1).size == couche.DRAWS * fresh.size


def test_what_it_learns_on_some_subjects_serves_the_others():
    key, q, of, p = task()
    seen = key < 48
    known = of < 48                                    # douze sujets lui sont cachés : ni leurs questions, ni leurs phrases
    layer = couche.fit(lesson(key[seen], q[seen], of[known], p[known]))
    before, after = (found(key[~seen], x[~seen], of, p) for x in (q, layer(q)))
    assert before < 0.3 and after > 0.9, (before, after)
    np.testing.assert_allclose(np.linalg.norm(layer(q), axis=1), 1.0, atol=1e-5)
    np.testing.assert_array_equal(couche.fit(lesson(key[seen], q[seen], of[known], p[known])).u, layer.u)      # mêmes données, même couche


def test_a_phrase_nobody_can_judge_does_not_count():
    """Une phrase du même sujet dont on ignore si elle répond n'est ni bonne,
    ni mauvaise. L'éloigner enseignerait une erreur."""
    key, q, of, p = task(subjects=8, per=2)
    first, sibling = np.arange(0, len(key), 2), np.arange(1, len(key), 2)
    right = np.zeros((len(first), len(p)), dtype=bool)
    right[np.arange(len(first)), first] = True
    against = np.ones_like(right)
    against[np.arange(len(first)), sibling] = False
    strict, fair = (couche.fit(couche.Lesson(q[first], p, right, a), epochs=60) for a in (np.ones_like(right), against))
    near = [float((layer(q[first]) * p[sibling]).sum(axis=1).mean()) for layer in (strict, fair)]
    assert near[1] > near[0]


def test_a_layer_is_kept_and_a_broken_one_is_never_used(tmp_path):
    key, q, of, p = task(subjects=6, per=2)
    layer, path = couche.fit(lesson(key, q, of, p), epochs=2), str(tmp_path / "ici" / "couche.npz")
    couche.save(layer, path)
    np.testing.assert_allclose(couche.load(path)(q), layer(q), atol=1e-6)
    assert [f.name for f in (tmp_path / "ici").iterdir()] == ["couche.npz"]    # aucun brouillon laissé
    with open(path, "wb") as fh:
        fh.write(b"abime")
    assert couche.load(path) is None and couche.load(str(tmp_path / "rien.npz")) is None
    for u, v in ((np.zeros((4, 2)), np.zeros((4, 2))), (np.zeros((sens.DIM, 2)), np.zeros((sens.DIM, 3))),
                 (np.full((sens.DIM, 2), np.nan), np.zeros((sens.DIM, 2)))):   # un autre réseau, deux moitiés différentes, un calcul raté
        with open(path, "wb") as fh:
            np.savez(fh, u=u, v=v)
        assert couche.load(path) is None
