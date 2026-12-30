"""
Le programme d'études du bot (docs/ECOLE.md) : huit matières au même titre, trois
niveaux. L'ordre dans lequel il les étudie : cursus.py.

    # une matière
    ## un niveau
    sujet en français | en anglais | page française | page anglaise

Les deux dernières colonnes disent où Wikipédia range le sujet quand ce n'est
pas sous son nom : « = » sous son nom ; « ~Ordre de bourse » dans une page plus
large, dont seules comptent les phrases qui le nomment ; « - » nulle part dans
cette langue (le sujet s'étudie alors dans l'autre, et dans les autres sources).
Titres vérifiés un à un le 25/12/2026, et le 30/12/2026 pour les outils des
plateformes de trading (docs/TRADINGVIEW.md).
"""

from __future__ import annotations

from typing import List, NamedTuple, Tuple

NONE, WIDER = "-", "~"                       # aucune page dans cette langue ; une page plus large que le sujet

TABLE = """
# Trading
## Licence
Ordre stop | Stop-loss order | ~Ordre de bourse | ~Order (exchange)
Carnet d'ordres | Order book
Fourchette de prix | Bid–ask spread | Bid et ask
Liquidité de marché | Market liquidity | Liquidité du marché
Glissement (finance) | Slippage (finance) | -
Analyse technique | Technical analysis
Moyenne mobile | Moving average
Chandeliers japonais | Candlestick chart
Support et résistance | Support and resistance | -
Relative strength index | Relative strength index
MACD | MACD
Bandes de Bollinger | Bollinger Bands
Effet de levier | Leverage (finance)
Ordre de bourse | Stock market order | = | Order (exchange)
Day trading | Day trading | Spéculation sur séance
Swing trading | Swing trading
Stratégie de trading | Trading strategy | -
Trading simulé | Stock market simulator | -
Volume (finances) | Volume (finance)
Calendrier économique | Economic calendar | -
Figures chartistes | Chart pattern
Tête et épaules | Head and shoulders (chart pattern)
Double sommet et double creux | Double top and double bottom | -
Drapeau et fanion (finance) | Flag and pennant patterns | -
Tasse avec anse | Cup and handle | -
Figures en chandeliers | Candlestick pattern | -
Ligne de tendance (analyse technique) | Trend line (technical analysis) | -
Cassure | Breakout (technical analysis) | -
Point pivot | Pivot point (technical analysis) | -
Retracement de Fibonacci | Fibonacci retracement | -
Graphique OHLC | Open-high-low-close chart | -
Heikin Ashi | Heikin-Ashi chart
Graphique Renko | Renko chart
Graphique Kagi | Kagi chart
Points et figures | Point and figure chart | -
## Master
Suivi de tendance | Trend following | -
Momentum (finance) | Momentum investing | -
Retour à la moyenne (finance) | Mean reversion (finance) | -
Volatilité (finance) | Volatility (finance)
Average true range | Average true range | -
Critère de Kelly | Kelly criterion
Perte maximale (finance) | Maximum drawdown | - | Drawdown (economics)
Ratio de Sharpe | Sharpe ratio
Ratio de Sortino | Sortino ratio
Vente à découvert | Short selling | = | Short (finance)
Teneur de marché | Market maker | Animateur de marché
Coût de transaction | Transaction cost
Arbitrage | Arbitrage | Arbitrage (finance)
Stop suiveur | Trailing stop | ~Ordre de bourse | ~Order (exchange)
Tendance de marché | Market trend | Tendance (économie)
Théorie de Dow | Dow theory
Théorie des vagues d'Elliott | Elliott wave principle
Indicateur technique | Technical indicator | -
Stochastique (analyse technique) | Stochastic oscillator
Ichimoku kinkō hyō | Ichimoku Kinkō Hyō
SAR parabolique | Parabolic SAR | -
Directional Movement Index | Average directional movement index
On-balance volume | On-balance volume | -
Commodity channel index | Commodity channel index | -
Money flow index | Money flow index | -
Williams %R | Williams %R
Prix moyen pondéré par les volumes | Volume-weighted average price | Prix moyen pondéré en fonction du volume
Canal de Donchian | Donchian channel | -
Canal de Keltner | Keltner channel | -
Profil de marché | Market profile | -
Intérêt ouvert | Open interest | -
Volatilité implicite | Implied volatility | -
Saisonnalité | Seasonality | -
Ratio rendement-risque | Risk return ratio | -
Ratio de Calmar | Calmar ratio | -
Copy trading | Copy trading
Plateforme électronique de trading | Electronic trading platform
## Doctorat
Trading algorithmique | Algorithmic trading
Trading à haute fréquence | High-frequency trading | Transactions à haute fréquence
Arbitrage statistique | Statistical arbitrage
Trading de paires | Pairs trade | -
Cointégration | Cointegration | Modèle de cointégration
Microstructure des marchés | Market microstructure | Microstructure de marché
Impact de marché | Market impact | -
Dragage de données | Data dredging | Data dredging
Surapprentissage | Overfitting
Validation croisée | Cross-validation (statistics) | = | Cross-validation
Test sur données historiques | Backtesting | Backtesting
Manipulation de marché | Market manipulation | Manipulation boursière
Futures gérés | Managed futures | Managed Futures | Managed futures account
Biais du survivant | Survivorship bias | Biais des survivants
Trading de flux d'ordres | Order flow trading
Dark pool | Dark pool
Pas de cotation | Tick size | -
Prix moyen pondéré dans le temps | Time-weighted average price | -
Accès direct au marché | Direct market access | Direct market access
Risque de ruine | Risk of ruin
Optimisation glissante | Walk forward optimization | -
Comparaisons multiples | Multiple comparisons problem | -
Taux de fausses découvertes | False discovery rate | -
Bootstrap (statistiques) | Bootstrapping (statistics)
Apprentissage par renforcement | Reinforcement learning
Apprentissage ensembliste | Ensemble learning
Forêt d'arbres décisionnels | Random forest
# Finance
## Licence
Marché financier | Financial market
Taux d'intérêt | Interest rate
Intérêts composés | Compound interest
Valeur temps de l'argent | Time value of money
Valeur actuelle nette | Net present value
Diversification (finance) | Diversification (finance)
Gestion du risque | Risk management | Gestion des risques
Inflation | Inflation
Banque centrale | Central bank
Politique monétaire | Monetary policy
Fonds négocié en bourse | Exchange-traded fund
Bilan comptable | Balance sheet | État de la situation financière
## Master
Théorie moderne du portefeuille | Modern portfolio theory
Modèle d'évaluation des actifs financiers | Capital asset pricing model
Frontière efficiente | Efficient frontier | ~Théorie moderne du portefeuille
Hypothèse d'efficience du marché | Efficient-market hypothesis | Hypothèse des marchés financiers efficients
Valeur à risque | Value at risk | Value at risk
Expected shortfall | Expected shortfall | -
Contrat à terme | Futures contract
Option (finance) | Option (finance) | Option
Modèle de Black-Scholes | Black–Scholes model | Modèle Black-Scholes
Lettres grecques (finance) | Greeks (finance) | Lettres grecques en mathématiques financières
Cycle économique | Business cycle
Finance comportementale | Behavioral finance | = | Behavioural finance
Bulle spéculative | Economic bubble | Bulle (économie)
Parité des risques | Risk parity | -
Produit intérieur brut | Gross domestic product
## Doctorat
Théorie des perspectives | Prospect theory
Marche aléatoire (finance) | Random walk hypothesis | -
Modèle à trois facteurs de Fama et French | Fama–French three-factor model | Modèle Fama-French à trois facteurs
Modèle de Black-Litterman | Black–Litterman model
Modèle ARCH | ARCH model | Modèles ARCH | Autoregressive conditional heteroskedasticity
Série temporelle | Time series
Méthode de Monte-Carlo | Monte Carlo method | = | Monte Carlo methods in finance
Changement de régime | Regime switching | - | Markov switching multifractal
Finance quantitative | Quantitative analysis (finance) | Analyse quantitative (économie)
Lemme d'Itô | Itô's lemma | Lemme d'Itō
Théorie des valeurs extrêmes | Extreme value theory
Copule (mathématiques) | Copula (statistics)
Risque systémique | Systemic risk | Risque financier systémique
Délit d'initié | Insider trading
Autorité des marchés financiers | Financial regulator | Autorité des marchés financiers (France) | Securities commission
Accords de Bâle | Basel Accords | = | ~Basel Framework
# Cryptos
## Licence
Cryptomonnaie | Cryptocurrency
Bitcoin | Bitcoin
Ethereum | Ethereum
Blockchain | Blockchain
Cryptomonnaie stable | Stablecoin
Plateforme d'échange de cryptomonnaies | Cryptocurrency exchange
Portefeuille de cryptomonnaie | Crypto wallet | Portefeuille de crypto-monnaie | Cryptocurrency wallet
Altcoin | Altcoin | ~Cryptomonnaie | ~Cryptocurrency
Jeton non fongible | Non-fungible token | NFT
Binance | Binance
Tether | Tether (cryptocurrency)
## Master
Preuve de travail | Proof of work
Preuve d'enjeu | Proof of stake
Contrat intelligent | Smart contract
Finance décentralisée | Decentralized finance
Contrat à terme perpétuel | Perpetual futures | -
Protocole Bitcoin | Bitcoin protocol | Réseau Bitcoin
Organisation autonome décentralisée | Decentralized autonomous organization
Monnaie numérique de banque centrale | Central bank digital currency
Solana | Solana (blockchain platform) | Solana (blockchain)
Ripple | XRP Ledger | Ripple (protocole de paiement)
Fourche (blockchain) | Fork (blockchain) | Fork (blockchain)
## Doctorat
Problème des généraux byzantins | Byzantine fault
Arbre de Merkle | Merkle tree
Double dépense | Double-spending
Preuve à divulgation nulle de connaissance | Zero-knowledge proof
Lightning Network | Lightning Network | Lightning (réseau)
Teneur de marché automatisé | Automated market maker | ~Finance décentralisée | ~Decentralized finance
Valeur extractible maximale | Maximal extractable value | - | -
Bulle des cryptomonnaies | Cryptocurrency bubble | Bulles des crypto-monnaies
Règlement MiCA | Markets in Crypto-Assets | -
Cryptographie sur les courbes elliptiques | Elliptic-curve cryptography
Terra (blockchain) | Terra (blockchain) | -
FTX | FTX | FTX (entreprise)
# Devises
## Licence
Marché des changes | Forex market | Forex | Foreign exchange market
Taux de change | Exchange rate
Paire de devises | Currency pair
Pip (forex) | Percentage in point | Percentage in point
Dollar américain | United States dollar
Euro | Euro
Yen | Japanese yen
Livre sterling | Pound sterling
Franc suisse | Swiss franc
Franc CFA | CFA franc
Yuan | Renminbi
## Master
Parité de pouvoir d'achat | Purchasing power parity
Parité des taux d'intérêt | Interest rate parity
Carry trade | Carry trade | = | Carry (investment)
Swap de change | Foreign exchange swap
Réserves de change | Foreign exchange reserves
Régime de change | Exchange rate regime
Caisse d'émission | Currency board
Dévaluation | Devaluation
Union monétaire | Currency union | Zone monétaire
Indice dollar | U.S. Dollar Index | -
Taux de change à terme | Forward exchange rate | Taux de change anticipé
## Doctorat
Triangle d'incompatibilité | Impossible trinity
Zone monétaire optimale | Optimum currency area
Modèle de Mundell-Fleming | Mundell–Fleming model
Surréaction du taux de change | Overshooting model | Modèle de surréaction des taux de change
Balance des paiements | Balance of payments
Étalon-or | Gold standard
Accords de Bretton Woods | Bretton Woods system
Attaque spéculative | Speculative attack | -
Crise monétaire | Currency crisis
Effet Balassa-Samuelson | Balassa–Samuelson effect
Option de change | Foreign exchange option | -
# Matières premières
## Licence
Matières premières | Commodity market | Matière première
Or | Gold | Or d'investissement | Gold as an investment
Argent (métal) | Silver | Argent d'investissement | Silver as an investment
Pétrole | Oil | Marché pétrolier | Price of oil
Brent (pétrole) | Brent Crude | Brent (type de pétrole)
West Texas Intermediate | West Texas Intermediate
Gaz naturel | Natural gas | = | Natural gas prices
Cuivre | Copper
Blé | Wheat
Maïs | Corn | = | Maize
Café | Coffee
Cacao | Cocoa | = | Cocoa bean
Coton | Cotton
Platine | Platinum | = | Platinum as an investment
## Master
Contango | Contango
Déport (finance) | Backwardation | - | Backwardation
Organisation des pays exportateurs de pétrole | OPEC
Rapport Commitments of Traders | Commitments of Traders | -
El Niño | El Niño–Southern Oscillation
London Metal Exchange | London Metal Exchange
Chicago Mercantile Exchange | Chicago Mercantile Exchange
New York Mercantile Exchange | New York Mercantile Exchange
Rendement de convenance | Convenience yield | -
Réserve stratégique de pétrole | Strategic petroleum reserve | = | Global strategic petroleum reserves
Terres rares | Rare-earth element | Terre rare
## Doctorat
Super-cycle des matières premières | Commodity supercycle | - | 2000s commodities boom
Malédiction des ressources naturelles | Resource curse
Maladie hollandaise | Dutch disease
Pic pétrolier | Peak oil
Choc pétrolier | Oil shock | = | ~1970s energy crisis
Règle de Hotelling | Hotelling's rule | Rente d'Hotelling
Marge de craquage | Crack spread | -
Fixing de l'or | Gold fixing | -
Indice de matières premières | Commodity price index | -
# Indices
## Licence
Indice boursier | Stock market index
S&P 500 | S&P 500
Dow Jones Industrial Average | Dow Jones Industrial Average
NASDAQ-100 | Nasdaq-100
CAC 40 | CAC 40
DAX | DAX
FTSE 100 | FTSE 100 Index
Nikkei 225 | Nikkei 225
Euro Stoxx 50 | Euro Stoxx 50 | = | EURO STOXX 50
MSCI World | MSCI World
Hang Seng (indice) | Hang Seng Index | Hang Seng Index
## Master
Fonds indiciel | Index fund
Gestion passive | Passive management
Capitalisation flottante | Public float | Flottant (finance)
Pondération par la capitalisation | Capitalization-weighted index | -
Indice pondéré par les prix | Price-weighted index | -
Indice de volatilité | VIX | VIX (finance)
Contrat à terme sur indice | Stock market index future | -
Coefficient bêta | Beta (finance)
Ligne avances-déclins | Advance–decline line | -
Alpha (finance) | Alpha (finance)
Marchés émergents | Emerging market | Pays émergent
## Doctorat
Smart beta | Smart beta | -
Krach d'octobre 1987 | Black Monday (1987)
Flash Crash de 2010 | 2010 flash crash
Coupe-circuit (bourse) | Stock market circuit breaker | Coupe-circuits | Trading curb
Énigme de la prime de risque | Equity premium puzzle | -
Ratio de Shiller | CAPE ratio | CAPE (finance) | Cyclically adjusted price-to-earnings ratio
Anomalie de marché | Market anomaly
Effet janvier | January effect | -
Krach de 1929 | Wall Street crash of 1929
# Actions
## Licence
Action (finance) | Stock
Dividende | Dividend
Capitalisation boursière | Market capitalization
Introduction en bourse | Initial public offering
Bourse (économie) | Stock exchange
Bourse régionale des valeurs mobilières | Bourse Régionale des Valeurs Mobilières | = | BRVM
Bénéfice par action | Earnings per share
Price earning ratio | Price–earnings ratio | Price-earnings ratio
Division d'actions | Stock split | Fractionnement d'actions
Rachat d'actions | Share repurchase | Rachat d'actions par l'entreprise
Courtier | Stockbroker | -
Séances prolongées | Extended-hours trading | -
## Master
Analyse financière | Fundamental analysis
Investissement dans la valeur | Value investing | ~Action dépréciée
Investissement de croissance | Growth investing | -
Flux de trésorerie disponible | Free cash flow
Actualisation des flux de trésorerie | Discounted cash flow | Méthode des flux de trésorerie actualisés (Discounted Cash Flow)
EBITDA | EBITDA | Bénéfice avant intérêts, impôts, dépréciation et amortissement | Earnings before interest, taxes, depreciation and amortization
Rentabilité des capitaux propres | Return on equity
Coût moyen pondéré du capital | Weighted average cost of capital
Fusion-acquisition | Mergers and acquisitions
Gouvernance d'entreprise | Corporate governance | Gouvernement d'entreprise
Rendement du dividende | Dividend yield | -
Rotation sectorielle | Sector rotation | -
## Doctorat
Théorème de Modigliani-Miller | Modigliani–Miller theorem
Modèle de Gordon et Shapiro | Gordon growth model | - | Dividend discount model
Étude d'événement | Event study
Dérive post-annonce | Post–earnings-announcement drift | -
Anomalie de faible volatilité | Low-volatility anomaly | -
Asymétrie d'information | Information asymmetry
Théorie de l'agence | Agency theory | = | Principal–agent problem
Théorie du signal | Signalling (economics) | Signal (économie)
Effet de taille | Size premium | -
Compression des vendeurs à découvert | Short squeeze | Liquidation forcée des positions courtes
# Obligations
## Licence
Obligation (finance) | Bond (finance)
Coupon (finance) | Coupon (finance)
Taux de rendement actuariel | Yield to maturity | Taux actuariel
Emprunt d'État | Government bond
Bon du Trésor américain | US Treasury bond | Treasury Bond | United States Treasury security
Obligation d'entreprise | Corporate bond
Notation financière | Credit rating
Dette publique | Government debt
Obligation zéro coupon | Zero-coupon bond | Obligation zéro-coupon
Courbe des taux | Yield curve
Marché obligataire | Bond market
## Master
Duration | Bond duration | = | Duration (finance)
Convexité (finance) | Bond convexity
Risque de crédit | Credit risk
Écart de crédit | Credit spread | Spread de crédit | Yield spread
Obligation à haut rendement | High-yield bond | Junk bond | High-yield debt
Obligation convertible | Convertible bond
Obligation indexée sur l'inflation | Inflation-indexed bond | -
Titrisation | Securitization
Assouplissement quantitatif | Quantitative easing
Pension livrée | Repurchase agreement | Repo (finance)
Risque de taux | Interest rate risk
Swap de taux d'intérêt | Interest rate swap
Couverture de défaillance | Credit default swap | Credit default swap
## Doctorat
Modèle de Vasicek | Vasicek model | -
Modèle de Cox-Ingersoll-Ross | Cox–Ingersoll–Ross model | Modèle Cox-Ingersoll-Ross
Modèle de Heath-Jarrow-Morton | Heath–Jarrow–Morton framework | -
Modèle de Hull et White | Hull–White model | -
Modèle de Merton | Merton model | -
Défaut souverain | Sovereign default
Titre adossé à des créances hypothécaires | Mortgage-backed security
Collateralized debt obligation | Collateralized debt obligation | Collateralized debt obligations
Théorie des anticipations (taux) | Expectations hypothesis | -
Obligation verte | Green bond | Obligation climat
Sukuk | Sukuk
"""


class Subject(NamedTuple):
    """Un sujet du programme. `pages` : ses titres vérifiés chez Wikipédia, en
    français et en anglais (`WIDER` devant une page plus large ; `NONE` :
    aucune page)."""
    matter: str
    level: str
    fr: str
    en: str
    pages: Tuple[str, str]


def _read(table: str) -> Tuple[Subject, ...]:
    out: List[Subject] = []
    matter = level = ""
    for line in filter(None, (x.strip() for x in table.splitlines())):
        if line.startswith("## "):
            level = line[3:]
        elif line.startswith("# "):
            matter = line[2:]
        else:
            fr, en, *pages = (x.strip() for x in line.split("|"))
            pages += ["=", "="]
            out.append(Subject(matter, level, fr, en, (fr if pages[0] == "=" else pages[0], en if pages[1] == "=" else pages[1])))
    return tuple(out)


def with_subject(source: str, matter: str, level: str, fr: str, en: str, pages: Tuple[str, str]) -> str:
    """Le texte de ce fichier (`source`), un sujet de plus à la fin de son
    niveau. C'est ainsi qu'une notion découverte par le bot entre au programme,
    une fois que vous l'avez validée dans le Conseiller."""
    line = " | ".join([fr, en, *("=" if page == own else page or NONE for own, page in zip((fr, en), pages))])
    if any(c in line for c in '\n"\\#') or not fr.strip() or not en.strip() or line.count("|") != 3:
        raise ValueError(f"nom de sujet impossible à écrire dans le programme : {fr!r}")
    lines = source.split("\n")
    try:
        start = lines.index(f"## {level}", lines.index(f"# {matter}"))
    except ValueError:
        raise ValueError(f"matière ou niveau absent du programme : {matter}, {level}") from None
    if any(x.split("|")[0].strip().lower() == fr.lower() for x in lines):
        raise ValueError(f"« {fr} » est déjà au programme")
    end = next(k for k in range(start + 1, len(lines)) if lines[k].startswith(("#", '"""')))
    return "\n".join([*lines[:end], line, *lines[end:]])


SUBJECTS = _read(TABLE)
MATTERS: Tuple[str, ...] = tuple(dict.fromkeys(s.matter for s in SUBJECTS))
LEVELS: Tuple[str, ...] = tuple(dict.fromkeys(s.level for s in SUBJECTS))
