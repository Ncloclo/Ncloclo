"""TrendGuard : bot de suivi de tendance multi-cryptos sur Binance Spot.

Point d'entrée : python trendguard_bot.py <commande>. La carte complète, un
module par ligne, et les règles du code : docs/ARCHITECTURE.md.

Par où commencer
  trend_strategy.py    la règle : achats, ventes, taille des positions, rejeu
  bot.py               le bot : décision du jour (bot_routines.py : ce qui
                       tourne autour ; bot_execution.py : les ordres)
  porte.py             la porte d'exécution : contrôle avant chaque achat
  config.py            configuration du bot ; reglages.py : tous les réglages
  autonomy.py          superviseur, et lecture et écriture des fichiers du bot
  report.py            rapport de chaque nuit (sécurité, santé, conseils)
  savoir.py            noyau de savoir ; collecte.py : ses lectures du web
  cli.py               ligne de commande

Le moteur d'exécution Binance est dans le paquet v29, le panneau de contrôle
dans panel, les études reproductibles dans research.
"""
