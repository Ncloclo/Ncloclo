"""
Les mots d'une question en anglais (docs/RECHERCHE_APPROFONDIE.md) : la plupart
des forums et des travaux de recherche s'écrivent dans cette langue. Les noms
des sujets viennent du programme d'études (cursus.py) ; ici, les autres mots :
« achètent », « hausse », « impôts », « débutant »…

Une table, sans IA ni réseau : la réponse est immédiate et toujours la même. Un
mot absent est laissé de côté, jamais deviné.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from .texte import plain

# L'anglais, puis les formes françaises, sans accents ni pluriel en « s ».
TABLE = """
buy: acheter achat achete achetent acheteur
sell: vendre vente vend vendent vendeur
invest: investir investit investissement placer placement placent
investor: investisseur epargnant
rise: monter monte montent hausse augmenter augmente augmentent augmentation grimper grimpe progresser
fall: baisser baisse baissent chute chuter chutent recul reculer recule diminuer diminue effondrer effondrement
profit: gagner gagne gagnent gain rentable rentabilite benefice profit
loss: perdre perd perdent perte
losing: perdant perdante
winning: gagnant gagnante
influence: influencer influence influencent influent
effect: effet impact impacter affecter affecte consequence
relationship: lien relation rapport
correlation: correlation correle correlee
difference: difference distinguer
compare: comparer comparaison compare versus
best: meilleur meilleure mieux
worst: pire
choose: choisir choisit choix
beginner: debutant debuter debute commencer commence
become: devenir
professional: professionnel
strategy: strategie
method: methode
technique: technique
rule: regle
signal: signal signaux
entry: entree entrer
exit: sortie sortir
reversal: retournement
range: lateral laterale
long term: terme
timing: moment
night: nuit
weekend: weekend
summer: ete
winter: hiver
season: saison saisonnalite saisonnier
year: an annee
month: mois
day: jour journee
hour: heure
price: prix cours cout tarif
expensive: cher chere eleve elevee
discount: decote
value: valeur valorisation
market: marche
stock market: bourse boursier
exchange: plateforme echange
broker: courtier
fees: frais commission
tax: impot fiscalite taxe imposition imposer
law: loi legal legale legislation
regulation: reglementation regulation reglement regulateur
ban: interdire interdiction interdit interdite
scam: arnaque escroquerie fraude arnaqueur
security: securite
hack: piratage pirater pirate
risk: risque risquer dangereux danger
safe: refuge
protect: proteger protege protection
hedge: couvrir couverture
diversify: diversifier diversification
portfolio: portefeuille allocation repartir repartition
capital: capital
money: argent
savings: epargne epargner
loan: pret emprunt emprunter credit
debt: dette endettement
bank: banque
central bank: bce fed
government: etat gouvernement
interest rate: taux
growth: croissance
recession: recession
crisis: crise
crash: krach
bubble: bulle
war: guerre conflit
election: election
unemployment: chomage
salary: salaire
wealth: richesse riche fortune
poor: pauvre
demand: demande
supply: offre
production: production produire producteur
harvest: recolte
weather: meteo climat pluie secheresse
inventory: stock
reserves: reserve
import: importation importer
export: exportation exporter
country: pays
world: monde mondial mondiale
africa: afrique africain africaine
west africa: uemoa
ivory coast: ivoire ivoirien ivoirienne
china: chine chinois chinoise
japan: japon japonais japonaise
united states: usa americain americaine
europe: europe europeen europeenne
france: france francais francaise
company: entreprise societe
shareholder: actionnaire
earnings: resultat
revenue: revenu chiffre
management: gestion gerer
size: taille dimensionner
calculate: calculer calcul calcule
formula: formule
measure: mesurer mesure
indicator: indicateur
oscillator: oscillateur
average: moyenne
chart: graphique
candle: bougie
pattern: figure motif
resistance: resistance
support: support
volume: volume
volatility: volatilite volatil volatile
liquidity: liquidite liquide
trend: tendance
bullish: haussier haussiere
bearish: baissier baissiere
overbought: surachat surachete
oversold: survente survendu
divergence: divergence
filter: filtre filtrer
combine: combiner combinaison associer
improve: ameliorer amelioration optimiser
test: tester test
backtest: backtester
result: resultats
performance: performance rendement
history: historique histoire
future: avenir futur
prediction: prevoir prevision predire prediction
psychology: psychologie emotion peur
discipline: discipline patience
mistake: erreur
leverage: levier
margin: marge
position: position
order: ordre
robot: robot automatique automatiser
mining: minage miner mineur
wallet: wallet
token: jeton
stake: staker
decentralized: decentralise decentralisee
energy: energie electricite
gold: once
oil: baril
currency: monnaie devise
exchange rate: change
dollar: dollar
food: alimentaire nourriture
real estate: immobilier
insurance: assurance
pension: retraite
book: livre
course: formation
example: exemple
limit: limite
advantage: avantage
drawback: inconvenient defaut
cause: cause raison
why: pourquoi
crypto: crypto cryptomonnaie cryptoactif
stock: action titre
bond: obligation
index: indice
trading: trading trade trader negocier
forex: forex
bitcoin: bitcoin btc
ethereum: ethereum eth
""".strip()

WORDS: Dict[str, str] = {w: en for line in TABLE.split("\n") for en, forms in [line.split(": ")] for w in forms.split()}
# Deux mots qui, ensemble, en disent un autre ; les petits mots entre eux ne comptent pas (« taille d'une position »).
PAIRS: Dict[Tuple[str, str], str] = {
    ("taille", "position"): "position sizing", ("cote", "ivoire"): "ivory coast", ("taux", "interet"): "interest rate",
    ("gestion", "argent"): "money management", ("analyse", "technique"): "technical analysis", ("carnet", "ordre"): "order book",
    ("analyse", "fondamentale"): "fundamental analysis", ("prise", "benefice"): "take profit", ("pouvoir", "achat"): "purchasing power",
    ("banque", "centrale"): "central bank", ("matiere", "premiere"): "commodities", ("long", "terme"): "long term",
    ("court", "terme"): "short term", ("faux", "signal"): "false signal", ("faux", "signaux"): "false signals",
}
LITTLE = frozenset("le la les l un une des du de d au aux a en et ou dans sur pour par avec sans ce cet cette ces son sa ses mon ma mes "
                   "votre vos notre nos leur leurs il elle on ils elles je tu nous vous est sont etre avoir ont ai que qui quoi quel "
                   "quelle quels quelles comment quand si ne pas plus moins tres c s n j m t y se me te".split())
MOST = 4                       # mots traduits d'une question, au plus : au-delà, les moteurs ne trouvent plus rien


def _one(w: str) -> str:
    return WORDS.get(w) or WORDS.get(w.rstrip("s")) or WORDS.get(w.rstrip("x")) or ""


def sentence(text: str) -> Tuple[List[str], List[str]]:
    """Les mots d'un texte français : en anglais, ceux que la table connaît,
    dans l'ordre et sans répétition ; tels quels, ceux qu'elle ne connaît pas
    (les petits mots n'en sont pas)."""
    said: List[str] = []
    unknown: List[str] = []
    left = [w for w in plain(text).split() if w not in LITTLE]
    while left:
        pair = PAIRS.get((left[0].rstrip("s"), left[1].rstrip("s"))) if len(left) > 1 else None
        found = pair or _one(left[0])
        if found and found not in said:
            said.append(found)
        elif not found:
            unknown.append(left[0])
        left = left[2 if pair else 1:]
    return said, unknown


def english(text: str, most: int = MOST) -> List[str]:
    """Les mots connus d'un texte français, en anglais ; [] quand la table n'en
    connaît aucun."""
    return sentence(text)[0][:most]
