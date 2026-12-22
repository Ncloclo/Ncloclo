# L'analyste des matières premières (prompt système TrendGuard v1.2)

Le prompt système TrendGuard v1.2, écrit par le Formateur, est rangé tel quel
dans
[`trendguard/prompts/trendguard_v1_2.md`](../trendguard/prompts/trendguard_v1_2.md)
(sections 0 à 18). Il décrit un analyste des 17 matières premières (or,
argent, platine, palladium, cuivre, aluminium, Brent, WTI, gaz naturel,
essence, fioul, blé, maïs, soja, café, sucre, coton). Le bot l'applique de
deux façons :

- **sans IA, par le code** (`trendguard/analyste.py`), chaque jour, gratuit ;
- **avec une IA**, si vous l'activez (`trendguard/analyste_ia.py`) : le prompt
  complet lui est envoyé, avec les données et la mémoire du bot.

Information seulement : aucun ordre sur ces marchés, et rien de ce que fait
l'analyste ne change la règle du bot, ses risques ni ses ordres.

## Sans IA : la méthode du prompt, appliquée par le code

Chaque jour, après la lecture des cours (Yahoo Finance, depuis 2015), pour
chaque marché :

1. **Contrôle des données** : fraîcheur, trous, variations aberrantes
   (changement
   d'échéance du contrat). Une donnée périmée limite le statut à
   « surveillance ».
2. **Régime** : tendance haussière ou baissière, range, volatilité haute, choc.
   Pente de la moyenne 50, efficacité du mouvement (à la place de l'ADX, faute
   de plus hauts et de plus bas), volatilité relative, choc des trois
   dernières séances.
3. **Conseil d'experts**, chacun avec un avis de −1 à +1, ses arguments et
   leur origine (`[D]` donnée, `[C]` connaissance générale) et ce qui le
   ferait changer d'avis :

   | Expert | Ce qu'il mesure |
| --- | --- |
   | technique | moyennes 50 et 200, cassure des 30 séances, RSI en range |
   | quant | momentum 12-1 mois rapporté à la volatilité, mouvement inhabituel |
   | macro | dollar (DXY) et taux à 10 ans, si la mesure confirme la fiche |
   | fondamental | marge de raffinage 3-2-1, ratios or/argent et cuivre/or, real brésilien, pétrole pour le sucre et le coton, calendrier cultural |
   | saisonnier | les 20 séances suivantes à la même date, 7 années sur 10 au moins |
   | positionnement | rapport COT de la CFTC (`cot.py`) : indice COT des gestionnaires de fonds sur 3 ans ; vote −0,3 au-dessus de 90, +0,3 sous 10, informe sans voter entre les deux ; s'abstient si le rapport a plus de 14 jours, et pour le Brent et l'aluminium (hors CFTC) |
   | climat | El Niño / La Niña, indice ONI de la NOAA (`enso.py`) : la phase et son effet habituel pour le blé, le maïs, le soja, le sucre, le café, le coton et le gaz (en saison de chauffe) ; informe sans voter, affiché dans « À surveiller » |
   | géopolitique | actualités des 3 derniers jours qui touchent le marché ; baisse la confiance, ne vote pas |

4. **Thèse, alternative, rupture** ; **probabilité** (score pondéré, plafonnée
   à 0,85, et à 0,75 sans trois familles d'arguments concordantes) ;
   **niveaux** : invalidation à 2,5 écarts moyens d'une séance, objectifs à 2
   et 3 fois le risque.
5. **Audit** : trois raisons concrètes d'avoir tort.
6. **Statut** selon l'échelle du prompt : rien sous 0,55, surveillance de 0,55
   à 0,65, alerte au-delà (seuil réglable). Un marché disputé (avis opposés de
   plus de 1,0) perd un cran de confiance.
7. **Journal** : chaque analyse devient un épisode, relu 4 semaines plus tard
   (post-mortem) : objectif ou invalidation touché d'abord, score de Brier,
   experts justes ou faux. Les poids des experts suivent leurs résultats (à
   partir de 20 par régime) ; les probabilités sont corrigées si l'analyste se
   montre trop confiant (à partir de 30 épisodes notés).
8. **Prévisions d'entraînement** : chaque jour, pour chaque marché, « clôture
   plus haute dans 5 séances ? », avec sa probabilité et son taux de base,
   notée à l'échéance : score de Brier par domaine et courbe de calibration.
9. **Relations mesurées** : les relations usuelles des fiches (dollar et or,
   Brent et essence, maïs et blé…) sont mesurées sur 60 séances ; une relation
   que la mesure contredit est signalée, et le macro-économiste l'ignore.
10. **Lacunes** : données qui manquent souvent, relations contredites, experts
   en échec, pour guider l'auto-formation.

Où le voir : la page « Analyste » du panneau (menu Veille et analyses),
Rachelle (« que penses-tu de l'or ? », « et le café ? »), et la commande :

```bash
python trendguard_bot.py analyste          # l'analyse du moment, sans rien garder
python trendguard_bot.py analyste lire     # l'analyse du jour, gardée dans la mémoire
python trendguard_bot.py analyste cafe     # le rapport d'un marché (format du prompt, §9.2)
```

## Avec une IA : le prompt complet

La partie IA suit la boucle de l'annexe développeur du prompt :

- le noyau (sections 0 à 9, 12 et 13) part à chaque appel, plus les sections de
  la tâche (annexe E) : environ 26 000 à 39 000 caractères ;
- le code remplit la section 0 : données mesurées par l'analyste, actualités,
  mémoire, scorecards, lacunes, prévisions notées, vos règles ;
- jusqu'à trois tours : l'IA peut demander des outils (`<demande_outil>`),
  exécutés entre deux tours, dans la limite de 8 par tâche :
  - `interroger_llm` : une autre IA configurée, avec le gabarit du prompt
    (§15.3) ;
  - `lire_page` : seulement un site de la liste blanche du bot, en HTTPS ;
  - le prompt complet n'est écrit que par une IA en ligne : un modèle local
    (Ollama, Llama 3.1) n'en lit que 4 096 jetons sur environ 15 000 et
    mettrait une dizaine de minutes par tour sur ce PC sans carte graphique
    (mesuré le 20/12/2026) ; il répond seulement aux questions courtes ;
  - `recherche_web` : seulement si une IA qui cherche sur le web est configurée
    (Claude, par l'outil de recherche d'Anthropic, 5 recherches au plus par
    question, sources ajoutées au résultat ; ou Perplexity) ;
- la mémoire écrite par l'IA (`<memoire_a_ecrire>`) est contrôlée : type
  connu, aucun secret, savoir appris seul en statut « test » avec une fiabilité
  plafonnée à 0,6 ; ses prévisions munies d'un champ `verification` sont notées
  par le code ;
- le prompt est enregistré dans le socle des IA (`analyste` 1.2.0) : s'il est
  modifié sans nouvelle version, l'IA n'est pas appelée.

Tâches du jour (annexe D) : une analyse chaque jour, la synthèse le lundi,
l'auto-formation le mercredi, l'innovation le vendredi, l'examen le 1er du mois.

Pour l'activer, dans `.env` :

```text
TG_ANALYSTE_IA=true          # rien ne part sans ce réglage
TG_ANALYSTE_IA_APPELS=4      # appels de l'IA par jour, au plus
```

et une IA : une clé (`python trendguard_bot.py watch set-key claude`, payant à
l'usage) ou un modèle local gratuit (`TG_LLM_LOCAL_URL`, par exemple Ollama ;
lent sans carte graphique). État : `python trendguard_bot.py analyste ia`.

Vos règles (section 12, elles priment sur tout) et les consignes du Formateur
(section 11) s'écrivent dans deux fichiers de ce PC, jamais envoyés ailleurs
qu'à l'IA choisie :

- `data_analyste/regles_proprietaire.md` ;
- `data_analyste/consignes_formateur.md`, blocs `[CONSIGNE FORMATEUR]` …
  `[/CONSIGNE]`.

## Ce qui manque encore

- **Positionnement, fait le 20/12/2026** : le rapport COT de la CFTC (API
  publique `publicreporting.cftc.gov`, gratuite, sans clé) est lu une fois par
  jour par le noyau de savoir, contrat par contrat (un contrat en panne
  n'empêche pas les autres) ; `python trendguard_bot.py cot` montre les
  positions, `cot lire` relit. Le poids de l'expert suit ses résultats notés,
  comme les autres ; il ne touche jamais à la règle du bot.
- **Climat, fait le 20/12/2026** : l'oscillation ENSO (prompt §5, §8 et
  annexe F) est lue une fois par semaine dans l'indice ONI de la NOAA
  (domaine public, sans clé) ; définition de la NOAA (cinq trimestres au-delà
  de ±0,5 °C). L'expert climat rappelle la phase et son effet habituel sur
  l'offre, sans voter : cet effet n'est pas mesuré par le bot, et il peut être
  déjà dans le prix. `python trendguard_bot.py enso` montre la phase, `enso
  lire` relit. Premier relevé : El Niño très fort (ONI +2,73 °C, sept.-nov.
  2026).
- **Commande et cycle quotidien** : `analyste <marché>` lit maintenant les
  mêmes données que le cycle quotidien du bot (actualités, calendrier, COT,
  ENSO) ; elle les ignorait.
- **Fondamentaux physiques** : stocks EIA, bilans USDA, courbe des futures
  (contango ou déport) : il faut des clés gratuites (EIA, USDA) ou d'autres
  sources.
- **Plus hauts et plus bas** : seules les clôtures sont gardées ; l'efficacité
  du mouvement remplace l'ADX, l'écart moyen des clôtures remplace l'ATR.
- **Croyances, graphe causal, laboratoire, programme de recherche** (section
  18) :
  tenus par l'IA quand elle est activée ; le code garde ce qu'elle écrit, et
  mesure lui-même les relations entre marchés.

Le bot ne présente aucune analyse comme une garantie : chaque probabilité est
notée à son échéance, et son bilan s'affiche à côté.

## Annexe développeur du prompt (texte d'origine)

Annexe du prompt TrendGuard v1.2 fourni par le Formateur, gardée telle quelle.
Elle n'est jamais envoyée au modèle : `trendguard/prompts/trendguard_v1_2.md`
s'arrête à la section 18. Ce que le code en applique est décrit plus haut.

### A. Boucle d'orchestration (pseudo-code Python)
```python
import json

def executer_tache(contexte, budget=8, tours_max=3):
    contexte["BUDGET_OUTILS"] = budget
    contexte["RESULTATS_OUTILS"] = ""
    for _ in range(tours_max):
        reponse = appeler_llm(systeme=remplir(PROMPT, contexte), message=contexte["DEMANDE"])
        demandes = extraire_bloc_json(reponse, "demande_outil")   # None si absent
        if not demandes or budget <= 0:
            break
        demandes = demandes[:budget]
        resultats = executer_en_parallele(demandes)   # recherche_web / lire_page / interroger_llm
        budget -= len(demandes)
        contexte["BUDGET_OUTILS"] = budget
        contexte["RESULTATS_OUTILS"] = json.dumps(resultats, ensure_ascii=False)
    else:
        # tours épuisés : on force une réponse finale sans outils
        contexte["BUDGET_OUTILS"] = 0
        reponse = appeler_llm(systeme=remplir(PROMPT, contexte), message=contexte["DEMANDE"])
    enregistrer_memoire(extraire_bloc_json(reponse, "memoire_a_ecrire") or [])
    return reponse
```

### B. Outils à brancher
- **recherche_web** : une API de recherche (Brave Search, Tavily, SerpAPI, Bing…). Renvoie titre, URL, date et extrait.
- **lire_page** : téléchargement de la page, puis extraction du texte principal (par exemple avec `trafilatura`). Coupe à environ 8 000 caractères avant de l'injecter.
- **interroger_llm** : une fonction par fournisseur (Anthropic, OpenAI, Google, Mistral…). Toutes envoient le gabarit 15.3 et renvoient le JSON reçu, plus le nom du modèle.

### C. Sécurité côté code
- Les clés d'API restent dans `.env` et ne sont **jamais** injectées dans le prompt.
- Avant l'envoi, filtre chaque requête sortante (recherche ou question à une IA) pour bloquer tout ce qui ressemble à une clé, un mot de passe ou un identifiant.
- Journalise chaque appel d'outil : coût, durée, résultat.
- Valide chaque JSON reçu contre son schéma. Rejette et relance si le JSON est mal formé.

### D. Tâches planifiées conseillées
| Tâche | Fréquence |
|---|---|
| `post_mortem` | Quotidienne |
| `auto_formation` (1 à 3 lacunes) | Quotidienne |
| `entrainement` (5 à 20 micro-prévisions, puis notation des précédentes) | Quotidienne |
| `innovation` | Hebdomadaire |
| `recherche` (programme de recherche, section 18.8) | Hebdomadaire |
| `rapport` (synthèse + mise à jour des théories de marché) | Hebdomadaire |
| `examen` (jury externe, un domaine à la fois) | Mensuelle |

### E. Taille du prompt
Le prompt complet fait environ 17 000 tokens. Pour réduire le coût, envoie le **noyau** (sections 0 à 9 et 12 à 13) à chaque appel, et ajoute seulement les sections dont la tâche a besoin :
| Tâche | Sections à ajouter |
|---|---|
| `formation` | 11 |
| `post_mortem` | 10 |
| `auto_formation` | 14, 15, 16 |
| `innovation` | 17, 15, 16, 18.4 à 18.6 |
| `question` avec outils | 15, 16 |
| `entrainement` | 18.1 à 18.3 |
| `recherche` | 18.5 à 18.8, 15, 16 |
| `examen` | 18.9, 18.10, 15, 16 |
| `analyse`, `alerte` | ajouter 18.2, 18.4 et 18.5 pour une analyse plus profonde |

### F. Sources de données gratuites pour nourrir le bot
Le bot devient expert surtout grâce à des **données réelles** sur lesquelles il est noté, pas seulement grâce à des textes :
| Source | Contenu |
|---|---|
| API de l'EIA | Stocks, production et consommation d'énergie aux États-Unis (clé gratuite) |
| USDA : NASS Quick Stats et FAS PSD | Production, stocks, bilans agricoles mondiaux |
| CFTC, rapports COT | Positionnement hebdomadaire par catégorie d'acteurs |
| FRED (Réserve fédérale de Saint-Louis) | Taux, inflation, dollar, séries macro (clé gratuite) |
| Banque mondiale, *Pink Sheet* | Prix mensuels historiques des matières premières |
| NOAA | Météo et climat, indices ENSO |

Vérifie les conditions d'utilisation de chaque source avant de l'automatiser.
