"""
Où vérifier une raison (docs/MECANISMES.md) : pour un lien de
mecanismes_liens.py, la phrase d'une source sûre qui le dit. Des données,
relevées à la main dans ces pages le 30/12/2026.

    Proof    une phrase : sa page, sa traduction, et telle qu'elle est écrite,
             en anglais
    PROOFS   (cause, effet) → sa phrase

Le bot cite ces phrases sans rien lire sur le web. Une raison dont aucune page
sûre ne parle assez clairement n'en a pas : la réponse le dit, plutôt que d'en
citer une qui n'en dit rien.
"""

from __future__ import annotations

from typing import Dict, NamedTuple, Tuple

from .mecanismes_liens import Said
from .wikipedia import url as address


class Proof(NamedTuple):
    """Une phrase d'une source sûre, et sa page."""
    title: str
    url: str
    said: Said                             # traduite en français, puis telle qu'elle est écrite


def _wiki(page: str, said: Said) -> Proof:
    return Proof(f"Wikipédia (en) : {page}", address("en", page), said)


_READ: Tuple[Tuple[Tuple[Tuple[str, str], ...], Proof], ...] = (
    ((("taux", "or"),), Proof("Federal Reserve Bank of Chicago : What Drives Gold Prices?", "https://www.chicagofed.org/publications/chicago-fed-letter/2021/464", (
        "Toutes choses égales par ailleurs, une hausse attendue des taux réels devrait faire baisser le prix de l'or.",
        "A rise in expected real rates, all else being equal, should drive down the price of gold."))),
    ((("dollar", "or"), ("banques_centrales", "or")), _wiki("Gold as an investment", (
        "Selon le CME Group, la faiblesse du dollar, la hausse des taux américains, une inflation tenace, la forte demande des banques centrales et "
        "les risques géopolitiques soutiennent cette hausse.",
        "According to CME Group, the weakening US dollar, rising US treasury yields, stubborn inflation, robust central bank demand and "
        "geopolitical risks help underpin the appreciation."))),
    ((("inflation", "or"),), _wiki("Gold as an investment", (
        "L'or, comme d'autres métaux précieux tels que le platine et l'argent, peut servir de protection contre l'inflation ou la dévaluation d'une "
        "monnaie.",
        "Gold, similar to other precious metals such as platinum and silver, may be used as a hedge against inflation or currency devaluation."))),
    ((("peur", "or"),), _wiki("Gold as an investment", (
        "Le prix de l'or a bondi à un sommet de près de deux mois en juin 2025, poussé par les tensions entre Israël et l'Iran, qui ont amené les "
        "investisseurs à se réfugier dans des valeurs sûres comme l'or et le platine.",
        "Gold prices surged to a near two-month high in June 2025, driven by heightened geopolitical tensions between Israel and Iran, prompting "
        "investors to seek refuge in safe-haven assets like gold and platinum."))),
    ((("or", "argent"),), _wiki("Silver as an investment", (
        "Une étude de 1981, de Michael E. Solt et Paul J. Swanson, a relevé une corrélation de 0,83 entre les variations du prix de l'or et celles "
        "du prix de l'argent.",
        "A 1981 study by Michael E. Solt and Paul J. Swanson reported a sample correlation coefficient of 0.83 between gold and silver price "
        "changes."))),
    ((("croissance", "argent"),), _wiki("Silver as an investment", (
        "Le prix de l'argent dépend de la demande des investisseurs, de celle de l'industrie, de la production des mines et du recyclage.",
        "The price of silver is influenced by investment demand, industrial fabrication demand, mine supply, and recycling."))),
    ((("offre_petrole", "petrole"),), _wiki("Price of oil", (
        "Quand le prix du Brent a chuté en novembre 2018 à 58,71 $, plus de 30 % sous son sommet, la plus forte baisse en 30 jours depuis 2008, "
        "l'une des causes était la hausse de la production en Russie, dans certains pays de l'OPEP et aux États-Unis, qui a aggravé la surabondance "
        "mondiale.",
        "When the price of Brent oil dropped rapidly in November 2018 to $58.71, more than 30% from its peak,—the biggest 30-day drop since "
        "2008—factors included increased oil production in Russia, some OPEC countries and the United States, which deepened global over supply."))),
    ((("guerre", "petrole"),), _wiki("Price of oil", (
        "En mars 2026, le prix du pétrole a dépassé 100 $ le baril pour la première fois depuis 2022, surtout à cause du début de la guerre d'Iran.",
        "In March 2026, international oil prices surpassed the $100 per barrel threshold for the first time since 2022, primarily driven by the "
        "outbreak of the 2026 Iran war."))),
    ((("croissance", "petrole"),), _wiki("Price of oil", (
        "La demande de pétrole dépend beaucoup de l'état de l'économie mondiale.",
        "The demand for oil is highly dependent on global macroeconomic conditions."))),
    ((("recession", "petrole"),), _wiki("Price of oil", (
        "Comme la demande de carburant baissait partout avec les confinements, et que le surplus de production saturait les stockages, le prix du "
        "brut américain à livrer en mai est devenu négatif le 20 avril 2020, une première depuis l'ouverture de ce marché en 1983.",
        "As the demand for fuel decreased globally with pandemic-related lockdowns preventing travel, and due to excessive demand for storage of "
        "the large surplus in production, the price for future delivery of US crude in May became negative on 20 April 2020, the first time to "
        "happen since the New York Mercantile Exchange began trading in 1983."))),
    ((("stocks_petrole", "petrole"),), _wiki("Price of oil", (
        "Le prix du pétrole a baissé en novembre 2018 pour plusieurs raisons, dont “la hausse de la production des pays pétroliers, l'essor du "
        "pétrole de schiste américain et le gonflement des stocks en Amérique du Nord”, selon MarketWatch.",
        "The price of oil dropped in November 2018 because of a number of factors, including \"rising petro-nations' oil production, the U.S. shale "
        "oil boom, and swelling North American oil inventories,\" according to Market Watch."))),
    ((("dollar", "petrole"),), _wiki("2000s energy crisis", (
        "Les commentateurs ont attribué ces hausses de prix à plusieurs causes, dont les tensions au Moyen-Orient, l'envolée de la demande "
        "chinoise, la baisse du dollar, des rapports annonçant le déclin des réserves, la crainte d'un pic pétrolier et la spéculation.",
        "Commentators attributed these price increases to multiple factors, including Middle East tension, soaring demand from China, the falling "
        "value of the U.S. dollar, reports showing a decline in petroleum reserves, worries over peak oil, and financial speculation."))),
    ((("froid", "gaz"),), _wiki("Natural gas prices", (
        "En hiver, le froid augmente la demande de gaz naturel pour chauffer les commerces et les logements.",
        "Cold temperatures in the winter increase the demand for space heating with natural gas in commercial and residential buildings."))),
    ((("petrole", "essence"),), _wiki("Gasoline and diesel usage and pricing", (
        "Le pétrole brut est ce qui pèse le plus sur les prix de l'essence et du gazole.",
        "Crude oil is the main factor affecting gasoline and diesel prices."))),
    ((("chine", "cuivre"),), _wiki("Copper", (
        "La Chine représente plus de la moitié de la demande.",
        "China accounts for over half the demand."))),
    ((("energie", "aluminium"),), _wiki("Aluminium", (
        "En 2021, les prix de métaux industriels comme l'aluminium se sont envolés près de leurs records, les pénuries d'énergie en Chine faisant "
        "grimper le coût de l'électricité.",
        "In 2021, prices for industrial metals such as aluminium have soared to near-record levels as energy shortages in China drive up costs for "
        "electricity."))),
    ((("secheresse", "cereales"),), _wiki("Food prices", (
        "Une sécheresse fait de l'eau douce une ressource rare, difficile à trouver pour produire de la nourriture, ce qui fait monter les prix "
        "alimentaires.",
        "A drought turns fresh water into a rare commodity making it hard to come by in food production, thus inflating food prices."))),
    ((("guerre", "cereales"),), _wiki("2022–2023 global food crises", (
        "En mai 2022, le blé coûtait en Tunisie plus de 430 $ la tonne, plus du double de 2021, à cause des ruptures d'approvisionnement dues à la "
        "pandémie de COVID-19 et à l'invasion de l'Ukraine par la Russie.",
        "By May 2022, wheat prices in Tunisia had risen to over $430 per tonne, more than double the cost from 2021 due to supply interruptions "
        "caused by the COVID-19 pandemic and Russia's invasion of Ukraine."))),
    ((("petrole", "cereales"),), _wiki("Food vs. fuel", (
        "Tous les prix alimentaires sont donc liés à ceux des huiles végétales et, par eux, à celui du pétrole brut.",
        "So all food prices are linked to vegetable oil prices and, in turn, to crude oil prices."))),
    ((("dollar", "matieres"),), Proof("Bank for International Settlements : Commodity prices and the US Dollar", "https://www.bis.org/publ/work1083.htm", (
        "Par le passé, quand les États-Unis importaient plus de matières premières qu'ils n'en vendaient, des matières premières plus chères "
        "allaient avec des termes de l'échange moins favorables et un dollar plus faible.",
        "In the past, when the United States was a net commodity importer, higher commodity prices corresponded to a lower US terms of trade and a "
        "weaker US dollar."))),
    ((("croissance", "matieres"),), _wiki("Commodity market", (
        "La forte croissance des pays émergents (comme le Brésil, la Russie, l'Inde et la Chine), à partir des années 1990, “a propulsé les marchés "
        "de matières premières dans un supercycle”.",
        "The robust growth of emerging market economies (EMEs, such as Brazil, Russia, India, and China), beginning in the 1990s, \"propelled "
        "commodity markets into a supercycle\"."))),
    ((("taux", "obligations"),), _wiki("Collapse of Silicon Valley Bank", (
        "La valeur de ces obligations à long terme a baissé quand les taux ont monté, pendant la poussée d'inflation de 2021 à 2023, et elles sont "
        "devenues moins attrayantes que les obligations émises plus récemment.",
        "These long-term bonds fell in current market value as interest rates rose during the 2021–2023 inflation surge and they became less "
        "attractive as investments relative to newer bond issues."))),
    ((("inflation", "obligations"), ("inflation", "taux")), _wiki("Collapse of Silicon Valley Bank", (
        "La valeur de ces obligations a nettement baissé en 2022 et au début de 2023, la Réserve fédérale relevant ses taux pour freiner une "
        "poussée d'inflation, ce qui a causé des pertes latentes sur le portefeuille.",
        "The market value of these bonds decreased significantly through 2022 and into 2023 as the Federal Reserve raised interest rates to curb an "
        "inflation surge, causing unrealized losses on the portfolio."))),
    ((("peur", "obligations"), ("peur", "actions")), _wiki("Flight-to-quality", (
        "La fuite vers la qualité, ou vers la sécurité, est un phénomène de marché : les investisseurs vendent ce qu'ils jugent plus risqué et "
        "achètent des placements plus sûrs, comme l'or et les obligations d'État.",
        "A flight-to-quality, or flight-to-safety, is a financial market phenomenon occurring when investors sell what they perceive to be "
        "higher-risk investments and purchase safer investments, such as gold and government bonds."))),
    ((("chomage", "taux"),), _wiki("Monetary policy", (
        "On dit souvent de la politique monétaire qu'elle est soit expansionniste (baisser les taux, ce qui stimule l'activité, donc l'emploi et "
        "l'inflation), soit restrictive (freiner l'activité, donc l'emploi et l'inflation).",
        "Monetary policy is often referred to as being either expansionary (lowering rates, stimulating economic activity and consequently "
        "employment and inflation) or contractionary (dampening economic activity, hence decreasing employment and inflation)."))),
    ((("recession", "taux"),), _wiki("Inverted yield curve", (
        "De ce point de vue, une courbe des taux inversée signifie que les investisseurs attendent des taux plus bas : par exemple, quand on "
        "prévoit une récession et que la Réserve fédérale baisse ses taux pour relancer l'économie et l'en sortir.",
        "In this view, an inverted yield curve implies that investors expect lower interest rates at some point in the future –for example, when "
        "the economy is expected to enter a recession and the Federal Reserve reduces interest rates to stimulate the economy and pull it out of "
        "recession."))),
    ((("courbe_inversee", "recession"),), _wiki("Inverted yield curve", (
        "On a souvent dit que la courbe des taux inversée est l'un des signes avant-coureurs de récession les plus fiables depuis la Seconde Guerre "
        "mondiale.",
        "It has often been said that the inverted yield curve has been one of the most reliable leading indicators for economic recession during "
        "the post–World War II era."))),
    ((("dette", "taux"),), _wiki("Government debt", (
        "L'accumulation de la dette publique peut faire monter les taux d'intérêt, ce qui peut évincer l'investissement privé, l'État et les "
        "entreprises se disputant des fonds limités.",
        "Government debt accumulation may lead to a rising interest rate, which can crowd out private investment as governments compete with "
        "private firms for limited investment funds."))),
    ((("achats_bc", "obligations"),), _wiki("Quantitative easing", (
        "Cela ferait monter le prix des obligations achetées, donc baisser leur rendement et les taux longs, et les entreprises se financeraient à "
        "moindre coût.",
        "This would have the effect of increasing the asset prices of the bonds purchased, thereby lowering yields and dampening longer term "
        "interest rates and making it cheaper for businesses to raise capital."))),
    ((("taux", "devise"), ("taux", "dollar")), _wiki("Exchange rate", (
        "En général, plus les taux d'intérêt d'un pays sont élevés, plus sa monnaie est demandée.",
        "In general, the higher a country's interest rates, the greater will be the demand for that currency."))),
    ((("inflation", "devise"),), _wiki("Exchange rate", (
        "Si deux pays ont de l'inflation, la monnaie de celui où elle est forte se déprécie face à celle de celui où elle est faible.",
        "If both countries have inflation, the currencies of countries with high inflation will depreciate against those with low inflation."))),
    ((("commerce", "devise"),), _wiki("Balance of trade", (
        "Selon Friedman, les déficits commerciaux n'ont pas forcément d'importance : de fortes exportations font monter la monnaie, ce qui réduit "
        "ces exportations, et l'inverse pour les importations ; ces déficits se résorbent donc d'eux-mêmes, sauf ceux dus à l'investissement.",
        "Friedman argued that trade deficits are not necessarily important, as high exports raise the value of the currency, reducing "
        "aforementioned exports, and vice versa for imports, thus naturally removing trade deficits not due to investment."))),
    ((("peur", "dollar"), ("peur", "yen")), _wiki("2008 financial crisis", (
        "Le dollar américain, le yen et le franc suisse se sont envolés face aux autres grandes monnaies, surtout la livre britannique et le dollar "
        "canadien, les investisseurs du monde entier cherchant des valeurs refuges.",
        "The United States dollar, the Japanese yen and the Swiss franc soared against other major currencies, particularly the British pound and "
        "Canadian dollar, as world investors sought safe havens."))),
    ((("dollar", "euro"),), _wiki("Currency pair", (
        "Le cours EUR/USD 1,2500 signifie qu'un euro s'échange contre 1,2500 dollar américain.",
        "The quotation EUR/USD 1.2500 means that one euro is exchanged for 1.2500 US dollars."))),
    ((("taux", "yen"),), _wiki("Carry (investment)", (
        "Depuis le milieu des années 1990, la Banque du Japon garde des taux très bas, ce qui rend rentable d'emprunter des yens pour financer des "
        "placements dans d'autres monnaies.",
        "Since the mid-1990s, the Bank of Japan has set Japanese interest rates at very low levels making it profitable to borrow Japanese yen to "
        "fund activities in other currencies."))),
    ((("petrole", "monnaies_petrole"),), _wiki("Commodity currency", (
        "Une monnaie de matière première est une monnaie qui suit les cours mondiaux de ces matières, parce que les revenus de son pays dépendent "
        "beaucoup de leur exportation.",
        "A commodity currency is a currency that co-moves with the world prices of primary commodity products, due to these countries' heavy "
        "dependency on the export of certain raw materials for income."))),
    ((("dollar", "emergents"),), Proof("Bank for International Settlements : The broad dollar exchange rate as an EME risk factor", "https://www.bis.org/publ/qtrpdf/r_qt2012b.htm", (
        "La hausse du dollar va de pair avec un assombrissement des perspectives économiques des pays émergents.",
        "US dollar appreciation is associated with a darkening of the economic outlook for emerging market economies (EMEs)."))),
    ((("euro", "fcfa"),), _wiki("CFA franc", (
        "Les deux francs CFA ont une parité fixe avec l'euro, garantie par la France : 1 € = 655,957 F CFA exactement.",
        "Both CFA francs have a fixed exchange rate (peg) to the euro guaranteed by France: €1 = F.CFA 655.957 exactly."))),
    ((("taux", "actions"), ("inflation", "actions")), _wiki("2022 stock market decline", (
        "Cette baisse est venue d'une inflation au plus haut, pendant la poussée de 2021 à 2023, et des hausses de taux qui ont suivi, ajoutées à "
        "la pire année du marché obligataire depuis 1994, avec la crainte d'une récession mondiale devant la baisse des indicateurs économiques et "
        "une courbe des taux inversée, le tout aggravé par les ruptures d'approvisionnement dues à l'invasion de l'Ukraine par la Russie et par "
        "l'incertitude sur les effets durables de la pandémie de COVID-19.",
        "The decline was due to the highest inflation readings as part of the 2021–2023 inflation surge and the resulting increases in interest "
        "rates, combined with the worst year for the bond market since 1994 with fears of a global recession due to a decline in economic "
        "indicators and an inverted yield curve, exacerbated by supply chain disruptions due to the Russian invasion of Ukraine and uncertainty "
        "over the long-term effects of the COVID-19 pandemic on the economy."))),
    ((("taux", "nasdaq"),), _wiki("Dot-com bubble", (
        "Pendant ce temps, Alan Greenspan, qui présidait la Réserve fédérale, a relevé ses taux plusieurs fois ; beaucoup y ont vu la cause de "
        "l'éclatement de la bulle Internet.",
        "Meanwhile, Alan Greenspan, then Chair of the Federal Reserve, raised interest rates several times; these actions were believed by many to "
        "have caused the bursting of the dot-com bubble."))),
    ((("recession", "actions"),), _wiki("Recession", (
        "Dans Stocks for the Long Run, Siegel note que, depuis 1948, dix récessions ont été précédées d'une baisse de la bourse, de 0 à 13 mois "
        "plus tôt (5,7 mois en moyenne), tandis que dix baisses de plus de 10 % du Dow Jones n'ont été suivies d'aucune récession.",
        "In Stocks for the Long Run, Siegel mentions that since 1948, ten recessions were preceded by a stock market decline, by a lead time of 0 "
        "to 13 months (average 5.7 months), while ten stock market declines of greater than 10% in the Dow Jones Industrial Average were not "
        "followed by a recession."))),
    ((("droits_douane", "actions"),), _wiki("Tariff", (
        "Le coût des droits de douane retombe sur l'importateur, l'exportateur et le consommateur.",
        "The economic burden of tariffs falls on the importer, the exporter, and the consumer."))),
    ((("droits_douane", "inflation"),), _wiki("Tariff", (
        "Leur effet est de faire monter le prix des biens dans le pays où ils arrivent.",
        "The effect is to raise the price of the goods in the destination country."))),
    ((("benefices", "actions"),), _wiki("Earnings surprise", (
        "La bourse réagit le plus souvent dans le même sens que la surprise : en bien à de bons résultats inattendus, en mal à de mauvais ; mais "
        "elle réagit à l'inverse dans bien des cas, peut-être à cause d'autres nouvelles publiées le même jour, ou d'une surprise mal mesurée.",
        "Stock markets tend to react in the same direction as earnings surprises—positively to positive earnings surprises and negatively to "
        "negative earnings surprises—although a significant proportion of earnings surprises result in stock markets reacting in the opposite "
        "direction, which may be a reaction to other relevant information released with the earnings announcement or inaccurate measurement of the "
        "earnings surprise."))),
    ((("croissance", "actions"),), _wiki("Stock market", (
        "Les variations des actions viennent surtout de causes extérieures : situation économique et sociale, inflation, taux de change.",
        "Changes in stock prices are mostly caused by external factors such as socioeconomic conditions, inflation, exchange rates."))),
    ((("rachats", "actions"),), _wiki("Share repurchase", (
        "Avec moins d'actions en circulation, le bénéfice par action augmente, même si les bénéfices restent les mêmes.",
        "The reduction of the float, or publicly traded shares, means that even if profits remain the same, the earnings per share increase."))),
    ((("dividende", "actions"),), _wiki("Ex-dividend date", (
        "Le jour du détachement, on peut s'attendre à une ouverture plus basse que la clôture de la veille, du montant du dividende, même si "
        "d'autres influences peuvent le masquer.",
        "The opening price on the ex-dividend date, in comparison to the previous closing price, can be expected to decrease by the amount of the "
        "dividend, although this change may be obscured by other influences on the stock's value."))),
    ((("obligations", "banques"),), _wiki("Collapse of Silicon Valley Bank", (
        "Les pertes de SVB ont montré ce que risquent les banques quand la hausse des taux réduit la valeur des obligations achetées au temps des "
        "taux bas.",
        "SVB's losses highlighted the challenge that banks could face as interest rate increases reduced the market value of bonds that they "
        "purchased under low-rate policies."))),
    ((("taux", "bitcoin"),), Proof("International Monetary Fund : The Crypto Cycle and US Monetary Policy", "https://www.elibrary.imf.org/view/journals/001/2023/163/article-A001-en.xml", (
        "Nous montrons aussi que, comme pour les actions, le resserrement de la Réserve fédérale fait baisser le facteur commun des cryptos, parce "
        "que l'on prend moins de risques, contrairement à l'idée que les cryptos protègent du risque de marché.",
        "We also document that, as for equities, US Fed tightening reduces the crypto factor through the risk-taking channel—in contrast to claims "
        "that crypto assets provide a hedge against market risk."))),
    ((("nasdaq", "bitcoin"),), _wiki("Cryptocurrency", (
        "Selon le Wall Street Journal, les cryptos sont désormais “entremêlées” au reste des marchés et “sensibles aux mêmes forces que les valeurs "
        "technologiques et les autres placements risqués”, comme les prévisions d'inflation.",
        "The Wall Street Journal has commented that the crypto sector has become \"intertwined\" with the rest of the capital markets and \"sensitive "
        "to the same forces that drive tech stocks and other risk assets,\" such as inflation forecasts."))),
    ((("peur", "bitcoin"),), _wiki("Economics of bitcoin", (
        "Cette intégration a des conséquences profondes pour la politique monétaire, la stabilité financière et la gestion du risque, car les "
        "mouvements du bitcoin suivent de plus en plus ceux des placements traditionnels quand les marchés sont sous tension.",
        "This integration has profound implications for monetary policy, financial stability, and risk management, as Bitcoin's market movements "
        "increasingly correlate with traditional asset classes during periods of market stress."))),
    ((("inflation", "bitcoin"),), _wiki("Economics of bitcoin", (
        "Des Argentins ont acheté des bitcoins pour protéger leur épargne d'une forte inflation, ou d'une éventuelle saisie des comptes d'épargne "
        "par l'État.",
        "Some Argentinians have bought bitcoins to protect their savings against high inflation or the possibility that governments could "
        "confiscate savings accounts."))),
    ((("halving", "bitcoin"),), _wiki("Bitcoin protocol", (
        "La récompense du minage est divisée par deux tous les 210 000 blocs.",
        "The reward for mining halves every 210,000 blocks."))),
    ((("flux_etf", "bitcoin"),), _wiki("Cryptocurrency bubble", (
        "Il a dépassé 111 000 $ en mai et 123 000 $ en juillet, soutenu par les achats réguliers des ETF Bitcoin américains au comptant.",
        "It went past US$111,000 in May and US$123,000 in July, supported by steady buying from US spot Bitcoin ETFs."))),
    ((("bitcoin", "altcoins"),), _wiki("Cryptocurrency bubble", (
        "Ensuite, presque toutes les autres cryptos ont suivi la chute du bitcoin.",
        "Subsequently, nearly all other cryptocurrencies followed Bitcoin's crash."))),
    ((("levier", "cryptos"),), _wiki("Margin (finance)", (
        "Beaucoup de particuliers n'ayant pas de quoi couvrir leurs positions à crédit, leurs actions ont été vendues, ce qui a encore fait baisser "
        "le marché et provoqué d'autres appels de marge.",
        "Since many individuals did not have the equity to cover their margin positions, their shares were sold, causing further market declines "
        "and further margin calls."))),
    ((("faillites", "cryptos"),), _wiki("Bankruptcy of FTX", (
        "La chute de FTX s'est propagée à tous les marchés de cryptos, le prix du bitcoin tombant à son plus bas niveau en deux ans.",
        "The collapse of FTX resulted in a ripple effect across cryptocurrency markets, with the price of Bitcoin falling to its lowest level in "
        "two years."))),
    ((("petrole", "inflation"),), _wiki("Inflation", (
        "Les crises pétrolières des années 1970, qui ont fait monter à la fois le chômage et l'inflation (la stagflation), ont amené les "
        "économistes à reconnaître qu'un choc d'offre peut à lui seul agir sur l'inflation.",
        "Also the oil crises of the 1970s causing at the same time rising unemployment and rising inflation (i.e. stagflation) led to a broad "
        "recognition by economists that supply shocks could independently affect inflation."))),
    ((("masse_monetaire", "inflation"),), _wiki("Quantity theory of money", (
        "La théorie quantitative de la monnaie est l'hypothèse selon laquelle le niveau général des prix est directement proportionnel à la "
        "quantité de monnaie en circulation, la cause allant de la monnaie vers les prix.",
        "The quantity theory of money (QTM) is a hypothesis within monetary economics which states that the general price level of goods and "
        "services is directly proportional to the amount of money in circulation (i.e., the money supply), and that the causality runs from money "
        "to prices."))),
    ((("chomage", "inflation"),), _wiki("Phillips curve", (
        "La courbe de Phillips représente la relation entre le chômage et l'inflation, où il faut arbitrer entre un chômage faible et des prix "
        "stables.",
        "The Phillips curve is a representation of the relationship between unemployment and inflation in the macroeconomy, where a tradeoff "
        "between low unemployment and price stability exists."))),
    ((("devise", "inflation"),), _wiki("Phillips curve", (
        "Après la dévaluation de la livre en septembre 1949, le prix des importations a fortement monté en 1951 et en 1952, et l'inflation de ces "
        "années a dépassé ce qu'annonçait la courbe, à cause de la hausse des coûts due à la dévaluation.",
        "Due to devaluation of sterling in September 1949, import prices rose sharply in both 1951 and 1952, with actual inflation for these years "
        "above the fitted curve due to the cost push impact of devaluation."))),
    ((("taux", "inflation"),), _wiki("Monetary policy", (
        "Des taux d'intérêt plus élevés réduisent l'inflation en réduisant, de plusieurs façons, la consommation de biens et de services.",
        "Higher interest rates reduce inflation by reducing aggregate consumption of goods and services by several causal paths."))),
    ((("taux", "croissance"),), _wiki("Monetary policy", (
        "Une politique restrictive agit en sens inverse : relever les taux réduit les emprunts et les dépenses des ménages et des entreprises, ce "
        "qui freine l'inflation, et l'emploi avec elle.",
        "Contractionary policy works in the opposite direction: Increasing interest rates will depress borrowing and spending by consumers and "
        "businesses, dampening inflationary pressure in the economy together with employment."))),
    ((("taux", "immobilier"),), _wiki("Interest rate", (
        "Les variations des taux d'intérêt agissent aussi sur le prix des actions et des logements, ce qui joue à son tour sur la consommation des "
        "ménages, par un effet de richesse.",
        "Interest rate changes also affect asset prices like stock prices and house prices, which again influence households' consumption decisions "
        "through a wealth effect."))),
)

PROOFS: Dict[Tuple[str, str], Proof] = {link: proof for links, proof in _READ for link in links}
