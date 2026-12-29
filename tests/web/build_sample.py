"""Exemples pour les tests navigateur (tests/web/*.spec.js), sans réseau : la
page du vrai rejeu du bot sur le marché synthétique des tests Python, une
étude des vrais agents de l'Atelier (exemple_etude.py) et l'École du bot
(exemple_ecole.py).

  python tests/web/build_sample.py      # écrit sample.html, etude.json et ecole.json dans tests/web/.out/
"""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, os.path.dirname(HERE), HERE]

from trendguard.environnement import limit_math_threads  # noqa: E402

limit_math_threads()                                    # comme le bot : un seul fil de calcul, posé avant numpy

import exemple_ecole  # noqa: E402
import exemple_etude  # noqa: E402

from test_trendguard import SIM_FROM, synthetic_market  # noqa: E402
from trendguard import replay_animation as ra  # noqa: E402

OUT = os.path.join(HERE, ".out", "sample.html")

if __name__ == "__main__":
    close, volume = synthetic_market()
    data = ra.build_replay(close, volume, str(close.index[SIM_FROM].date()))
    data.update(generated="exemple (marché synthétique des tests)", paper_live=None)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(ra.render_html(data))
    print(f"{OUT} ({len(data['dates'])} jours, {data['metrics']['trades']} trades)")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        study, desk = exemple_etude.build(folder)
        school = exemple_ecole.build(folder, desk)
    for name, sample in (("etude", study), ("ecole", school)):
        with open(os.path.join(HERE, ".out", f"{name}.json"), "w", encoding="utf-8") as fh:
            json.dump(sample, fh, ensure_ascii=False, allow_nan=False)
    print(f"etude.json ({len(study['vue']['items'])} études, {len(study['textes'])} textes) ; "
          f"ecole.json ({len(school['vue']['routes'])} contenus, {len(school['textes'])} textes)")
