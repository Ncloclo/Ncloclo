"""Le bot sur un serveur : l'image Docker, ses fichiers, et la commande
« trendguard » (serveur/trendguard), jouée avec un faux Docker et un vrai git."""

import os
import pathlib
import re
import shutil
import subprocess

import pytest

from trendguard import reglages, serveur, service

ROOT = pathlib.Path(__file__).resolve().parent.parent
GIT = shutil.which("git")
# Sous Windows, « bash » ouvre un autre système (WSL) : ces essais tournent sous Linux.
BASH = os.environ.get("TG_BASH") or (shutil.which("bash") if os.name != "nt" else None)
linux = pytest.mark.skipif(not BASH or not GIT, reason="un shell Linux et git")
OLD, NEW = "La version d'avant", "La version suivante"


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


# ---------- Les fichiers vont ensemble ----------

@pytest.mark.skipif(not GIT or not (ROOT / ".git").exists(), reason="un dépôt git")
def test_only_what_git_follows_enters_the_image():
    """Une liste blanche : une clé, une base ou un document posé dans ce dossier
    n'entre jamais dans l'image ; et rien de ce que git suit n'y manque, sinon le
    bot croirait son code modifié."""
    names = subprocess.run([GIT, "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    followed = {n.split("/")[0] for n in names if n} | {"serveur"}
    lines = [line for line in _read(".dockerignore").splitlines() if line and not line.startswith("#")]
    let_in = {line[1:] for line in lines if line.startswith("!")}
    assert lines[0] == "*"
    libraries = {n for n in followed if n.startswith("requirements")}
    assert let_in == (followed - libraries) | {".git", "requirements*.txt"}, let_in ^ followed
    assert {"**/.env", "**/*.db"} <= set(lines[1:]) - {f"!{n}" for n in let_in}


@pytest.mark.skipif(not GIT or not (ROOT / ".git").exists(), reason="un dépôt git")
def test_the_two_programs_are_executable_in_git():
    """Sinon l'installation le ferait elle-même, git verrait des fichiers modifiés,
    et « trendguard maj » refuserait toute nouvelle version."""
    told = subprocess.run([GIT, "ls-files", "-s", "serveur"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    modes = {line.split("\t")[1]: line.split()[0] for line in told.splitlines()}
    assert {name for name, mode in modes.items() if mode == "100755"} == {"serveur/installer.sh", "serveur/trendguard"}


def test_the_image_holds_no_secret_and_runs_as_nobody():
    image = _read("Dockerfile")
    assert not re.search(r"^(ENV|ARG).*(KEY|SECRET|PASSWORD|TOKEN|LIVE)", image, re.M)
    assert re.search(r'^CMD \["serveur", "lancer"\]$', image, re.M) and '"serveur", "sante"' in image
    assert image.index("USER bot") < image.index("pytest") < image.index("ENTRYPOINT")          # essais et bot : sans droit sur le code
    for test in re.findall(r"tests/test_\w+\.py", image):
        assert (ROOT / test).is_file(), test
    told = dict(re.findall(r"(TG_\w+)=(\S+)", image))
    assert told["TG_DOSSIER"] == "/data" and told["TG_SERVEUR"] == "true" and set(told) <= {n for _f, rows in reglages.SETTINGS for n in rows}
    folder = re.search(r"TMPDIR=(\S+)", image)[1]
    assert os.path.dirname(folder) == "/data" and os.path.basename(folder).startswith(".")      # service.fresh_temp le vide


def test_nothing_is_open_to_the_network():
    """Le panneau n'écoute que le serveur : aucun port publié, aucun droit de
    trop, et Docker lui-même hors de portée du bot."""
    plan = _read("docker-compose.yml")
    services = re.findall(r"^  (\w+):\n    <<: \*prudence$", plan, re.M)
    assert services == ["trendguard", "caddy", "ollama"] and plan.count("network_mode: host") == 1
    for never in ("ports:", "privileged", "docker.sock", "env_file", "0.0.0.0", "pid: host"):
        assert never not in plan, never
    assert "cap_drop: [ALL]" in plan and "no-new-privileges:true" in plan and plan.count("cap_add") == 1
    assert int(re.search(r"stop_grace_period: (\d+)s", plan)[1]) > service.LEAVE
    assert plan.count("read_only: true") == 2 and "OLLAMA_HOST: 127.0.0.1:11434" in plan and serveur.OLLAMA.endswith("127.0.0.1:11434")


def test_every_file_uses_the_same_names():
    script, plan, image, caddy = (_read(n) for n in ("serveur/trendguard", "docker-compose.yml", "Dockerfile", "serveur/Caddyfile"))
    port = next(rows["PANEL_PUBLIC_PORT"].default for _f, rows in reglages.SETTINGS if "PANEL_PUBLIC_PORT" in rows)
    assert f"reverse_proxy 127.0.0.1:{{$TG_PORT:{port}}}" in caddy
    # Ce que « trendguard internet » écrit est ce que Docker Compose donne à Caddy, et ce que Caddy lit.
    for name in ("TG_ADRESSE", "TG_CERTIFICAT", "TG_SNI"):
        assert f"ecrire {name} " in script and f"${{{name}:-" in plan and f"{{${name}:" in caddy
    assert {"domaine", "ip"} == set(re.findall(r"ecrire TG_CERTIFICAT (\w+)", script)) == set(re.findall(r"^\((\w+)\) \{", caddy, re.M))
    assert f"COMPTE={re.search(r'--uid (\d+)', image)[1]}" in script
    volumes = set(re.findall(r"name: (trendguard-\w+)", plan))
    assert set(re.findall(r"\btrendguard-(?:donnees|modeles|certificats)\b", script)) <= volumes
    assert set(re.findall(r"profil [+-] (\w+)", script)) == set(re.findall(r"profiles: \[(\w+)\]", plan))
    # Les actions qu'elle demande au bot existent, et ses codes de sortie sont les siens.
    for action in re.findall(r"bot serveur (\w+)", script):
        assert action in ("adresse", "modele", "controles")
    assert [serveur.GREEN, serveur.RED, serveur.RUNNING] == [0, 1, 3] and re.search(r"0\) ;;\n\s+1\) arret.*échoué.*\n\s+3\) arret.*encore", script)


def test_the_service_without_docker_asks_the_same():
    unit = _read("serveur/trendguard.service")
    assert "KillMode=mixed" in unit and int(re.search(r"TimeoutStopSec=(\d+)", unit)[1]) > service.LEAVE
    assert "TG_SERVEUR=true" in unit and "trendguard_bot.py serveur lancer" in unit and "NoNewPrivileges=true" in unit
    folder = re.search(r"TG_DOSSIER=(\S+)", unit)[1]
    assert f"TMPDIR={folder}/." in unit and folder.endswith(re.search(r"StateDirectory=(\S+)", unit)[1])


# ---------- La commande, avec un faux Docker ----------

DOCKER = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$MONDE/docker.txt"
case "$*" in
  "compose ps "*) if [ -e "$MONDE/marche" ]; then echo abc; fi ;;
  "compose stop"*) rm -f "$MONDE/marche" ;;
  *"serveur controles"*) exit "$(cat "$MONDE/controles")" ;;
  *"serveur adresse https"*|*"serveur adresse bot"*) [ ! -e "$MONDE/refus" ] || exit 1; echo https://bot.example.org > "$MONDE/adresse" ;;
  *"serveur adresse non"*) : > "$MONDE/adresse" ;;
  *"serveur adresse"*) cat "$MONDE/adresse" ;;
  *"demenager importer"*) cat > "$MONDE/recu"; exit "$(cat "$MONDE/import")" ;;
  "compose build "*) [ ! -e "$MONDE/casse" ] ;;
  "compose up "*"--wait"*) touch "$MONDE/marche"; if [ -e "$MONDE/panne" ]; then rm "$MONDE/panne"; exit 1; fi ;;
esac
"""


class Server:
    """Un serveur d'essai : le dépôt cloné, la commande, et de faux programmes."""

    def __init__(self, tmp_path):
        self.root, self.world, self.origin = tmp_path / "opt" / "trendguard", tmp_path / "monde", tmp_path / "github"
        fakes = tmp_path / "bin"
        for folder in (self.world, fakes):
            folder.mkdir()
        for name, text in (("docker", DOCKER), ("id", "#!/usr/bin/env bash\necho 0\n"), ("sleep", "#!/usr/bin/env bash\n"),
                           ("curl", '#!/usr/bin/env bash\necho "curl $*" >> "$MONDE/docker.txt"\n[ ! -e "$MONDE/ferme" ] || exit "$(cat "$MONDE/ferme")"\n')):
            (fakes / name).write_text(text, encoding="utf-8", newline="\n")
            (fakes / name).chmod(0o755)
        for name, value in (("controles", "0"), ("import", "0"), ("adresse", ""), ("marche", "")):
            (self.world / name).write_text(value, encoding="utf-8")
        self.env = {**os.environ, "PATH": f"{fakes}{os.pathsep}{os.environ['PATH']}", "MONDE": str(self.world), "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.org", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.org"}
        self.origin.mkdir()
        self.git(self.origin, "init", "-q", "-b", "main")
        (self.origin / "serveur").mkdir()
        for name in ("trendguard", "sans-docker.sh"):
            shutil.copy(ROOT / "serveur" / name, self.origin / "serveur" / name)
        self.publish(OLD)
        self.git(tmp_path, "clone", "-q", str(self.origin), str(self.root))
        self.old = self.head()

    def git(self, folder, *args):
        return subprocess.run([GIT, *args], cwd=folder, env=self.env, capture_output=True, text=True, check=True).stdout.strip()

    def publish(self, title):
        (self.origin / "code.py").write_text(title, encoding="utf-8")
        self.git(self.origin, "add", ".")
        self.git(self.origin, "commit", "-q", "-m", title)
        return self.git(self.origin, "rev-parse", "HEAD")

    def head(self):
        return self.git(self.root, "rev-parse", "HEAD")

    def run(self, *args, cwd=None, code=0, **kw):
        out = subprocess.run([BASH, str(self.root / "serveur" / "trendguard"), *args], cwd=cwd or self.world, env=self.env, capture_output=True,
                             text=True, encoding="utf-8", timeout=60, **{"stdin": subprocess.DEVNULL, **kw})
        assert out.returncode == code, out.stdout + out.stderr
        return out.stdout + out.stderr

    def docker(self):
        """Ce qui a été demandé à Docker depuis la dernière fois."""
        path = self.world / "docker.txt"
        asked = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        path.unlink(missing_ok=True)
        return [a for a in asked if not a.startswith("compose ps")]

    def choices(self):
        path = self.root / ".env"
        return dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()) if path.exists() else {}


@pytest.fixture
def server(tmp_path):
    return Server(tmp_path)


@linux
def test_any_command_of_the_bot_runs_in_its_container(server):
    server.run("status")
    assert server.docker() == ["compose exec -T trendguard python trendguard_bot.py status"]
    (server.world / "marche").unlink()                                   # bot arrêté : un conteneur d'un instant
    server.run("rapport", "maintenant")
    assert server.docker() == ["compose run --rm --no-deps -T trendguard rapport maintenant"]
    assert "trendguard maj" in server.run() and server.docker() == []


@linux
def test_stopping_and_starting_say_what_they_do(server):
    up = "compose up --detach --wait --wait-timeout 480"
    assert "rien n'est perdu" in server.run("arreter") and server.docker() == ["compose stop"]
    assert "en marche" in server.run("demarrer") and server.docker() == [up]
    assert "en marche" in server.run("redemarrer") and server.docker() == ["compose stop trendguard", up]
    (server.world / "panne").touch()
    said = server.run("demarrer", code=1)
    assert "trendguard journal" in said and "en marche" not in said


@linux
def test_the_next_version_is_installed_once_its_checks_are_green(server):
    assert "déjà la dernière version" in server.run("maj") and server.docker() == []
    new = server.publish(NEW)
    for code, why in (("1", "a échoué à ses contrôles"), ("3", "encore contrôlée"), ("4", "Impossible de savoir")):
        (server.world / "controles").write_text(code, encoding="utf-8")
        assert why in server.run("maj", code=1) and server.head() == server.old
        assert not [a for a in server.docker() if "build" in a or "up" in a.split()]
    (server.world / "controles").write_text("0", encoding="utf-8")
    assert f"Version {new[:7]} en service" in server.run("maj") and server.head() == new
    asked = server.docker()
    assert asked[0].endswith(f"serveur controles {new}") and asked[1:4] == [
        "tag trendguard:latest trendguard:avant", "compose build --pull trendguard", "compose up --detach --wait --wait-timeout 480"]
    assert "label=trendguard=oui" in asked[4] and server.choices()["TG_VERSION"] == new


@linux
def test_a_version_that_does_not_start_gives_way_to_the_one_before(server):
    new = server.publish(NEW)
    (server.world / "panne").touch()
    said = server.run("maj", code=1)
    assert f"La version {server.old[:7]} est de retour" in said and server.head() == server.old != new
    asked = server.docker()
    assert asked.index("tag trendguard:avant trendguard:latest") < len(asked) - 1 and asked[-1].startswith("compose up")
    assert server.choices()["TG_VERSION"] == server.old and (server.world / "marche").exists()


@linux
def test_a_version_that_does_not_build_here_changes_nothing(server):
    new = server.publish(NEW)
    (server.world / "casse").touch()
    said = server.run("maj", code=1)
    assert f"{new[:7]} ne se construit pas ici" in said and f"({server.old[:7]}) continue" in said and server.head() == server.old
    asked = server.docker()
    assert asked[-1] == "compose build --pull trendguard" and server.choices()["TG_VERSION"] == server.old        # le bot n'a pas été touché


@linux
def test_nothing_is_installed_over_modified_files(server):
    server.publish(NEW)
    (server.root / "code.py").write_text("à la main", encoding="utf-8")
    assert "ont été modifiés" in server.run("maj", code=1) and server.head() == server.old and server.docker() == []


@linux
def test_an_archive_comes_in_while_the_bot_is_closed(server, tmp_path):
    (tmp_path / "essai.zip").write_text("l'archive", encoding="utf-8")
    server.run("demenager", "importer", "essai.zip", "--remplacer", cwd=tmp_path)
    assert (server.world / "recu").read_text(encoding="utf-8") == "l'archive"
    assert server.docker() == ["compose stop trendguard", "compose run --rm --no-deps -T trendguard demenager importer - --remplacer",
                               "compose up --detach --wait --wait-timeout 480"]
    (server.world / "import").write_text("1", encoding="utf-8")          # refusée : c'est dit, et le bot repart quand même
    server.run("demenager", "importer", str(tmp_path / "essai.zip"), code=1)
    assert server.docker()[-1].startswith("compose up") and (server.world / "marche").exists()
    assert "introuvable" in server.run("demenager", "importer", "absent.zip", code=1) and server.docker() == []
    server.run("demenager", "exporter", "-")
    assert server.docker() == ["compose exec -T trendguard python trendguard_bot.py demenager exporter -"]


@linux
def test_the_panel_opens_to_internet_and_closes(server):
    assert "fermé à Internet" in server.run("internet")
    server.docker()
    assert "https://bot.example.org est ouverte" in server.run("internet", "https://bot.example.org")
    assert server.choices() == {"TG_ADRESSE": "https://bot.example.org", "TG_CERTIFICAT": "domaine", "TG_SNI": "aucun", "COMPOSE_PROFILES": "web"}
    asked = server.docker()
    assert "compose up --detach --force-recreate --no-deps caddy" in asked
    assert any("--connect-to bot.example.org:443:127.0.0.1:443 https://bot.example.org/api/health" in a for a in asked)
    (server.world / "refus").touch()                                     # mot de passe refusé : rien d'autre ne change
    before = server.choices()
    server.run("internet", "https://autre.example.org", code=1)
    assert server.choices() == before and not [a for a in server.docker() if "caddy" in a]
    server.run("internet", "non")
    assert server.choices()["COMPOSE_PROFILES"] == "" and "compose --profile web rm --stop --force caddy" in server.docker()


@linux
def test_an_address_without_a_certificate_says_why(server):
    (server.world / "ferme").write_text("60", encoding="utf-8")
    said = server.run("internet", "https://bot.example.org", code=1)
    assert "ports 80 et 443" in said and "ne mène pas encore à ce serveur" in said and "aucune encore" in said
    (server.world / "ferme").write_text("22", encoding="utf-8")          # le certificat est là, le panneau non
    said = server.run("internet", "https://bot.example.org", code=1)
    assert "Le certificat est bon" in said and "ports 80" not in said


@linux
@pytest.mark.parametrize("address, kind, sni", [("https://203.0.113.7", "ip", "203.0.113.7"), ("https://[2001:db8::1]", "ip", "2001:db8::1")])
def test_a_bare_address_gets_its_own_kind_of_certificate(server, address, kind, sni):
    fake = server.world.parent / "bin" / "docker"
    fake.write_text(DOCKER.replace("https://bot.example.org", address), encoding="utf-8", newline="\n")
    server.run("internet", address)
    assert server.choices()["TG_CERTIFICAT"] == kind and server.choices()["TG_SNI"] == sni


@linux
def test_the_same_commands_without_docker(server, tmp_path):
    """Un service de systemd à la place des conteneurs : mêmes commandes, mêmes
    messages, et Docker n'est jamais appelé."""
    unit = tmp_path / "trendguard.service"
    unit.write_text("", encoding="utf-8")
    server.env["TG_SERVICE"] = str(unit)
    fakes = tmp_path / "bin"
    systemctl = ('#!/usr/bin/env bash\ncase "$1" in\n  is-active) [ -e "$MONDE/marche" ] ;;\n  start) echo start >> "$MONDE/docker.txt"; touch "$MONDE/marche" ;;\n'
                 '  stop) echo stop >> "$MONDE/docker.txt"; rm -f "$MONDE/marche" ;;\nesac\n')
    sudo = '''#!/usr/bin/env bash
while [ "${1##*/}" != python ]; do shift; done; shift 2
echo "bot $*" >> "$MONDE/docker.txt"
case "$*" in
  "serveur controles"*) exit "$(cat "$MONDE/controles")" ;;
  "demenager importer"*) cat > "$MONDE/recu" ;;
  "serveur sante") [ ! -e "$MONDE/panne" ] || { [ "$(cat "$MONDE/panne")" != "$(git -C "$DEPOT" rev-parse HEAD)" ]; } ;;
esac
'''
    python = server.root / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    for path, text in ((fakes / "systemctl", systemctl), (fakes / "sudo", sudo), (python, '#!/usr/bin/env bash\necho "pip" >> "$MONDE/docker.txt"\n')):
        path.write_text(text, encoding="utf-8", newline="\n")
        path.chmod(0o755)
    server.env["DEPOT"] = str(server.root)
    server.run("status")
    assert server.docker() == ["bot status"]
    assert "rien n'est perdu" in server.run("arreter") and "en marche" in server.run("demarrer")
    assert server.docker() == ["stop", "start", "bot serveur sante"]
    (tmp_path / "essai.zip").write_text("l'archive", encoding="utf-8")
    server.run("demenager", "importer", "essai.zip", cwd=tmp_path)
    assert server.docker() == ["stop", "bot demenager importer -", "start", "bot serveur sante"]
    assert (server.world / "recu").read_text(encoding="utf-8") == "l'archive"
    for word in ("internet", "ia"):
        assert "demande Docker" in server.run(word, "x", code=1)
    new = server.publish(NEW)
    assert f"Version {new[:7]} en service" in server.run("maj") and server.head() == new
    assert server.docker() == [f"bot serveur controles {new}", "pip", "stop", "start", "bot serveur sante"]
    bad = server.publish("Une version qui ne démarre pas")
    (server.world / "panne").write_text(bad, encoding="utf-8")
    assert f"La version {new[:7]} est de retour" in server.run("maj", code=1) and server.head() == new


@linux
def test_the_scripts_are_correct(tmp_path):
    for name in ("trendguard", "installer.sh", "sans-docker.sh"):
        subprocess.run([BASH, "-n", str(ROOT / "serveur" / name)], check=True)
    if shutil.which("shellcheck"):
        out = subprocess.run(["shellcheck", "-x", "--severity=warning", "serveur/trendguard", "serveur/installer.sh"], cwd=ROOT,
                             capture_output=True, text=True)
        assert out.returncode == 0, out.stdout
