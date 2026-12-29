"""Le banc de la recherche par le sens (docs/ENTRAINEMENT.md) : cinquante
questions de débutant écrites à la main, chacune avec les sujets qui y
répondent, et quinze questions sans rapport avec la finance.

Elles ne servent jamais à l'entraînement : ce que le bot a appris se juge sur
ce qu'il n'a pas vu. Un sujet est nommé par sa clé (cursus.key).
"""

from __future__ import annotations

from typing import Tuple

QUESTIONS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("C'est quoi un stop-loss ?", ("ordre stop",)),
    ("Comment limiter ma perte si le cours chute pendant que je dors ?", ("gestion du risque", "ordre stop")),
    ("Que touche-t-on quand l'entreprise dont on a des actions gagne de l'argent ?", ("dividende",)),
    ("Pourquoi emprunter pour investir est dangereux ?", ("effet de levier",)),
    ("Comment un État emprunte-t-il de l'argent ?", ("bon du tresor americain", "emprunt d etat", "obligation finance")),
    ("Qui passe mes ordres d'achat à la Bourse ?", ("courtier",)),
    ("Comment une entreprise vend-elle ses actions au public pour la première fois ?", ("introduction en bourse",)),
    ("Combien vaut une entreprise cotée ?", ("capitalisation boursiere",)),
    ("Pourquoi une crypto vaut toujours un dollar ?", ("cryptomonnaie stable",)),
    ("Comment tester une stratégie sur le passé ?", ("test sur donnees historiques",)),
    ("Pourquoi 100 euros aujourd'hui valent plus que 100 euros dans un an ?", ("valeur actuelle nette", "valeur temps de l argent")),
    ("Comment l'argent grossit tout seul quand on laisse les gains ?", ("interets composes",)),
    ("Qu'est-ce qui fait bouger le prix du baril ?", ("brent petrole", "petrole")),
    ("Quel indice suit les plus grandes entreprises françaises ?", ("cac 40",)),
    ("Quel indice regroupe les grandes entreprises allemandes ?", ("dax",)),
    ("Quel indice regroupe les valeurs technologiques américaines ?", ("nasdaq 100",)),
    ("Que change une banque centrale pour freiner l'inflation ?", ("taux d interet",)),
    ("À quel niveau de prix les acheteurs reviennent-ils souvent ?", ("support et resistance",)),
    ("Quelle est la plus petite variation d'un cours de change ?", ("pip forex",)),
    ("Où s'échangent les monnaies du monde ?", ("marche des changes",)),
    ("Que veut dire EUR/USD ?", ("marche des changes", "paire de devises")),
    ("Comment sont enregistrées les transactions sans banque ?", ("bitcoin", "blockchain", "cryptomonnaie")),
    ("À quoi servent les contrats intelligents ?", ("blockchain", "ethereum")),
    ("Quel métal sert de refuge quand les marchés ont peur ?", ("or",)),
    ("Quel métal sert à la fois aux bijoux et à l'électronique ?", ("argent metal",)),
    ("Quelle monnaie utilise le Japon ?", ("yen",)),
    ("Quelle monnaie domine les réserves des banques centrales ?", ("dollar americain",)),
    ("Quels pays partagent la même monnaie en Europe ?", ("euro",)),
    ("Que verse une obligation chaque année ?", ("coupon finance", "obligation finance")),
    ("Quel rendement aurai-je si je garde une obligation jusqu'à la fin ?", ("taux de rendement actuariel",)),
    ("Comment savoir si un projet rapporte plus qu'il ne coûte ?", ("valeur actuelle nette",)),
    ("Des ordinateurs qui achètent et vendent en quelques millisecondes", ("trading a haute frequence",)),
    ("Un programme qui passe les ordres à ma place", ("trading a haute frequence", "trading algorithmique")),
    ("Où acheter et vendre des cryptos en ligne ?", ("binance", "cryptomonnaie")),
    ("Qui a inventé la première monnaie numérique décentralisée ?", ("bitcoin", "cryptomonnaie")),
    ("Quelle céréale nourrit les animaux et fait du carburant ?", ("mais",)),
    ("Peut-on investir dans le blé, le cuivre ou le café ?", ("matieres premieres",)),
    ("Quel indice suit trente grandes entreprises de New York ?", ("dow jones industrial average",)),
    ("Quel est l'indice des 500 grandes entreprises américaines ?", ("s p 500",)),
    ("À quoi sert la Bourse ?", ("bourse economie", "marche financier")),
    ("What is a stop order good for?", ("ordre stop",)),
    ("How do companies share profits with their owners?", ("dividende",)),
    ("Why do bond prices fall when rates rise?", ("obligation finance", "taux d interet", "taux de rendement actuariel")),
    ("Prêter de l'argent à une entreprise contre un intérêt", ("obligation finance", "taux d interet")),
    ("Posséder une petite part d'une société", ("action finance",)),
    ("Quel est le placement le plus sûr des États-Unis ?", ("bon du tresor americain",)),
    ("Comment se protéger des pertes ?", ("gestion du risque", "ordre stop")),
    ("Comment résumer tout un marché en un seul chiffre ?", ("indice boursier",)),
    ("Où les entreprises et les États trouvent-ils de l'argent ?", ("bourse economie", "emprunt d etat", "marche financier", "obligation finance")),
    ("Pourquoi le prix d'une obligation baisse-t-il ?", ("obligation finance", "taux d interet", "taux de rendement actuariel")),
)
ELSEWHERE: Tuple[str, ...] = (
    "Quel temps fera-t-il demain à Paris ?", "Qui a gagné la coupe du monde de football ?",
    "Comment faire cuire du riz ?", "Raconte-moi une blague", "Quelle est la capitale du Pérou ?",
    "Mon chat est malade, que faire ?", "Comment apprendre la guitare ?", "Bonjour, comment vas-tu ?",
    "Quel film regarder ce soir ?", "Comment changer une roue de voiture ?", "Satan attend",
    "Que signifie le mot mélancolie ?", "Quel est le meilleur téléphone ?", "Comment perdre du poids ?",
    "Qui est le président de la France ?",
)
