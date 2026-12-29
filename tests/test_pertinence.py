"""Le sujet d'une question et ce qui en parle (trendguard/pertinence.py) : la
règle de tout ce que Rachelle cite, essayée sur les pages de Wikipédia qui
l'avaient trompée (débuts de pages, CC BY-SA 4.0)."""

import pytest

from panel import rachelle_passages as passages
from trendguard import pertinence as rp

PAGES = {
    "Satan attend": "Satan attend (Satan's Waitin') est un dessin animé de la série Looney Tunes réalisé par Friz "
                    "Freleng et sorti en 1954.",
    "Le Petit Gonzales": "Le Petit Gonzales is an album by Dalida. It contains hits like \"Je l'attends\" and "
                         "\"Achète-moi un juke-box\".",
    "Bugs Bunny": "Bugs Bunny est un personnage américain de dessin animé, créé en 1940. Bugs est un lièvre ou un "
                  "lapin gris anthropomorphe, connu pour son caractère farceur.",
    "Pip Hare": "Pip Hare, née à Londres le 7 février 1974, est une navigatrice britannique. Elle participe à son premier "
                "Vendée Globe en 2020.",
    "Pip (gestionnaire de paquets)": "pip est un gestionnaire de paquets utilisé pour installer et gérer des paquets écrits "
                                     "en Python.",
    "Fear of missing out": "Fear of missing out (FOMO) is the feeling of apprehension that one is either not in the know "
                           "about or missing out on information, events, experiences, or life decisions.",
    "Offre publique d'achat": "Une offre publique d'achat (OPA) est une offre d'acquisition d'actions à un prix donné, "
                              "payée au comptant, contrôlée en général par les autorités boursières.",
    "Exchange-traded fund": "An exchange-traded fund (ETF) is a type of investment fund that is traded on stock "
                            "exchanges.",
    "Omelette": "L'omelette est une préparation culinaire à base d'œufs battus, traditionnellement cuite à la poêle avec "
                "un corps gras.",
    "Rouge-gorge familier": "Le Rouge-gorge familier (Erithacus rubecula) est une espèce de passereaux.",
    "ETF Airways": "ETF Airways est une compagnie aérienne croate effectuant des vols charters et d'affrètement "
                   "ACMI. ETF dans ETF Airways signifie \"Enjoy The Flight\".",
    "ETF (entreprise)": "ETF, filiale de Vinci Construction, est une entreprise spécialisée dans la conception, la "
                        "construction et la maintenance d'infrastructures ferroviaires.",
    "Fonds négocié en bourse": "Un fonds négocié en bourse (FNB), appelé en anglais : exchange-traded fund (ETF), est "
                               "un fonds de placement qui regroupe un ensemble de valeurs mobilières (actions, "
                               "obligations, matières premières, etc.) et dont les parts peuvent être achetées ou "
                               "vendues en bourse comme des actions.",
    "Action (finance)": "Une action est un titre financier émis par une société, représentant une fraction de son "
                        "capital ; elle peut rapporter un dividende.",
    "Action (enseigne)": "Action est une enseigne néerlandaise de magasins discount non alimentaires ; elle a annoncé "
                         "un chiffre d'affaires en hausse et un bénéfice record.",
    "Profit (economics)": "In economics, profit is the difference between the revenue that an economic entity has "
                          "received from its outputs and its total costs, in a market.",
    "Profit maximization": "In economics, profit maximization is the process by which a firm may take the price that "
                           "leads to the highest profit in a market.",
    "Contango": "Le terme contango fait référence à une condition particulière de marché dans laquelle le prix d'un "
                "forward ou d'un future s'échange à un prix supérieur au prix spot attendu.",
    "AirDrop": "AirDrop est un service ad hoc sans fil breveté des systèmes d'exploitation iOS, macOS et visionOS "
               "d'Apple, qui permet de transférer des fichiers.",
    "Airdrop (cryptocurrency)": "An airdrop is an unsolicited distribution of a cryptocurrency token or coin, usually "
                                "for free, to numerous wallet addresses.",
    "Volatilité": "La volatilité est l'ampleur des variations du cours d'un actif financier ; plus elle est élevée, "
                  "plus le risque est grand.",
    "Spéculation sur séance": "La spéculation sur séance ou spéculation à court terme (en anglais : day trading) est "
                              "la pratique consistant à faire des allers-retours (achats puis ventes) spéculatifs "
                              "durant la même séance.",
    "Preuve de travail": "Un système de validation par preuve de travail (en anglais : proof of work, PoW) est un "
                         "protocole aussi utilisé pour la validation des transactions de la blockchain de certaines "
                         "crypto-monnaies comme le Bitcoin.",
    "Bounce rate": "Bounce rate is an Internet marketing term used in web traffic analysis.",
    "Win rate": "In advertising, a win rate is a percentage metric that measures the number of impressions won over "
                "the number of impressions bid.",
    "Tontine": "La tontine est une association collective d'épargne qui réunit des épargnants pour investir en commun "
               "dans un actif financier.",
    "Accra": "Accra est la capitale du Ghana. Accra est le centre politique, administratif, économique et financier du "
             "Ghana.",
    "Liste des pays par PIB nominal": "La liste des pays du monde par PIB nominal est le classement non exhaustif du "
                                      "produit intérieur brut nominal, à prix courant, selon les taux de change du "
                                      "marché ; les chiffres sont ceux du Fonds monétaire international.",
    "Produit intérieur brut": "Le produit intérieur brut (couramment désigné par l'acronyme PIB), créé en 1934 par Simon "
                              "Kuznets, et le PIB par habitant sont des indicateurs économiques utilisés pour évaluer "
                              "l'activité économique d'un pays et la production des banques.",
    "Bitcoin": "Le Bitcoin est une cryptomonnaie autrement appelée monnaie cryptographique, présentée en novembre 2008 "
               "par une personne, ou un groupe de personnes, sous le pseudonyme de Satoshi Nakamoto.",
    "Cryptomonnaie": "Une cryptomonnaie est une monnaie électronique émise de pair à pair, sans nécessiter de banque "
                     "centrale. Le bitcoin est la première, basée sur une blockchain.",
}


@pytest.mark.parametrize("question, words", [
    # Le bot, son humeur du jour, vos affaires : ses faits répondent, pas le web.
    ("Pourquoi le bot attend ?", ""), ("Pourquoi le bot n'achète pas ?", ""), ("Le bot a-t-il des bugs ?", ""),
    ("Quand va-t-il acheter ?", ""), ("Pourquoi c'est rouge ?", ""), ("Il est où mon argent ?", ""),
    ("Combien de temps ça prend ?", ""), ("Ça marche comment ?", ""), ("À quoi sert TG_UNIVERSE ?", ""),
    ("Why is the bot not buying?", ""), ("What should I do now?", ""), ("Bonjour", ""), ("", ""),
    ("Est-ce que mon argent est en sécurité ?", ""), ("Mon portefeuille est-il diversifié ?", ""),
    ("Is my money safe?", ""), ("Combien vaut mon portefeuille ?", ""),
    # Un sujet : ses mots, tels que la question les écrit, sans ce qu'elle demande de lui.
    ("C'est quoi un ETF ?", "ETF"), ("contango", "contango"), ("Quels sont les avantages du staking ?", "staking"),
    ("Comment est calculé le PIB d'un pays ?", "PIB pays"), ("Qui a gagné la coupe du monde en 2022 ?", "coupe monde"),
    ("Comment marche un prêt à la banque ?", "prêt banque"), ("Comment marche le marché de l'art ?", "marché art"),
    # Les mots qui complètent le nom d'une notion se cherchent avec lui.
    ("C'est quoi le day trading ?", "day trading"), ("C'est quoi le proof of work ?", "proof work"),
    ("C'est quoi l'analyse technique ?", "analyse technique"), ("Analyse technique ou fondamentale ?",
                                                              "Analyse technique fondamentale"),
    ("Fais une analyse du pétrole", "pétrole"), ("Peux-tu analyser le pétrole ?", "pétrole"),
    ("C'est quoi une valeur sûre ?", "valeur sûre"),
    ("Les obligations sont-elles plus sûres que les actions ?", "obligations actions"),
    # Ce que l'on demande d'une chose n'est pas la chose (« inventée » trouvait les licornes).
    ("Quand la bourse a-t-elle été inventée ?", "bourse"), ("Qui a créé Ethereum ?", "Ethereum"),
    ("Comment les taux d'intérêt influencent les marchés ?", "taux intérêt marchés"),
    ("Comment investir à la BRVM ?", "BRVM"), ("Comment investir ?", ""),
    ("Comment diversifier mon portefeuille ?", "diversifier portefeuille"), ("À quoi ça sert, un wallet ?", "wallet"),
    # En anglais, le verbe de la question n'est pas un morceau du nom.
    ("How does a blockchain work?", "blockchain"), ("How does proof of work work?", "proof work"),
    ("How does staking work on Ethereum?", "staking Ethereum"), ("What does FOMO mean?", "FOMO"),
    ("What does mean reversion mean?", "mean reversion"), ("How to buy stocks?", "stocks"),
    ("How do I sell gold?", "gold"), ("What is buy and hold?", "buy hold"),
    ("Que fait la Fed ?", "Fed"), ("Que font les traders ?", "traders"), ("What does the Fed do?", "Fed"), ("Que fait le bot cette nuit ?", ""),
])
def test_what_is_searched_on_the_web(question, words):
    assert rp.to_search(question) == words


@pytest.mark.parametrize("question, title, close", [
    ("Pourquoi le bot attend ?", "Satan attend", 0), ("Pourquoi le bot n'achète pas ?", "Le Petit Gonzales", 0),
    ("Le bot a-t-il des bugs ?", "Bugs Bunny", 0), ("Pourquoi c'est rouge ?", "Rouge-gorge familier", 0),
    # « ETF » : seule la troisième page parle de finance ; les deux autres sont des homonymes.
    ("C'est quoi un ETF ?", "ETF Airways", 0), ("C'est quoi un ETF ?", "ETF (entreprise)", 0),
    ("C'est quoi un ETF ?", "Fonds négocié en bourse", 2),
    # Hors de la finance, le titre doit être le mot demandé, rien d'autre.
    ("C'est quoi un pip ?", "Pip Hare", 0), ("C'est quoi un pip ?", "Pip (gestionnaire de paquets)", 0),
    ("Comment faire une omelette ?", "Omelette", 1),
    # Un sigle est la page que ses initiales épellent.
    ("Que veut dire FOMO ?", "Fear of missing out", 1), ("Qu'est-ce qu'une OPA ?", "Offre publique d'achat", 3),
    ("Qu'est-ce que le PIB ?", "Produit intérieur brut", 3), ("C'est quoi un ETF ?", "Exchange-traded fund", 3),
    ("Quelle est la différence entre un ETF et une action ?", "Fonds négocié en bourse", 2),      # « actions »
    ("Comment acheter une action ?", "Action (finance)", 3), ("Comment acheter une action ?", "Action (enseigne)", 2),
    ("Définition de contango", "Contango", 3), ("contango", "Contango", 3),
    ("C'est quoi un airdrop ?", "AirDrop", 1), ("C'est quoi un airdrop ?", "Airdrop (cryptocurrency)", 3),
    ("C'est quoi le day trading ?", "Spéculation sur séance", 2),
    ("C'est quoi le proof of work ?", "Preuve de travail", 2),
    ("C'est quoi le win rate ?", "Bounce rate", 0), ("C'est quoi le win rate ?", "Win rate", 3),
    ("C'est quoi un take profit ?", "Profit (economics)", 0), ("C'est quoi le profit ?", "Profit (economics)", 3),
    ("C'est quoi un take profit ?", "Profit maximization", 0),                  # les deux mots, mais pas ensemble
    ("Comment fonctionne une tontine ?", "Tontine", 3), ("Quelle est la capitale du Ghana ?", "Accra", 2),
    ("Qui a inventé le bitcoin ?", "Bitcoin", 3), ("Qui a inventé le bitcoin ?", "Cryptomonnaie", 2),
    # Une liste ne dit pas ce qu'est la chose, sauf si l'on demande une liste.
    ("Comment est calculé le PIB d'un pays ?", "Produit intérieur brut", 2),
    ("Comment est calculé le PIB d'un pays ?", "Liste des pays par PIB nominal", 0),
    ("Donne-moi la liste des pays par PIB", "Liste des pays par PIB nominal", 2),
    # Un titre qui est une partie du sujet, si la page parle de finance.
    ("Comment la volatilité fixe-t-elle la distance du stop ?", "Volatilité", 2),
    ("Comment la volatilité fixe-t-elle la distance du stop ?", "Contango", 0),
])
def test_how_close_a_page_is_to_a_question(question, title, close):
    assert rp.closeness(question, PAGES[title], title) == close


@pytest.mark.parametrize("question, sentence, says", [
    ("C'est quoi un ETF ?", PAGES["Fonds négocié en bourse"], True), ("C'est quoi un ETF ?", PAGES["Exchange-traded fund"], True),
    ("C'est quoi un ETF ?", "En bourse, un ETF est un fonds coté.", True), ("C'est quoi un ETF ?", "Le terme ETF désigne un fonds.", True),
    ("C'est quoi un ETF ?", "L'inconvénient d'un ETF est le risque de contrepartie.", False),
    ("C'est quoi un ETF ?", "Bitcoin struggled as ETF outflows neared $2 billion.", False),
    ("C'est quoi un ETF ?", "En 2016, les ETF représentent mondialement 3400 milliards de dollars.", False),
    ("What is an ETF?", "In 2016, ETFs represented 3 trillion dollars and are a large market.", False),
    ("C'est quoi le swing trading ?", "Le swing trading est, en bourse, une méthode spéculative.", True),
    ("C'est quoi le ratio de Sharpe ?", "Le ratio de Sharpe mesure l'écart de rentabilité d'un portefeuille.", True),
    ("What is a stop-loss order?", "A stop-loss order is an order placed with a broker.", True),
    ("C'est quoi la loi de l'offre et de la demande ?", "L'offre et la demande est un modèle économique.", True),
    ("C'est quoi le RSI ?", "Le RSI varie entre 0 et 100.", False), ("Pourquoi le bot attend ?", "Le bot est un programme.", False),
])
def test_a_sentence_that_defines_the_subject(question, sentence, says):
    assert rp.defines(question, sentence) is says


def test_what_a_question_expects():
    """Une définition, une chose et son usage, ou ce qui se passe."""
    for question, what, about in (
            ("C'est quoi un ETF ?", True, True), ("inflation", True, True), ("What is a stop?", True, True),
            ("Comment acheter une action ?", False, True), ("Explique-moi pourquoi le bitcoin baisse", False, True),
            ("Qu'est-ce qui fait baisser le bitcoin ?", False, True), ("Pourquoi le bitcoin baisse ?", False, False)):
        assert (rp.asks_what(question), rp.asks_about(question)) == (what, about), question


def test_how_much_of_the_question_is_covered():
    """« Question couverte à 0 % » s'affichait sous une réponse juste : le
    verbe « acheter » passait pour son sujet (23/12/2026)."""
    assert rp.covered("Pourquoi le bot n'achète pas ?", "Le marché est baissier.") is None
    assert rp.covered("C'est quoi un ETF ?", "Les ETF sont des fonds.") == 1.0
    assert rp.covered("Quelle différence entre un ETF et une action ?", "Les ETF sont des fonds.") == 0.5


def test_a_question_and_its_words():
    assert rp.subject("Pourquoi le bot attend ?") == [] and rp.content("Pourquoi le bot attend ?") == ["attend"]
    assert rp.subject("Qui a gagné la coupe du monde en 2022 ?") == ["coupe", "monde"]    # jamais un nombre
    assert rp.PARTS <= rp.NO_SUBJECT and rp.GENERIC <= rp.NO_SUBJECT and not rp.FINANCE & rp.GENERIC


def test_a_library_passage_must_be_about_the_question():
    def kept(question, text, score=0.9):
        return passages.relevant_passage(question, {"text": text, "score": score})
    rsi = "Le RSI est un oscillateur : au-dessus de 70, on parle de surachat."
    assert kept("C'est quoi le RSI ?", rsi) and not kept("C'est quoi le RSI ?", rsi, score=0.2)
    assert not kept("C'est quoi le RSI ?", "En assembleur, RSI est un registre du processeur.")
    assert not kept("menu", "The menu options return an index; use this signal in order to support the stop position.")
    assert not kept("Pourquoi le bot attend ?", "Le processus attend un signal ; le marché attend la banque.")
    assert not kept("Il est où mon argent ?", "L'argent est un métal : son cours suit celui de l'or et du dollar.")


def test_a_name_has_the_sense_the_encyclopedia_gives_it():
    """Le « staking » d'un atelier de rivetage, celui d'un pari sportif et
    celui des blockchains portent le même nom."""
    page = ("Staking locks tokens in a wallet so that they validate the transactions of a blockchain; the network pays a reward, a yield that "
            "depends on the market price of the cryptocurrency.")
    known, core = rp.around("staking", page), rp.around("staking", page.split(";")[0])
    assert {"token", "blockchain", "reward"} <= known and "staking" not in known and "stake" not in rp.around("staking", "They stake tokens.")
    assert rp.same_sense("staking", "Staking rewards fall when the price of the tokens falls on the market.", known, core)
    assert not rp.same_sense("staking", "Staking is a joining process in which a punch presses a metal stud into a sheet.", known, core)
    assert not rp.same_sense("staking", "The staking plan of a punter sets the price of each reward in a horse race market.", known, core)     # la finance, pas la chose


@pytest.mark.parametrize("name, sentence, says", [
    ("Indice boursier", "Un indice boursier est une mesure de la valeur d'un groupe d'actions.", True),
    ("Stock market index", "Beating a stock market index is a zero-sum game for the traders who try.", False),            # une action, pas la chose
    ("Obligation (finance)", "Acheter une obligation est un prêt fait à un État ou à une entreprise.", False),
    ("Trading", "Trading in small lots is a way to learn.", True),                                                       # elle-même
    ("Carry trade", "The term carry trade, without further modification, refers to currency carry trade.", True),        # une incise
    ("Fonds négocié en bourse", "Apple a présenté en 2016 un iPhone dont le nom est un clin d'œil au premier.", False),
])
def test_what_defines_a_thing_speaks_of_the_thing(name, sentence, says):
    assert rp.defines(name, sentence) is says


def test_silver_is_not_money():
    assert rp.SPELT["argent"].search("Le cours de l'argent suit celui de l'or.") and rp.SPELT["argent"].search("L'argent-métal recule.")
    assert not rp.SPELT["argent"].search("Comment gagner de l'argent avec la bourse ?")
