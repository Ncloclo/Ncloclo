set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

python := if os_family() == "windows" { ".venv/Scripts/python" } else { ".venv/bin/python" }
npm := if os_family() == "windows" { "npm.cmd" } else { "npm" }

# Liste les commandes
default:
    @just --list

# Bibliothèques du bot dans .venv (créé avec Python 3.12, voir README),
# outils des pages web (node_modules) et Chromium de Playwright (comme la CI)
install:
    uv python install 3.12
    {{ python }} -m pip install -r requirements-docker.txt ruff pip-audit mypy==2.4.1
    {{ npm }} install --no-audit --no-fund --no-package-lock
    node node_modules/@playwright/test/cli.js install chromium

# Tous les contrôles : Ruff, types, tests Python, pages web (ESLint, Chrome)
check: lint types test web

# Ruff
lint:
    {{ python }} -m ruff check .

# Types (mypy) : une minute la première fois, puis une vingtaine de secondes
types:
    {{ python }} -m mypy

# Tests Python (une vingtaine de minutes)
test:
    {{ python }} -m pytest tests -q -p no:cacheprovider

# Pages web : ESLint et tests navigateur dans Google Chrome (npm install une fois)
web:
    node node_modules/eslint/bin/eslint.js panel tests/web
    {{ python }} tests/web/build_sample.py
    node node_modules/@playwright/test/cli.js test -c tests/web/playwright.config.js --project chrome

# Panneau de contrôle (http://127.0.0.1:8765)
dev:
    {{ python }} trendguard_bot.py panel

# Journal du bot en direct (Ctrl+C ferme l'affichage, le bot continue)
journal:
    {{ python }} trendguard_bot.py journal

# État du portefeuille
statut:
    {{ python }} trendguard_bot.py status
