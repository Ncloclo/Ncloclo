import atexit
import logging
import os
import re
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace
from urllib.parse import unquote

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

# Les essais ont leurs réglages et leurs fichiers : lancés sur le PC où le bot
# tourne, ils donnent le même résultat que sur GitHub et ne touchent à aucune
# de ses bases. Posé avant d'importer le bot, dont les emplacements par défaut
# se calculent à l'import.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"              # le .env du bot n'est pas chargé
os.environ.pop("TG_DOSSIER", None)                      # ni ses fichiers d'un serveur : lu à l'import
from trendguard.environnement import limit_math_threads  # noqa: E402

limit_math_threads()                                    # comme le bot : un seul fil de calcul, posé avant numpy
import v29  # noqa: E402

v29.FILES_DIR = tempfile.mkdtemp(prefix="trendguard_essais_")
atexit.register(shutil.rmtree, v29.FILES_DIR, ignore_errors=True)
from fake_binance import FakeBinance  # noqa: E402
from trendguard import modele_local, reglages  # noqa: E402

for _name in [n for n in os.environ if reglages.setting(n) or n in v29.ENV_DOC]:
    del os.environ[_name]                               # placés par VS Code (python.terminal.useEnvFile)

BOT_FILES = re.compile(r"data_\w+|trendguard[_.](?!\w+\.py$).+|\.env|rapports|sauvegardes|rejeu_trendguard\.html")
_refused = []


def bot_file(path):
    """Le nom du fichier du bot installé dans ce dossier que désigne `path`
    (base, état, journal, données, .env), ou ""."""
    if not isinstance(path, (str, bytes, os.PathLike)):
        return ""                                       # descripteur déjà ouvert
    path = os.fsdecode(path)
    if path.startswith("file:"):                        # adresse SQLite (lecture seule)
        path = unquote(path[5:].split("?", 1)[0])
        path = path.lstrip("/") if os.name == "nt" else path
    full, root = (os.path.normcase(os.path.abspath(p)) for p in (path, ROOT))
    if not full.startswith(root + os.sep):
        return ""
    name = full[len(root) + 1:]
    return name if BOT_FILES.fullmatch(name.split(os.sep)[0]) else ""


def outside(event, args):
    """La machine hors de ce PC qu'un essai cherche à joindre, ou ""."""
    host = args[0] if event == "socket.getaddrinfo" else args[1][0] if isinstance(args[1], tuple) and args[1] else ""
    host = os.fsdecode(host) if isinstance(host, bytes) else str(host or "")
    return "" if host.startswith(("127.", "0.0.0.0", "::", "localhost")) else host


def inside_a_folder():
    """Sous Linux, effacer un dossier ouvre et efface chacun de ses noms à partir
    du dossier déjà ouvert : ces noms seuls ne disent pas où ils sont, et le
    dossier entier a été jugé juste avant (« shutil.rmtree »)."""
    return sys._getframe(2).f_code.co_name.startswith("_rmtree_safe_fd")


def _guard(event, args):
    """Refuse, et retient, l'ouverture d'un fichier du bot par un essai, ou sa
    sortie sur Internet (le site change, tombe ou limite : l'essai aussi)."""
    if event in ("open", "sqlite3.connect", "os.remove", "os.rename", "os.mkdir", "os.scandir", "os.listdir", "shutil.rmtree"):
        if inside_a_folder():
            return
        for name in filter(None, map(bot_file, args[:2] if event == "os.rename" else args[:1])):
            _refused.append(name)
            raise RuntimeError(f"un essai ouvre un fichier du bot : {name}")
    elif event in ("socket.getaddrinfo", "socket.connect") and outside(event, args):
        _refused.append(outside(event, args))
        raise OSError(f"un essai va sur Internet : {outside(event, args)}")


sys.addaudithook(_guard)


def pytest_runtest_logreport(report):
    """Sur GitHub, chaque test en échec devient une annotation, lisible sans
    se connecter (zéro échec silencieux)."""
    if report.failed and os.environ.get("GITHUB_ACTIONS") == "true":
        path, line, _name = report.location
        lines = [x for x in (report.longreprtext or "").splitlines() if x.strip()]
        why = [x[1:].strip() for x in lines if x.startswith("E ")][:3] or lines[-1:] or ["échec"]
        msg = f"{report.nodeid} ({report.when}) : " + " | ".join(why)[:500]
        msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        sys.__stdout__.write(f"\n::error file={path},line={(line or 0) + 1}::{msg}\n")
        sys.__stdout__.flush()


@pytest.fixture(autouse=True)
def _exchange_clock_reset():
    """L'heure du bot (écart avec Binance) est globale : remise à zéro
    avant et après chaque test."""
    v29.set_clock_offset_ms(0)
    yield
    v29.set_clock_offset_ms(0)


@pytest.fixture(autouse=True)
def _alone():
    """Un essai qui ouvre un fichier du bot, ou va sur Internet, échoue, même
    si le code essayé a avalé le refus."""
    _refused.clear()
    yield
    assert not _refused, f"cet essai ouvre des fichiers du bot ou va sur Internet : {sorted(set(_refused))}"


@pytest.fixture(autouse=True)
def _ollama_open(monkeypatch):
    """Ollama passe pour ouvert, qu'il le soit ou non sur ce PC, et sans modèle
    en mémoire : aucun essai ne lui parle. La conversation d'un essai finit avec
    lui."""
    monkeypatch.setattr(modele_local, "_listens", lambda url: True)
    monkeypatch.setattr(modele_local, "kept", lambda url: {})
    yield
    modele_local.disengage()


@pytest.fixture(scope="session")
def market():
    """Le marché inventé des tests de l'étude (tests/commun_etude.py), avec ses
    repères : préparé une seule fois."""
    from commun_etude import synthetic

    from trendguard import etude_rejeu
    return etude_rejeu.prepare(*synthetic())


@pytest.fixture
def logger():
    lg = logging.getLogger("test.v29")
    lg.setLevel(logging.DEBUG)
    return lg


def make_cfg(run_mode="paper", **kw):
    base = dict(run_mode=run_mode, db_file=":memory:",
                log_file=os.devnull, lock_file=os.devnull,
                heartbeat_log_file=os.devnull)
    if run_mode == "live":
        base.update(enable_live_trading=True,
                    live_confirmation="I_UNDERSTAND_RISK")
    base.update(kw)
    return v29.Config(**base)


def build_env(run_mode="live", fb=None, logger=None, **cfg_kw):
    logger = logger or logging.getLogger("test.v29")
    fb = fb or FakeBinance()
    cfg = make_cfg(run_mode, **cfg_kw)
    ex = v29.ExchangeAdapter(cfg, logger, exchange=fb)
    ex.sleep = lambda s: None
    ex.load_markets()
    store = v29.Store(":memory:", logger)
    notifier = v29.Notifier("", "", logger=logger)
    risk = v29.RiskEngine(cfg, logger)
    eng = v29.ExecutionEngine(cfg, logger, ex, store, notifier, risk)
    ctx = v29.BotContext()
    if run_mode == "paper":
        ctx.portfolio.paper_cash = 1000.0
    ex.bind_paper_context(ctx)
    return SimpleNamespace(fb=fb, cfg=cfg, ex=ex, store=store, risk=risk,
                           eng=eng, ctx=ctx, logger=logger)


def fresh_closed(cfg, atr=0.002, adx=25.0):
    now_ms = int(time.time() * 1000)
    return {"ts": now_ms - v29._timeframe_ms(cfg.timeframe), "atr": atr,
            "adx": adx, "realized_vol": 0.5, "last_swing_low": float("nan")}


def buy_signal(module="trend", tier="A"):
    return v29.Signal("BUY", "TREND_UP", module, tier, 60, None)


def open_live_position(env, price=0.10, atr=0.002):
    env.fb.set_price(price)
    closed = fresh_closed(env.cfg, atr=atr)
    candle_ts = int(time.time() * 1000)
    equity = env.ex.get_equity(env.ctx, force=True)
    res = env.eng.enter(env.ctx, closed, buy_signal(), price, candle_ts, equity)
    return res


@pytest.fixture
def live_env(logger):
    return build_env("live", logger=logger)


@pytest.fixture
def paper_env(logger):
    return build_env("paper", logger=logger)
