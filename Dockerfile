# TrendGuard sur un serveur (docs/SERVEUR.md) : le bot et son panneau, ensemble.
#
# Le code est en lecture seule. Tout ce que le bot écrit va dans /data, un volume
# que la version suivante retrouve. Aucune clé n'entre dans l'image : vous les
# saisissez sur le serveur (trendguard set-keys).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 TZ=UTC
WORKDIR /app

# git : le bot dit sa version, et vérifie que son code est celui de GitHub.
# ATELIER=oui : de quoi lire les images, l'audio et la vidéo (« non » : 400 Mo de
# moins). FFmpeg vient d'une bibliothèque Python qui le contient, et OpenCV sans
# fenêtres : ceux de Debian amènent les pilotes graphiques, inutiles ici.
ARG ATELIER=oui
COPY requirements-docker.txt requirements-atelier.txt ./
RUN set -eu; \
    apt-get update; \
    apt-get install -y --no-install-recommends git; \
    rm -rf /var/lib/apt/lists/*; \
    git config --system --add safe.directory /app; \
    pip install --no-cache-dir -r requirements-docker.txt; \
    if [ "$ATELIER" != non ]; then \
        pip install --no-cache-dir -r requirements-atelier.txt imageio-ffmpeg==0.6.0; \
        cv="$(pip show opencv-python | sed -n 's/^Version: //p')"; \
        pip uninstall -y opencv-python; \
        pip install --no-cache-dir "opencv-python-headless==$cv"; \
        ln -s "$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" /usr/local/bin/ffmpeg; \
    fi

# Tout le dépôt, historique compris : le centre de sécurité et les examens du bot
# y lisent la même chose que sur un PC.
COPY . .
RUN python -m compileall -q trendguard v29 panel research trendguard_bot.py

RUN useradd --uid 10001 --create-home bot \
    && mkdir /data && chown bot:bot /data && chmod 700 /data
USER bot

# L'image ne se construit pas si le moteur d'exécution, le lanceur ou les entrées
# du panneau échouent sur cette machine. La suite complète tourne sur GitHub, et
# « trendguard maj » n'installe qu'une version où elle a réussi. Un second passage
# écarte la seule lenteur d'un petit serveur occupé ; un vrai défaut y échoue encore.
RUN essais() { python -m pytest -q -p no:cacheprovider tests/test_core.py tests/test_connecteur.py \
        tests/test_coupures.py tests/test_live_execution.py tests/test_live_planned.py tests/test_process_lock.py \
        tests/test_service.py tests/test_entrees.py tests/test_demenagement.py tests/test_serveur.py; }; \
    essais || { echo "Second passage"; essais; }

# Fichiers de passage et modèles de lecture : sur le disque, avec les données.
ARG VERSION=""
ENV TG_DOSSIER=/data \
    TG_SERVEUR=true \
    TG_VERSION=$VERSION \
    TMPDIR=/data/.temporaire \
    XDG_CACHE_HOME=/data/.cache \
    HF_HOME=/data/.cache/huggingface
VOLUME /data
LABEL trendguard=oui

HEALTHCHECK --interval=1m --timeout=20s --start-period=5m --start-interval=5s --retries=5 \
    CMD ["python", "trendguard_bot.py", "serveur", "sante"]

ENTRYPOINT ["python", "trendguard_bot.py"]
CMD ["serveur", "lancer"]
