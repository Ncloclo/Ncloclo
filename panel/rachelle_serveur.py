"""Rachelle et le serveur distant (docs/SERVEUR.md), en français et en anglais :
comment y mettre le bot ; et, quand il y est, comment ouvrir ce panneau, d'un
téléphone aussi, et le tenir à jour. Elle explique, elle ne lance rien.

Les commandes sont écrites comme sur un PC ; sur un serveur, le panneau les
montre sous leur forme courte (systeme.typed).
"""

from __future__ import annotations

from typing import Any, Dict, Mapping

from trendguard.serveur import LEAST

BOT = "python trendguard_bot.py"
GUIDE = "docs/SERVEUR.md"
SAID: Dict[str, Dict[str, str]] = {
    "fr": {
        "pc": "le PC", "server": "le serveur",
        "move": (
            "**Mettre le bot sur un serveur** : il y tourne jour et nuit, même votre PC éteint.\n"
            "- 1. Louez un petit serveur sous Ubuntu : 2 Go de mémoire suffisent, 8 Go pour y avoir aussi un modèle d'IA local. "
            "Pas aux États-Unis, au Canada ni aux Pays-Bas : Binance n'y sert personne.\n"
            "- 2. Sur ce serveur, deux commandes installent tout : sudo git clone https://github.com/Ncloclo/Ncloclo.git "
            "/opt/trendguard puis sudo /opt/trendguard/serveur/installer.sh\n"
            "- 3. Sur votre PC, {bot} serveur ouvrir compte@adresse montre son panneau dans votre navigateur, par un tunnel "
            "chiffré.\n"
            "- 4. {bot} serveur envoyer compte@adresse y emmène votre essai et ce que le bot a appris. Aucune clé ne part : vous "
            "les saisissez là-bas.\n"
            "- 5. Arrêtez alors le bot du PC (bouton ARRÊTER) : un seul doit tourner.\n"
            "- 6. Pour votre téléphone, sur le serveur : trendguard internet https://votre-adresse (mot de passe et certificat, "
            "sans rien payer de plus).\n"
            "Le bot y démarre avec de l'argent fictif, comme ici. Le pas à pas est dans {guide}."),
        "there": (
            "**Le bot est sur votre serveur** : il y tourne jour et nuit, et repart seul avec lui. Dans ces pages, « ce PC » "
            "désigne ce serveur.\n"
            "- {door}\n"
            "- Ce que le serveur permet, et ce qu'il reste à faire : trendguard serveur\n"
            "- La version suivante, si ses contrôles sont au vert : trendguard maj\n"
            "- De temps en temps, une copie chez vous, depuis votre PC : {bot} serveur sauver compte@adresse\n"
            "Le pas à pas est dans {guide}."),
        "open": "Ce panneau s'ouvre à {url} avec votre mot de passe, ou par votre tunnel SSH.",
        "shut": "Ce panneau ne s'ouvre que par votre tunnel SSH, depuis votre PC : {bot} serveur ouvrir compte@adresse",
        "phone": (
            "**Se connecter depuis un téléphone** : ouvrez {url}, où que vous soyez, et entrez votre mot de passe.\n"
            "- Pour l'avoir comme une application : « Ajouter à l'écran d'accueil » dans le menu du navigateur.\n"
            "- L'argent réel et le code ne s'y règlent pas : seulement par votre tunnel SSH.\n"
            "- Mot de passe oublié : {bot} set-panel-password, sur le serveur."),
        "phone_shut": (
            "**Se connecter depuis un téléphone** : votre serveur n'est encore ouvert à personne. Pour l'ouvrir, lancez sur le "
            "serveur trendguard internet https://votre-adresse (son nom de domaine ou, si vous n'en avez pas, son adresse IP). "
            "Il vous demande un mot de passe de {least} caractères au moins, obtient un certificat gratuit, et ce panneau s'ouvre "
            "à cette adresse, d'où que vous soyez."),
        "access": (
            "- Par votre tunnel SSH, il faut déjà pouvoir entrer dans le serveur ; par son adresse publique, un mot de passe de "
            "{least} caractères au moins.\n"
            "- Pour créer ou changer ce mot de passe : {bot} set-panel-password, sur le serveur (saisie masquée).\n"
            "- Chaque appareil reste connecté 30 jours ; « Se déconnecter » dans Réglages.\n"
            "- Pour déconnecter tous les appareils : changez le mot de passe, puis trendguard redemarrer.\n"),
        "autonomy": (
            "**Autonomie** : le serveur tient en marche le bot et ce panneau ; il les relance s'ils tombent, et ils repartent "
            "seuls avec lui. ARRÊTER est respecté : aucune relance, même au redémarrage, jusqu'au prochain AUTO."),
        "ip": "l'adresse IP de ce serveur, qui ne change pas : elle ne servirait à personne d'autre",
        "ports": "- Votre serveur n'ouvre que SSH et, si vous l'avez voulu, son adresse chiffrée : n'y ouvrez aucun autre port."},
    "en": {
        "pc": "the PC", "server": "the server",
        "move": (
            "**Putting the bot on a server**: it runs there day and night, even with your PC off.\n"
            "- 1. Rent a small Ubuntu server: 2 GB of memory is enough, 8 GB to have a local AI model there too. Not in the "
            "United States, Canada or the Netherlands: Binance serves nobody there.\n"
            "- 2. On that server, two commands install everything: sudo git clone https://github.com/Ncloclo/Ncloclo.git "
            "/opt/trendguard then sudo /opt/trendguard/serveur/installer.sh\n"
            "- 3. On your PC, {bot} serveur ouvrir account@address shows its panel in your browser, through an encrypted tunnel.\n"
            "- 4. {bot} serveur envoyer account@address takes your trial and what the bot has learnt there. No key leaves: you "
            "type them over there.\n"
            "- 5. Then stop the bot on the PC (STOP button): only one must run.\n"
            "- 6. For your phone, on the server: trendguard internet https://your-address (password and certificate, at no extra "
            "cost).\n"
            "The bot starts there with fictional money, as here. The step-by-step guide is in {guide} (in French)."),
        "there": (
            "**The bot is on your server**: it runs there day and night, and starts again by itself with it. In these pages, "
            "“this PC” means this server.\n"
            "- {door}\n"
            "- What the server allows, and what is left to do: trendguard serveur\n"
            "- The next version, if its checks are green: trendguard maj\n"
            "- From time to time, a copy at home, from your PC: {bot} serveur sauver account@address\n"
            "The step-by-step guide is in {guide} (in French)."),
        "open": "This panel opens at {url} with your password, or through your SSH tunnel.",
        "shut": "This panel only opens through your SSH tunnel, from your PC: {bot} serveur ouvrir account@address",
        "phone": (
            "**Connecting from a phone**: open {url}, wherever you are, and enter your password.\n"
            "- To have it as an app: “Add to Home screen” in the browser menu.\n"
            "- Real money and code cannot be set from there: only through your SSH tunnel.\n"
            "- Forgotten password: {bot} set-panel-password, on the server."),
        "phone_shut": (
            "**Connecting from a phone**: your server is not open to anyone yet. To open it, run on the server trendguard internet "
            "https://your-address (its domain name or, without one, its IP address). It asks you for a password of at least "
            "{least} characters, gets a free certificate, and this panel opens at that address, wherever you are."),
        "access": (
            "- Through your SSH tunnel, you must already be able to enter the server; through its public address, a password of at "
            "least {least} characters.\n"
            "- To create or change this password: {bot} set-panel-password, on the server (masked input).\n"
            "- Each device stays signed in for 30 days; « Log out » in Settings.\n"
            "- To sign out every device: change the password, then trendguard redemarrer.\n"),
        "autonomy": (
            "**Autonomy**: the server keeps the bot and this panel running; it restarts them if they fall, and they start again "
            "by themselves with it. STOP is respected: no restart, even after a reboot, until the next AUTO."),
        "ip": "this server's IP address, which does not change: the key would be useless to anyone else",
        "ports": "- Your server only opens SSH and, if you wanted it, its encrypted address: open no other port there."},
}


def on_server(ctx: Mapping[str, Any]) -> bool:
    """Le bot est-il sur un serveur ? (état du panneau)"""
    return bool((ctx.get("status") or {}).get("server"))


def machine(ctx: Mapping[str, Any], lang: str) -> str:
    """« le PC » ou « le serveur » : là où se tapent les commandes."""
    return SAID[lang]["server" if on_server(ctx) else "pc"]


def said(name: str, lang: str, **values: Any) -> str:
    """Un des textes ci-dessus, complété."""
    return SAID[lang][name].format(**{"bot": BOT, "guide": GUIDE, "least": LEAST, **values})


def server_text(ctx: Mapping[str, Any], lang: str) -> str:
    """« Comment héberger le bot sur un serveur ? » ; s'il y est déjà, comment
    l'ouvrir et le tenir à jour."""
    if not on_server(ctx):
        return said("move", lang)
    url = (ctx.get("status") or {}).get("public_url")
    return said("there", lang, door=said("open", lang, url=url) if url else said("shut", lang))


def phone_text(ctx: Mapping[str, Any], lang: str) -> str:
    """Ouvrir le panneau d'un serveur depuis un téléphone."""
    url = (ctx.get("status") or {}).get("public_url")
    return said("phone", lang, url=url) if url else said("phone_shut", lang)
