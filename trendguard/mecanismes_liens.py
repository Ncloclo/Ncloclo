"""
Pourquoi un marché bouge : les mécanismes connus de la finance, un par un
(docs/MECANISMES.md). Des données, relues une à une ; ce qui s'en sert est dans
mecanismes.py.

    Link   une cause et un effet ; `sign` : +1, ils vont ensemble ; −1, à
           l'opposé ; `why` : la raison, `but` : quand cela ne tient pas, en
           français puis en anglais ; `way` : le sens de la cause dans `why`
           (« quand les taux baissent » : −1) ; `sure` : non pour ce que trop
           peu de cas ont montré

Pour un même effet, les causes vont de la plus forte à la plus faible. Un
mécanisme est une explication, pas une prévision : plusieurs jouent à la fois, et
le bot mesure lui-même ce qui en reste dans les cours. Où le vérifier :
mecanismes_preuves.py.
"""

from __future__ import annotations

from typing import NamedTuple, Tuple

Said = Tuple[str, str]                     # français, anglais


class Link(NamedTuple):
    """Une cause, un effet, et la raison qui les relie."""
    cause: str
    effect: str
    sign: int
    why: Said
    but: Said
    way: int = 1
    sure: bool = True


LINKS: Tuple[Link, ...] = (
    # ── L'or et les métaux précieux ──────────────────────────────────────
    Link("taux", "or", -1,
         ("L'or ne rapporte aucun intérêt : quand les taux baissent, on renonce à moins de revenus en gardant de l'or plutôt que des obligations ou une "
          "épargne rémunérée. La demande d'or augmente, et son prix avec elle.",
          "Gold pays no interest: when rates fall, you give up less income by holding gold instead of bonds or paid savings. Demand for gold rises, and "
          "its price with it."),
         ("C'est le taux réel qui compte, une fois l'inflation déduite. Et la relation peut se rompre : depuis 2022, les achats d'or des banques centrales "
          "l'ont fait monter malgré des taux élevés.",
          "What counts is the real rate, after inflation. And the link can break: since 2022, central banks' gold purchases have pushed it up despite "
          "high rates."), way=-1),
    Link("dollar", "or", -1,
         ("L'or se paie en dollars dans le monde entier : quand le dollar baisse, il devient moins cher pour ceux qui paient dans une autre monnaie. Ils en "
          "achètent davantage, et son prix en dollars monte.",
          "Gold is priced in dollars all over the world: when the dollar falls, it becomes cheaper for buyers who pay in another currency. They buy more of "
          "it, and its price in dollars rises."),
         ("Quand une crise pousse à la fois vers l'or et vers le dollar, les deux montent ensemble.",
          "When a crisis drives money towards both gold and the dollar, the two rise together."), way=-1),
    Link("inflation", "or", 1,
         ("La quantité d'or dans le monde augmente très peu chaque année, à la différence de la monnaie. Quand les prix montent vite, on achète de l'or pour "
          "que son épargne ne fonde pas avec la monnaie.",
          "The amount of gold in the world grows very little each year, unlike money. When prices rise quickly, people buy gold so that their savings do not "
          "melt away with the currency."),
         ("La protection se voit sur des dizaines d'années, pas sur quelques mois : si la banque centrale monte ses taux pour freiner l'inflation, l'or peut "
          "baisser, comme au milieu de 2022.",
          "The protection shows over decades, not over a few months: if the central bank raises rates to slow inflation, gold can fall, as it did in "
          "mid-2022.")),
    Link("peur", "or", 1,
         ("L'or n'est la dette de personne : ni un État ni une banque ne peut faire défaut dessus. Dans une crise, on vend ce qui est risqué pour en acheter ; "
          "c'est une valeur refuge.",
          "Gold is nobody's debt: neither a state nor a bank can default on it. In a crisis, people sell what is risky and buy it; it is a safe haven."),
         ("Au plus fort d'une panique, on vend tout pour trouver de l'argent liquide, l'or compris : en octobre 2008 et en mars 2020, il a d'abord baissé.",
          "At the height of a panic, everything is sold to raise cash, gold included: in October 2008 and March 2020 it fell at first.")),
    Link("banques_centrales", "or", 1,
         ("Les banques centrales gardent une partie de leurs réserves en or. Quand elles en achètent beaucoup, comme depuis 2022 pour dépendre moins du "
          "dollar, elles retirent du marché un métal dont la production change peu : son prix monte.",
          "Central banks keep part of their reserves in gold. When they buy a lot of it, as they have since 2022 to depend less on the dollar, they take off "
          "the market a metal whose production hardly changes: its price rises."),
         ("Leurs achats sont connus avec retard, par trimestre ; ils peuvent s'arrêter sans prévenir.",
          "Their purchases are known late, quarter by quarter; they can stop without warning.")),
    Link("dette", "or", 1,
         ("Quand on craint qu'un État trop endetté ne rembourse avec une monnaie qui vaut moins, on garde une partie de son épargne en or, que personne ne peut "
          "imprimer.",
          "When people fear that a heavily indebted state will repay with money worth less, they keep part of their savings in gold, which nobody can print."),
         ("Si les prêteurs réclament des taux plus élevés, l'or en souffre : les deux effets se combattent.",
          "If lenders demand higher rates, gold suffers: the two effects fight each other.")),
    Link("or", "argent", 1,
         ("L'argent est à la fois un métal précieux et un métal d'usine. Les mêmes acheteurs prennent les deux pour se protéger : quand l'or monte, l'argent "
          "suit, souvent plus fort, parce que son marché est bien plus petit.",
          "Silver is both a precious metal and an industrial one. The same buyers take both for protection: when gold rises, silver follows, often more "
          "strongly, because its market is much smaller."),
         ("Quand l'industrie ralentit, l'argent peut reculer alors que l'or tient.", "When industry slows, silver can fall while gold holds.")),
    Link("croissance", "argent", 1,
         ("Plus de la moitié de l'argent vendu va à l'industrie : panneaux solaires, électronique, automobile. Quand elle produit davantage, elle en achète "
          "davantage.",
          "More than half of the silver sold goes to industry: solar panels, electronics, cars. When it produces more, it buys more."),
         ("Une nouvelle technique qui en demande moins réduit cette demande.", "A new process that needs less of it reduces that demand.")),
    # ── L'énergie ────────────────────────────────────────────────────────
    Link("offre_petrole", "petrole", -1,
         ("À court terme, on consomme presque autant de pétrole quel que soit son prix. Il suffit donc que l'OPEP+ réduise un peu sa production, ou qu'une "
          "guerre bloque une route, pour que son prix monte beaucoup.",
          "In the short run, people use almost as much oil whatever its price. So it is enough for OPEC+ to cut production a little, or for a war to block a "
          "route, to send its price up a lot."),
         ("Un prix élevé fait pomper davantage ailleurs, aux États-Unis surtout, et finit par ramener le prix.",
          "A high price makes others pump more, especially in the United States, and ends up bringing the price back down."), way=-1),
    Link("guerre", "petrole", 1,
         ("Un cinquième du pétrole du monde passe par le détroit d'Ormuz : une guerre près des pays producteurs menace les puits et les routes. Les acheteurs "
          "paient plus cher pour être sûrs d'en avoir.",
          "A fifth of the world's oil goes through the Strait of Hormuz: a war near producing countries threatens wells and routes. Buyers pay more to be sure "
          "of getting some."),
         ("Si le pétrole continue de couler, cette prime disparaît en quelques jours.", "If oil keeps flowing, this premium disappears within a few days.")),
    Link("croissance", "petrole", 1,
         ("Quand l'économie accélère, on transporte, on voyage et on produit davantage : la demande de pétrole augmente plus vite que la production, qui met "
          "des années à suivre.",
          "When the economy speeds up, people ship, travel and produce more: demand for oil grows faster than production, which takes years to follow."),
         ("Une récession fait l'inverse, très vite : le baril a perdu plus de la moitié de son prix en 2008 et au printemps 2020.",
          "A recession does the opposite, very fast: a barrel lost more than half its price in 2008 and in spring 2020.")),
    Link("recession", "petrole", -1,
         ("Quand l'économie recule, on transporte, on voyage et on produit moins : il faut moins de pétrole, alors que les puits continuent de donner.",
          "When the economy shrinks, people ship, travel and produce less: less oil is needed, while wells keep pumping."),
         ("L'OPEP+ réduit souvent sa production pour retenir la baisse.", "OPEC+ often cuts its production to hold back the fall.")),
    Link("stocks_petrole", "petrole", -1,
         ("Des réservoirs qui se remplissent disent que l'on produit plus que l'on ne consomme. Chaque mercredi, les stocks des États-Unis surprennent le "
          "marché dans un sens ou dans l'autre.",
          "Tanks that fill up say that more is produced than consumed. Every Wednesday, US stocks surprise the market one way or the other."),
         ("Une tempête ou une grève peut fausser une semaine.", "A storm or a strike can distort one week.")),
    Link("dollar", "petrole", -1,
         ("Le pétrole se paie en dollars : quand le dollar monte, il coûte plus cher à tous les autres pays, qui en achètent moins.",
          "Oil is paid for in dollars: when the dollar rises, it costs more for every other country, and they buy less."),
         ("Depuis que les États-Unis en exportent, la relation s'est affaiblie, et parfois inversée.",
          "Since the United States became an exporter, the link has weakened, and sometimes reversed.")),
    Link("froid", "gaz", 1,
         ("Le gaz chauffe les maisons et se stocke mal : une vague de froid vide les réserves en quelques jours, et les acheteurs se disputent ce qui reste.",
          "Gas heats homes and is hard to store: a cold spell empties reserves in a few days, and buyers fight over what is left."),
         ("Si les réserves sont pleines à l'automne, un hiver froid le fait à peine monter.",
          "If storage is full in autumn, a cold winter barely lifts it.")),
    Link("petrole", "essence", 1,
         ("L'essence et le fioul sont du pétrole raffiné : le brut est la plus grande part de leur coût.",
          "Petrol and heating oil are refined oil: crude is the largest part of their cost."),
         ("Une raffinerie arrêtée peut les faire monter alors que le brut ne bouge pas.",
          "A refinery outage can push them up while crude does not move.")),
    # ── Les métaux industriels et l'agriculture ──────────────────────────
    Link("croissance", "cuivre", 1,
         ("Le cuivre est dans tout ce que l'on construit : câbles, moteurs, bâtiments. Quand les usines et les chantiers tournent, on s'en dispute ; c'est "
          "pourquoi on le surnomme « docteur Cuivre », qui prend le pouls de l'économie.",
          "Copper is in everything we build: cables, motors, buildings. When factories and building sites are busy, everyone wants it; that is why it is "
          "nicknamed “Doctor Copper”, who takes the pulse of the economy."),
         ("Une mine qui ferme au Chili ou au Pérou le fait monter même quand l'économie ralentit.",
          "A mine that shuts in Chile or Peru lifts it even when the economy slows.")),
    Link("chine", "cuivre", 1,
         ("La Chine consomme à elle seule environ la moitié du cuivre du monde. Quand elle construit ou soutient son économie, la demande mondiale change "
          "d'un coup.",
          "China alone uses about half of the world's copper. When it builds or supports its economy, world demand changes at once."),
         ("Ses réserves publiques peuvent acheter ou vendre sans l'annoncer.", "Its state reserves can buy or sell without announcing it.")),
    Link("energie", "aluminium", 1,
         ("Fabriquer de l'aluminium demande énormément d'électricité : quand l'énergie est chère, les fonderies ferment des lignes, et le métal se fait rare.",
          "Making aluminium takes a huge amount of electricity: when energy is expensive, smelters shut lines and the metal becomes scarce."),
         ("La Chine, qui en produit plus de la moitié, peut compenser en produisant davantage.",
          "China, which makes more than half of it, can compensate by producing more.")),
    Link("secheresse", "cereales", 1,
         ("Une récolte ne se refait pas avant un an : quand la sécheresse ou le gel l'abîme, il faut se partager ce qui reste, et le prix monte jusqu'à ce que "
          "certains renoncent.",
          "A crop cannot be grown again for a year: when drought or frost damages it, what is left must be shared, and the price rises until some buyers "
          "give up."),
         ("Le marché l'anticipe : quand la pluie revient, le prix retombe souvent avant même la récolte.",
          "The market anticipates: when the rain comes back, the price often falls even before the harvest.")),
    Link("guerre", "cereales", 1,
         ("La Russie et l'Ukraine vendent à elles deux plus d'un quart du blé exporté dans le monde : quand la guerre bloque leurs ports, les pays acheteurs se "
          "disputent le reste.",
          "Russia and Ukraine together sell more than a quarter of the world's exported wheat: when war blocks their ports, buying countries fight over the "
          "rest."),
         ("Dès qu'une route s'ouvre, le prix retombe : le blé a rendu toute sa hausse pendant l'été 2022.",
          "As soon as a route opens, the price falls back: wheat gave up its whole rise over the summer of 2022.")),
    Link("petrole", "cereales", 1,
         ("Une partie du maïs, du sucre et des huiles devient du carburant, et l'agriculture consomme beaucoup d'énergie et d'engrais : un pétrole cher "
          "augmente à la fois la demande et le coût des récoltes.",
          "Part of the maize, sugar and vegetable oils becomes fuel, and farming uses a lot of energy and fertiliser: expensive oil raises both the demand "
          "for crops and their cost."),
         ("Une récolte record efface cet effet.", "A record harvest wipes out this effect.")),
    Link("secheresse", "cacao", 1,
         ("La Côte d'Ivoire et le Ghana donnent à eux deux plus de la moitié du cacao du monde : une sécheresse, trop de pluie ou une maladie des arbres y réduit "
          "la récolte, et aucun autre pays ne peut la remplacer vite.",
          "Ivory Coast and Ghana together grow more than half of the world's cocoa: a drought, too much rain or a tree disease cuts the crop there, and no other "
          "country can replace it quickly."),
         ("Un prix trop haut fait mettre moins de cacao dans le chocolat : après son record de la fin de 2024, il a perdu plus de la moitié de sa valeur en un an.",
          "Too high a price means less cocoa in chocolate: after its record at the end of 2024, it lost more than half its value within a year.")),
    Link("gel_bresil", "cafe", 1,
         ("Le Brésil donne environ un tiers du café du monde. Un gel y brûle les arbres, qui mettent deux à trois ans à redonner des grains : le marché manque de "
          "café pour longtemps.",
          "Brazil grows about a third of the world's coffee. A frost there burns the trees, which take two to three years to bear again: the market is short "
          "of coffee for a long time."),
         ("L'alerte suffit à faire monter le prix ; si le gel n'arrive pas, il retombe aussitôt.",
          "The warning alone lifts the price; if the frost does not come, it falls back at once.")),
    Link("dollar", "matieres", -1,
         ("Presque toutes les matières premières se paient en dollars : quand il monte, elles coûtent plus cher au reste du monde, qui en achète moins. Et pour "
          "un producteur payé dans sa monnaie, vendre rapporte davantage : il vend plus.",
          "Almost all commodities are paid for in dollars: when it rises, they cost more for the rest of the world, which buys less. And for a producer paid in "
          "their own currency, selling brings in more: they sell more."),
         ("Une pénurie l'emporte sur le dollar : le blé et le gaz ont monté avec lui en 2022.",
          "A shortage outweighs the dollar: wheat and gas rose along with it in 2022.")),
    Link("croissance", "matieres", 1,
         ("Une économie qui accélère consomme plus de métaux, d'énergie et de bois, alors qu'ouvrir une mine ou un puits prend des années : les prix montent "
          "avant l'offre.",
          "An economy that speeds up uses more metals, energy and timber, while opening a mine or a well takes years: prices rise before supply does."),
         ("Des prix élevés trop longtemps font ouvrir trop de mines, puis tout baisse.",
          "Prices that stay high too long lead to too many mines, and then everything falls.")),
    # ── Les obligations et les taux ──────────────────────────────────────
    Link("taux", "obligations", -1,
         ("Une obligation verse un intérêt fixé le jour de son émission. Quand les taux montent, les nouvelles rapportent plus : l'ancienne ne se revend qu'avec "
          "un rabais. Plus son échéance est lointaine, plus elle perd.",
          "A bond pays an interest rate set on the day it is issued. When rates rise, new bonds pay more: the old one can only be sold at a discount. The "
          "further away its maturity, the more it loses."),
         ("Gardée jusqu'à l'échéance, elle rend la somme prévue : la perte n'existe que pour qui la revend avant.",
          "Held to maturity, it pays back the agreed sum: the loss only exists for those who sell before.")),
    Link("inflation", "obligations", -1,
         ("Les intérêts d'une obligation sont des sommes fixes : si tout devient plus cher, elles achètent moins. Et la banque centrale monte ses taux pour "
          "freiner l'inflation, ce qui fait baisser son prix une seconde fois.",
          "A bond's interest payments are fixed amounts: if everything becomes more expensive, they buy less. And the central bank raises rates to slow "
          "inflation, which lowers its price a second time."),
         ("Une obligation indexée sur l'inflation est faite pour y échapper.", "An inflation-linked bond is designed to avoid this.")),
    Link("peur", "obligations", 1,
         ("Quand on craint une crise, on vend des actions pour prêter aux États jugés sûrs : la demande fait monter le prix de leurs obligations et baisser leur "
          "taux. On parle de fuite vers la qualité.",
          "When people fear a crisis, they sell stocks to lend to states seen as safe: demand raises the price of their bonds and lowers their yield. This is "
          "called a flight to quality."),
         ("Si la peur vient de l'inflation ou de la dette de l'État lui-même, elles baissent avec les actions, comme en 2022.",
          "If the fear comes from inflation or from the state's own debt, they fall with stocks, as in 2022.")),
    Link("inflation", "taux", 1,
         ("La banque centrale monte ses taux quand les prix augmentent trop vite : un crédit plus cher fait acheter et investir moins, ce qui freine les prix. "
          "Et un prêteur exige plus d'intérêt si l'argent qu'on lui rendra vaut moins.",
          "The central bank raises rates when prices rise too fast: more expensive credit makes people buy and invest less, which slows prices. And a lender "
          "asks for more interest if the money paid back will be worth less."),
         ("Elle peut attendre si elle juge la hausse des prix passagère, comme en 2021.",
          "It may wait if it thinks the price rise is temporary, as in 2021.")),
    Link("chomage", "taux", -1,
         ("Quand le chômage monte, la banque centrale baisse ses taux pour que l'on emprunte, que l'on achète et que l'on embauche de nouveau. Les marchés "
          "l'anticipent dès que le chiffre est publié.",
          "When unemployment rises, the central bank cuts its rates so that people borrow, buy and hire again. Markets anticipate it as soon as the figure is "
          "published."),
         ("Si les prix montent encore trop vite, elle ne peut pas le faire : c'était le dilemme des années 1970.",
          "If prices are still rising too fast, it cannot do so: that was the dilemma of the 1970s.")),
    Link("recession", "taux", -1,
         ("Dans une récession, on emprunte moins, les prix ralentissent, et la banque centrale baisse ses taux pour relancer l'économie.",
          "In a recession, people borrow less, prices slow down, and the central bank cuts its rates to revive the economy."),
         ("Ils étaient déjà à zéro en 2009 et en 2020 : elle a alors acheté des obligations.", "They were already at zero in 2009 and 2020: it then bought bonds.")),
    Link("dette", "taux", 1,
         ("Un État qui emprunte beaucoup doit convaincre plus de prêteurs : il leur offre un taux plus élevé, d'autant plus s'ils doutent d'être remboursés.",
          "A state that borrows a lot must convince more lenders: it offers them a higher rate, all the more if they doubt they will be repaid."),
         ("Quand la banque centrale achète cette dette, le taux peut rester bas longtemps, comme au Japon.",
          "When the central bank buys that debt, the rate can stay low for a long time, as in Japan.")),
    Link("achats_bc", "obligations", 1,
         ("Quand une banque centrale achète des obligations (assouplissement quantitatif), elle crée de la monnaie pour les payer : la demande fait monter leur "
          "prix et baisser les taux longs.",
          "When a central bank buys bonds (quantitative easing), it creates money to pay for them: demand raises their price and lowers long-term rates."),
         ("Quand elle arrête, ou revend, l'effet s'inverse.", "When it stops, or sells them back, the effect reverses.")),
    # ── Les devises ──────────────────────────────────────────────────────
    Link("taux", "devise", 1,
         ("L'argent va là où il est le mieux rémunéré : quand un pays monte ses taux, on achète sa monnaie pour y placer, et cette demande la fait monter.",
          "Money goes where it is best paid: when a country raises its rates, people buy its currency to invest there, and that demand lifts it."),
         ("Si les taux montent parce que l'inflation échappe à tout contrôle, la monnaie baisse quand même, comme la livre turque.",
          "If rates rise because inflation is out of control, the currency falls anyway, like the Turkish lira.")),
    Link("inflation", "devise", -1,
         ("Une monnaie qui achète moins de choses chez elle finit par valoir moins ailleurs : avec le temps, les taux de change suivent l'écart d'inflation entre "
          "deux pays.",
          "A currency that buys less at home ends up being worth less abroad: over time, exchange rates follow the inflation gap between two countries."),
         ("Cela se vérifie sur des années ; en quelques mois, ce sont les taux d'intérêt qui commandent.",
          "This holds over years; over a few months, interest rates are in charge.")),
    Link("commerce", "devise", 1,
         ("Un pays qui vend plus à l'étranger qu'il n'y achète reçoit plus de demandes pour sa monnaie : ses clients doivent se la procurer pour le payer.",
          "A country that sells more abroad than it buys receives more demand for its currency: its customers must obtain it to pay."),
         ("Les mouvements de capitaux sont bien plus gros que le commerce, et l'emportent souvent.",
          "Capital flows are much larger than trade, and often win.")),
    Link("peur", "dollar", 1,
         ("Dans une crise, le monde entier cherche des dollars : c'est la monnaie des dettes, du commerce et des réserves, et les obligations américaines sont le "
          "placement le plus facile à revendre.",
          "In a crisis, the whole world looks for dollars: it is the currency of debts, trade and reserves, and US government bonds are the easiest investment "
          "to sell."),
         ("Si la crise vient des États-Unis eux-mêmes, il peut baisser avec leurs actions.",
          "If the crisis comes from the United States itself, it can fall along with US stocks.")),
    Link("dollar", "euro", -1,
         ("L'euro se mesure en dollars : dire que le dollar monte face à l'euro, c'est dire que l'euro baisse face au dollar. C'est le même mouvement, vu de "
          "l'autre côté.",
          "The euro is measured in dollars: saying that the dollar rises against the euro is saying that the euro falls against the dollar. It is the same move, "
          "seen from the other side."),
         ("Face à une troisième monnaie, les deux peuvent monter ensemble.", "Against a third currency, both can rise together.")),
    Link("taux", "dollar", 1,
         ("Quand la banque centrale américaine monte ses taux, placer en dollars rapporte plus qu'en euros ou en yens : l'argent du monde vient, et le dollar "
          "monte.",
          "When the US central bank raises rates, investing in dollars pays more than in euros or yen: the world's money comes in, and the dollar rises."),
         ("C'est l'écart avec les autres pays qui compte : si l'Europe monte ses taux plus vite, le dollar baisse face à l'euro.",
          "What counts is the gap with other countries: if Europe raises rates faster, the dollar falls against the euro.")),
    Link("peur", "yen", 1,
         ("Beaucoup empruntent en yens, à un taux très bas, pour placer ailleurs. Quand la peur revient, ils vendent leurs placements et rachètent des yens pour "
          "rembourser, tous en même temps.",
          "Many borrow in yen, at a very low rate, to invest elsewhere. When fear returns, they sell their investments and buy yen back to repay, all at the "
          "same time."),
         ("Si les taux américains montent en même temps, l'écart de rendement l'emporte et le yen baisse, comme en 2022.",
          "If US rates rise at the same time, the yield gap wins and the yen falls, as in 2022.")),
    Link("taux", "yen", -1,
         ("On emprunte en yens, presque sans intérêt, pour placer en dollars : quand les taux américains montent, cet écart rapporte davantage, plus de gens "
          "vendent des yens, et il baisse.",
          "People borrow in yen, at almost no interest, to invest in dollars: when US rates rise, this gap pays more, more people sell yen, and it falls."),
         ("Quand la Banque du Japon monte ses taux à son tour, l'écart se referme et le yen remonte d'un coup, comme en août 2024.",
          "When the Bank of Japan raises its own rates, the gap closes and the yen jumps back, as in August 2024.")),
    Link("petrole", "monnaies_petrole", 1,
         ("Le Canada et la Norvège vendent beaucoup de pétrole : quand il est cher, il entre plus d'argent dans le pays, et leur monnaie monte.",
          "Canada and Norway sell a lot of oil: when it is expensive, more money comes into the country, and their currency rises."),
         ("Un écart de taux avec les États-Unis peut effacer cet effet.", "A rate gap with the United States can wipe out this effect.")),
    Link("dollar", "emergents", -1,
         ("Beaucoup de pays émergents et leurs entreprises ont emprunté en dollars : quand il monte, leur dette grossit, et l'argent étranger repart vers les "
          "États-Unis.",
          "Many emerging countries and their companies have borrowed in dollars: when it rises, their debt grows, and foreign money goes back to the United "
          "States."),
         ("Ceux qui vendent des matières premières chères, ou qui ont de grosses réserves, y résistent.",
          "Those that sell expensive commodities, or hold large reserves, withstand it.")),
    Link("euro", "fcfa", 1,
         ("Le franc CFA est lié à l'euro par une parité fixe, 655,957 francs pour un euro : face au dollar, il fait exactement ce que fait l'euro.",
          "The CFA franc is tied to the euro by a fixed rate, 655.957 francs for one euro: against the dollar, it does exactly what the euro does."),
         ("Seule une décision politique change une parité ; la dernière date de janvier 1994.",
          "Only a political decision changes a fixed rate; the last one was in January 1994.")),
    # ── Les actions et les indices ───────────────────────────────────────
    Link("taux", "actions", -1,
         ("Le prix d'une action est ce que valent aujourd'hui ses bénéfices de demain. Quand les taux montent, un bénéfice lointain vaut moins, le crédit des "
          "entreprises coûte plus, et les obligations redeviennent tentantes.",
          "The price of a stock is what its future profits are worth today. When rates rise, a distant profit is worth less, companies pay more for credit, and "
          "bonds become tempting again."),
         ("Si les taux montent parce que l'économie va bien, les bénéfices montent aussi, et les actions avec eux.",
          "If rates rise because the economy is doing well, profits rise too, and stocks with them.")),
    Link("taux", "nasdaq", -1,
         ("Les entreprises technologiques promettent surtout des bénéfices lointains : quand les taux montent, ce qui sera gagné dans dix ans vaut moins "
          "aujourd'hui, et leurs cours baissent plus que les autres.",
          "Technology companies mostly promise distant profits: when rates rise, what will be earned in ten years is worth less today, and their prices fall more "
          "than others."),
         ("Celles qui gagnent déjà beaucoup d'argent y résistent : en 2023, elles ont monté malgré des taux élevés.",
          "Those that already earn a lot withstand it: in 2023 they rose despite high rates.")),
    Link("recession", "actions", -1,
         ("Une récession réduit les ventes et les bénéfices, et des entreprises ferment. Le marché n'attend pas : il baisse avant qu'elle ne commence, et remonte "
          "avant qu'elle ne finisse.",
          "A recession cuts sales and profits, and companies close. The market does not wait: it falls before it starts, and rises again before it ends."),
         ("Quand elle est annoncée, la baisse est souvent déjà faite.", "By the time it is announced, the fall is often over.")),
    Link("droits_douane", "actions", -1,
         ("Une taxe sur les importations renchérit les pièces et les produits : les marges des entreprises se réduisent, les clients achètent moins, et les autres "
          "pays répondent par leurs propres taxes.",
          "A tax on imports makes parts and products more expensive: company margins shrink, customers buy less, and other countries answer with their own taxes."),
         ("C'est la surprise qui compte : la taxe suspendue, tout remonte aussitôt, comme en avril 2025.",
          "What counts is the surprise: once the tax is suspended, everything rises at once, as in April 2025.")),
    Link("benefices", "actions", 1,
         ("Une action est une part d'entreprise : quand ses bénéfices dépassent ce que l'on attendait, chaque part donne droit à plus, et l'on accepte de la payer "
          "plus cher.",
          "A stock is a share of a company: when its profits beat what was expected, each share is entitled to more, and people agree to pay more for it."),
         ("C'est la surprise qui compte : un bon résultat déjà attendu peut faire baisser le cours.",
          "What counts is the surprise: a good result that was already expected can make the price fall.")),
    Link("croissance", "actions", 1,
         ("Quand l'économie accélère, les entreprises vendent plus et gagnent plus : le marché paie ces bénéfices d'avance, souvent six mois avant qu'ils "
          "n'arrivent.",
          "When the economy speeds up, companies sell more and earn more: the market pays for those profits in advance, often six months before they arrive."),
         ("Une bonne nouvelle pour l'économie peut faire baisser les actions si elle annonce des taux plus hauts.",
          "Good news for the economy can make stocks fall if it means higher rates.")),
    Link("peur", "actions", -1,
         ("Quand la peur monte, on vend ce qui peut perdre beaucoup, à commencer par les actions. L'indice VIX, qui mesure les secousses attendues, monte presque "
          "toujours quand elles baissent.",
          "When fear rises, people sell what can lose a lot, starting with stocks. The VIX index, which measures expected swings, almost always rises when they "
          "fall."),
         ("Une peur extrême a souvent marqué un point bas, mais personne ne sait le dire sur le moment.",
          "Extreme fear has often marked a low, but nobody can tell at the time.")),
    Link("inflation", "actions", -1,
         ("Une forte inflation fait monter les taux et rogne les marges : les salaires et les matières coûtent plus avant que l'entreprise n'ait pu monter ses "
          "prix.",
          "High inflation pushes rates up and eats into margins: wages and materials cost more before the company can raise its prices."),
         ("Une inflation faible et stable leur convient ; et une marque forte peut monter ses prix sans perdre ses clients.",
          "Low and stable inflation suits them; and a strong brand can raise its prices without losing customers.")),
    Link("rachats", "actions", 1,
         ("Une entreprise qui rachète ses propres actions les annule : le même bénéfice se partage entre moins de parts, et chacune vaut plus.",
          "A company that buys back its own shares cancels them: the same profit is split between fewer shares, and each one is worth more."),
         ("Rachetées trop cher, ou à crédit, elles affaiblissent l'entreprise.", "Bought back at too high a price, or on credit, they weaken the company.")),
    Link("dividende", "actions", -1,
         ("Le jour où l'action se négocie sans son dividende, son cours baisse d'à peu près autant : l'argent versé n'est plus dans l'entreprise. Vous ne perdez "
          "rien, vous l'avez reçu.",
          "On the day a stock trades without its dividend, its price falls by about as much: the money paid out is no longer in the company. You lose nothing, "
          "you have received it."),
         ("Les mouvements du jour cachent souvent cette baisse quand le dividende est petit.",
          "The day's moves often hide this drop when the dividend is small.")),
    Link("petrole", "actions_petrole", 1,
         ("Une compagnie pétrolière vend à peu près la même quantité quel que soit le prix : chaque dollar de plus par baril est presque entièrement du bénéfice.",
          "An oil company sells about the same volume whatever the price: each extra dollar per barrel is almost entirely profit."),
         ("Pour une compagnie aérienne, c'est l'inverse : le carburant est l'une de ses premières dépenses.",
          "For an airline, it is the opposite: fuel is one of its largest expenses.")),
    Link("taux", "banques", 1,
         ("Une banque emprunte à court terme et prête à long terme : quand les taux montent, elle relève ses prêts plus vite que ce qu'elle verse sur les dépôts, "
          "et sa marge augmente.",
          "A bank borrows short term and lends long term: when rates rise, it raises its loans faster than what it pays on deposits, and its margin grows."),
         ("Une hausse trop brutale fait perdre leur valeur aux obligations qu'elle détient : c'est ce qui a emporté la Silicon Valley Bank en mars 2023.",
          "Too sharp a rise cuts the value of the bonds it holds: that is what brought down Silicon Valley Bank in March 2023.")),
    Link("obligations", "banques", 1,
         ("Une banque place une bonne part des dépôts en obligations. Quand leur prix baisse, cette réserve vaut moins ; si ses clients retirent leur argent, "
          "elle doit les revendre à perte.",
          "A bank puts a good part of its deposits in bonds. When their price falls, that reserve is worth less; if its customers withdraw their money, it has "
          "to sell them at a loss."),
         ("Tant que les clients restent, la perte n'est que sur le papier : gardées jusqu'à l'échéance, ces obligations rendent la somme prévue.",
          "As long as customers stay, the loss is only on paper: held to maturity, these bonds pay back the sum expected."), way=-1),
    Link("devise", "indice_exportateur", -1,
         ("Les grandes entreprises du Japon, d'Allemagne ou de Londres vendent surtout à l'étranger : quand leur monnaie baisse, leurs ventes en dollars valent "
          "plus une fois converties, et leur indice monte.",
          "The large companies of Japan, Germany or London sell mostly abroad: when their currency falls, their dollar sales are worth more once converted, and "
          "their index rises."),
         ("Une monnaie qui s'effondre fait fuir les investisseurs étrangers, et l'indice baisse avec elle.",
          "A currency that collapses drives foreign investors away, and the index falls with it."), way=-1),
    # ── Les cryptos ──────────────────────────────────────────────────────
    Link("taux", "bitcoin", -1,
         ("Le bitcoin ne verse aucun intérêt et reste un pari risqué : quand les taux baissent, l'argent est moins bien payé ailleurs, le crédit est plus facile, et "
          "une partie va vers ce qui peut rapporter beaucoup.",
          "Bitcoin pays no interest and remains a risky bet: when rates fall, money earns less elsewhere, credit is easier, and part of it goes to what can "
          "return a lot."),
         ("Ses crises internes (Terra et FTX en 2022) pèsent plus que les taux.",
          "Its own crises (Terra and FTX in 2022) weigh more than rates."), way=-1),
    Link("nasdaq", "bitcoin", 1,
         ("Depuis 2020, les mêmes investisseurs tiennent des actions technologiques et des bitcoins : quand ils veulent moins de risque, ils vendent les deux.",
          "Since 2020, the same investors have held technology stocks and bitcoin: when they want less risk, they sell both."),
         ("Avant 2020, la relation était presque nulle, et elle change d'une année à l'autre.",
          "Before 2020 the link was almost nil, and it changes from one year to the next."), way=-1),
    Link("peur", "bitcoin", -1,
         ("Quand la peur monte, on vend d'abord ce qui est le plus risqué et le plus facile à vendre : le bitcoin s'échange jour et nuit, fins de semaine comprises.",
          "When fear rises, people first sell what is riskiest and easiest to sell: bitcoin trades day and night, weekends included."),
         ("Une exception : en mars 2023, des banques américaines faisaient faillite, et il a monté, pris pour un abri.",
          "One exception: in March 2023 US banks were failing, and it rose, seen as a shelter.")),
    Link("dollar", "bitcoin", -1,
         ("Le bitcoin s'achète surtout en dollars ou en jetons qui le copient (USDT) : un dollar qui monte annonce un argent plus rare et plus cher, et l'on prend "
          "moins de risques.",
          "Bitcoin is mostly bought in dollars or in tokens that copy it (USDT): a rising dollar signals scarcer and more expensive money, and people take fewer "
          "risks."),
         ("La relation va et vient : certaines années, les deux montent ensemble.", "The link comes and goes: in some years both rise together.")),
    Link("halving", "bitcoin", 1,
         ("Tous les quatre ans environ, la récompense des mineurs est divisée par deux : il arrive deux fois moins de bitcoins neufs. À demande égale, le prix "
          "devrait monter.",
          "About every four years, the miners' reward is cut in half: half as many new bitcoins arrive. With the same demand, the price should rise."),
         ("Il n'y en a eu que quatre (2012, 2016, 2020, 2024) : c'est trop peu pour prouver quoi que ce soit, et tout le monde en connaît la date.",
          "There have been only four (2012, 2016, 2020, 2024): too few to prove anything, and everyone knows the date."), sure=False),
    Link("flux_etf", "bitcoin", 1,
         ("Un fonds coté (ETF) qui reçoit de l'argent doit acheter de vrais bitcoins le jour même : de gros versements sont une demande de plus, bien visible.",
          "A listed fund (ETF) that receives money must buy real bitcoins the same day: large inflows are extra demand, plain to see."),
         ("L'argent vient souvent après la hausse, et repart après la baisse : il suit le cours autant qu'il le fait.",
          "The money often comes after the rise and leaves after the fall: it follows the price as much as it makes it.")),
    Link("bitcoin", "altcoins", 1,
         ("Le bitcoin est la moitié du marché et sa porte d'entrée : quand il baisse, on vend les autres cryptos en premier, parce qu'elles sont plus petites et plus "
          "risquées. Elles bougent donc dans le même sens, en plus fort.",
          "Bitcoin is half of the market and its front door: when it falls, people sell the other cryptos first, because they are smaller and riskier. So they move "
          "the same way, but more."),
         ("Une nouvelle propre à l'une d'elles peut l'en détacher quelques jours.", "News about one of them can set it apart for a few days."), way=-1),
    Link("inflation", "bitcoin", 1,
         ("Il n'y aura jamais plus de 21 millions de bitcoins, alors qu'une monnaie peut être créée sans limite : quand les prix montent, il devrait garder sa "
          "valeur mieux qu'elle.",
          "There will never be more than 21 million bitcoins, while a currency can be created without limit: when prices rise, it should keep its value better."),
         ("En 2022, l'inflation américaine a dépassé 9 % et le bitcoin a perdu près des deux tiers de sa valeur : les taux relevés contre l'inflation ont pesé "
          "bien plus que sa rareté.",
          "In 2022, US inflation went above 9% and bitcoin lost nearly two thirds of its value: the rates raised against inflation weighed far more than its "
          "scarcity."), sure=False),
    Link("levier", "cryptos", -1,
         ("Beaucoup y jouent avec de l'argent emprunté : quand le prix baisse, les plateformes vendent de force leurs positions, ce qui le fait baisser encore, et "
          "ainsi de suite.",
          "Many people there bet with borrowed money: when the price falls, platforms sell their positions by force, which pushes it down further, and so on."),
         ("Dans l'autre sens, ceux qui parient à la baisse sont rachetés de force, et la hausse s'emballe.",
          "The other way round, those betting on a fall are bought out by force, and the rise runs away.")),
    Link("faillites", "cryptos", -1,
         ("Quand une grande plateforme fait faillite ou se fait pirater, ses clients perdent tout, les autres retirent leur argent, et les fonds qui y étaient "
          "vendent ce qui leur reste.",
          "When a large platform goes bankrupt or is hacked, its customers lose everything, others withdraw their money, and the funds that were there sell what "
          "they have left."),
         ("Les creux de 2014 et de 2022 sont venus de là ; ils ont duré plus d'un an.",
          "The lows of 2014 and 2022 came from this; they lasted more than a year.")),
    # ── L'économie ───────────────────────────────────────────────────────
    Link("taux", "inflation", -1,
         ("Des taux plus hauts rendent le crédit plus cher : on achète et on investit moins, les entreprises trouvent moins de clients et cessent de monter leurs "
          "prix.",
          "Higher rates make credit more expensive: people buy and invest less, companies find fewer customers and stop raising their prices."),
         ("L'effet met un à deux ans à se voir, et ne peut rien contre une pénurie.",
          "The effect takes one to two years to show, and can do nothing against a shortage.")),
    Link("petrole", "inflation", 1,
         ("Le pétrole est dans le transport, le chauffage, les engrais et les plastiques : quand il monte, presque tout finit par coûter plus cher.",
          "Oil is in transport, heating, fertiliser and plastics: when it rises, almost everything ends up costing more."),
         ("L'économie d'aujourd'hui en consomme moins qu'en 1973 : l'effet est plus faible, et souvent passager.",
          "Today's economy uses less of it than in 1973: the effect is weaker, and often temporary.")),
    Link("droits_douane", "inflation", 1,
         ("L'importateur paie la taxe, puis en fait passer une partie dans ses prix ; les fabricants du pays, moins concurrencés, montent les leurs.",
          "The importer pays the tax, then passes part of it on in its prices; domestic makers, facing less competition, raise theirs."),
         ("C'est une hausse d'une seule fois, si les salaires ne suivent pas.", "It is a one-off rise, if wages do not follow.")),
    Link("masse_monetaire", "inflation", 1,
         ("Si la monnaie augmente plus vite que ce qu'il y a à acheter, plus d'argent court après les mêmes biens, et les prix montent.",
          "If money grows faster than what there is to buy, more money chases the same goods, and prices rise."),
         ("L'argent créé peut rester dans les banques ou gonfler le prix des actions et des maisons sans toucher celui du pain, comme entre 2009 et 2019.",
          "The money created can stay in banks or inflate the price of stocks and houses without touching the price of bread, as between 2009 and 2019.")),
    Link("devise", "inflation", -1,
         ("Quand la monnaie d'un pays baisse, tout ce qu'il importe coûte plus cher : le carburant, le blé, les médicaments, puis le reste.",
          "When a country's currency falls, everything it imports costs more: fuel, wheat, medicines, then the rest."),
         ("Un grand pays qui importe peu, comme les États-Unis, le ressent à peine.",
          "A large country that imports little, like the United States, hardly feels it."), way=-1),
    Link("taux", "croissance", -1,
         ("Des taux plus hauts font renoncer à des maisons, des machines et des voitures achetées à crédit : ces dépenses manquent à ceux qui les produisent.",
          "Higher rates make people give up houses, machines and cars bought on credit: that spending is missed by those who make them."),
         ("Une économie peu endettée, ou soutenue par l'État, ralentit à peine, comme les États-Unis en 2023.",
          "An economy with little debt, or supported by the state, hardly slows, like the United States in 2023.")),
    Link("courbe_inversee", "recession", 1,
         ("Quand prêter pour deux ans rapporte plus que pour dix, c'est que les prêteurs attendent une baisse des taux, donc un ralentissement. Et les banques, qui "
          "gagnent moins, prêtent moins.",
          "When lending for two years pays more than for ten, lenders expect rates to fall, hence a slowdown. And banks, which earn less, lend less."),
         ("Le signal arrive six à vingt-quatre mois trop tôt, et celui de 2022 n'a été suivi d'aucune récession aux États-Unis dans les deux ans.",
          "The signal comes six to twenty-four months early, and the one of 2022 was not followed by a US recession within two years."), sure=False),
    Link("taux", "immobilier", -1,
         ("Une maison s'achète à crédit : quand le taux passe de 1 à 4 %, la même mensualité emprunte environ un quart de moins, et les vendeurs doivent "
          "baisser leur prix ou attendre.",
          "A house is bought on credit: when the rate goes from 1 to 4%, the same monthly payment borrows about a quarter less, and sellers must lower their price "
          "or wait."),
         ("Quand il manque des logements, ce sont surtout les ventes qui baissent, pas les prix.",
          "When homes are in short supply, it is mostly sales that fall, not prices.")),
    Link("chomage", "inflation", -1,
         ("Quand presque tout le monde travaille, les entreprises se disputent les salariés et augmentent les salaires, puis leurs prix. C'est la courbe de "
          "Phillips.",
          "When almost everyone has a job, companies compete for workers and raise wages, then their prices. This is the Phillips curve."),
         ("La relation s'est beaucoup affaiblie depuis les années 1990, et la stagflation des années 1970 la contredit.",
          "The link has weakened a lot since the 1990s, and the stagflation of the 1970s contradicts it."), way=-1),
)
