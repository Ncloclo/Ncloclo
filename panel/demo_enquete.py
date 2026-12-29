"""L'enquête de la démonstration (docs/RACHELLE.md) : rien n'est lu. Des
textes écrits pour elle, sans adresse ni auteur, montrent comment une réponse
se construit : plusieurs sources par question, leurs numéros, leurs limites.
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from trendguard.enquete import Dossier, Theme, inquire, piece

# Par sujet (son nom anglais) : (nature de la source, agent, titre, texte), en français puis en anglais.
Page = Tuple[str, str, str, str]
PAGES: Dict[str, Tuple[Tuple[Page, ...], Tuple[Page, ...]]] = {
    "Relative strength index": ((
        ("wikipedia", "encyclopedie", "Démonstration : article d'encyclopédie sur le RSI",
         "Le Relative Strength Index, ou RSI, est un indicateur de marché qui compare la force des hausses et des baisses récentes du cours.\n"
         "== Calcul ==\n"
         "Le RSI se calcule à partir de la moyenne des hausses et de la moyenne des baisses des quatorze dernières séances.\n"
         "Le résultat est ramené sur une échelle de 0 à 100 : plus les hausses dominent, plus le RSI monte.\n"
         "== Utilisation ==\n"
         "Le RSI est utilisé pour repérer un marché suracheté au-dessus de 70, ou survendu en dessous de 30.\n"
         "== Limites ==\n"
         "Dans une forte tendance, le RSI peut rester suracheté pendant des semaines : le vendre trop tôt fait perdre de l'argent."),
        ("arxiv", "recherche", "Démonstration : étude sur le RSI",
         "Cette étude montre que les seuils du RSI ne suffisent pas, seuls, à battre l'achat simple une fois les frais du marché comptés.\n"
         "Les résultats montrent que le RSI aide surtout quand il est associé à un filtre de tendance du marché."),
        ("forum", "forums", "Démonstration : discussion entre traders sur le RSI",
         "En pratique, mon expérience du RSI est qu'il sert à patienter, pas à décider seul d'un achat.\n"
         "Les traders prudents utilisent le RSI avec la tendance du marché et un ordre stop pour limiter leur risque.")), (
        ("wikipedia", "encyclopedie", "Demo: encyclopedia article on the RSI",
         "The Relative Strength Index, or RSI, is a market indicator that compares the strength of recent price rises and falls.\n"
         "== Calculation ==\n"
         "The RSI is calculated from the average of the rises and the average of the falls over the last fourteen sessions.\n"
         "The result is scaled from 0 to 100: the more the rises dominate, the higher the RSI goes.\n"
         "== Use ==\n"
         "The RSI is used to spot an overbought market above 70, or an oversold market below 30.\n"
         "== Limitations ==\n"
         "In a strong trend the RSI can stay overbought for weeks: selling too early is a risk and loses money."),
        ("arxiv", "recherche", "Demo: study of the RSI",
         "This study finds that RSI thresholds alone do not outperform simply buying once market fees are counted.\n"
         "The results show that the RSI helps mostly when it is combined with a market trend filter."),
        ("forum", "forums", "Demo: discussion between traders about the RSI",
         "In practice, my experience with the RSI is that it helps you wait, not decide on a purchase alone.\n"
         "Careful traders use the RSI with the market trend and a stop order to limit their risk."))),
}


def dossiers(themes: Sequence[Theme], speak: str = "fr") -> List[Dossier]:
    """Les enquêtes simulées d'une question : une par thème, vide quand la
    démonstration n'a rien écrit sur lui."""
    out = []
    for theme in themes:
        pages = PAGES.get(theme.en, ((), ()))[1 if speak == "en" else 0]
        out.append(inquire(theme, [piece(kind, agent, title, text, own=kind == "wikipedia") for kind, agent, title, text in pages], speak))
    return out
