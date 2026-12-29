# Décisions

Une entrée par décision importante : date, choix, raison, alternatives écartées.

## 2026-12-26 — Initialisation
- **Choix** : Python 3.11, environnement géré par `uv`, code dans `src/earnings_signal`, `ruff` et `pytest`.
- **Pourquoi** : installation reproductible en une commande grâce à `uv.lock`.
- **Hypothèses à confirmer** : README et code en anglais, documents de travail en français ; dépendances de calcul ajoutées seulement quand une étape en a besoin.

## 2026-12-26 — Premières mesures de couverture (préliminaires)
Mesures exploratoires, à reproduire par un script du dépôt avant toute publication.
Rapprochement par ticker seulement, sans correction des changements de nom.

| Année | Membres listés (hanshof) | Part ayant une conférence dans le trimestre |
| --- | --- | --- |
| 2008 | 445 | 66 % |
| 2009 | 444 | 70 % |
| 2010 | 446 | 63 % |
| 2011 | 448 | 75 % |
| 2015 | 467 | 82 % |
| 2019 | 497 | 92 % |
| 2024 | 503 | 97 % |

- Sur 801 tickers membres entre 2008 et 2024, 160 n'ont aucune transcription sous ce ticker. Certains sont des changements de nom (FB, ANTM), d'autres de vraies disparitions (Lehman, Washington Mutual, Bear Stearns).
- `hanshof` liste environ 445 membres en 2008 au lieu de 500 : la source de composition est incomplète. Dernier commit : août 2025.
- `index-constitution` déclare sa composition du S&P 500 fiable à partir de 2016 seulement (`metadata/indices.csv`).
- Heures des conférences : concentrées entre 8 h et 12 h, puis 16 h et 17 h, ce qui semblait compatible avec l'heure de New York (corrigé ensuite : voir l'entrée « Alignement »). 246 conférences sont enregistrées entre 0 h et 1 h, probablement sans heure réelle.

## 2026-12-26 — Période et orientation
- **Choix** : la période commence en 2011 (développement 2011 à 2019, test final 2020 à 2024 inchangé).
- **Pourquoi** : seulement 63 à 70 % des membres listés ont une conférence dans le trimestre entre 2008 et 2010, contre 75 % en 2011 et plus ensuite.
- **Orientation** : le projet vise un poste en gestion d'actifs. Le signal (construction et test) et le portefeuille (contraintes, coûts, comparaison avec et sans signal) ont la même importance.

## 2026-12-26 — Source des cours : Tiingo (offre gratuite)
- **Choix** : cours quotidiens Tiingo, téléchargés par `src/earnings_signal/prices.py`, de 2010 à mi-2025 (une année avant l'étude pour estimer le risque, six mois après pour mesurer les derniers rendements).
- **Pourquoi** : gratuit et couvre une grande partie des sociétés retirées de la cote. Yahoo Finance n'en servait aucune sur 19 testées.
- **Univers** : union des deux sources de composition, figées à un commit précis, soit 815 tickers sur 2011-2024. 736 ont des cours, 79 n'en ont pas sous ce ticker (sociétés disparues ou anciens noms).
- **Couverture par date** : 85 à 88 % des membres en 2011, 91 % en 2015, 93 à 97 % en 2019, 98 à 99 % en 2024, selon la source de composition.
- **Biais restant à publier** : quand un ticker est réattribué, Tiingo ne sert plus que le nouveau détenteur, société ou ETF (SNDK, APC, EMC). Des faillites manquent aussi (SIVB, FRC).
- **Contraintes** : 500 tickers par mois et 50 requêtes par heure ; usage personnel, aucune republication des cours.
- **Cours figés** : après un rachat, Tiingo répète parfois le dernier prix sans volume (256 jours pour MHS). Lire les cours avec `load_prices`, qui coupe ces lignes, jamais directement dans `data/raw/prices`.
- **Écartés** : Yahoo Finance (sociétés disparues absentes, tickers réattribués). CRSP via WRDS reste préférable si un accès se confirme.
- **À faire** : contrôler que la série servie correspond bien à la société membre de l'indice, et rattacher les anciens tickers aux nouveaux (FB, ANTM).

## 2026-12-26 — Transcriptions : découpage et rôles
- **Choix** : découper nous-mêmes le texte brut (`transcripts.py`) et ignorer le découpage fourni (`structured_content`).
- **Pourquoi** : le découpage fourni perd plus de 20 % du texte dans 4,6 % des conférences, et 17 % en 2024. Détails dans `docs/data_quality.md`.
- **Plan du signal, validé** : dictionnaire Loughran-McDonald, FinBERT, puis changement de ton d'une conférence à l'autre ; discours préparé et réponses de la direction notés séparément ; propos des analystes exclus du ton de la direction.
- **Heure des conférences** : non fiable, donc jamais utilisée (voir l'entrée « Alignement »).
- **Dépendances ajoutées** : `pandas` et `pyarrow`.

## 2026-12-26 — Premier score de ton
- **Choix** : dictionnaire Loughran-McDonald limité aux mots connus avant 2011, appliqué aux propos de la direction. Définition, contrôles et journal des variantes dans `docs/signal.md`.
- **Pourquoi** : simple, explicable, sans mémoire de modèle ; les règles ont été fixées à partir des textes, avant de regarder les rendements.
- **Règle à appliquer** : comparer les entreprises entre elles à une même date, car le niveau moyen du ton varie beaucoup dans le temps.
- **À trouver** : une source de secteurs qui couvre aussi les anciens membres de l'indice.

## 2026-12-26 — Alignement des conférences et des cours
- **Choix** : J est le jour de la conférence, ou la séance suivante. Réaction de la clôture de J-1 à celle de J+1, puis rendement à prédire sur 60 séances à partir de la clôture de J+1 (`events.py`).
- **Pourquoi 60 séances** : la mesure s'arrête juste avant l'annonce suivante, qui tombe en général 63 séances plus tard.
- **Heure ignorée** : sur un premier échantillon de 9 sociétés, les volumes suggèrent des heures UTC, au moins en partie. La réaction couvre J et J+1 dans tous les cas.
- **Test final protégé** : les rendements à partir de 2020 sont masqués par défaut. Les conférences de fin 2019 dont la mesure déborde sur 2020 (474) sont exclues du développement, sinon le krach de mars 2020 y entrerait.
- **Appartenance à l'indice** : une société est membre si l'une des deux sources la liste ce jour-là. Les deux s'accordent pour environ 96 % des conférences concernées.
- **Société radiée pendant la mesure** : son rendement et celui de l'indice s'arrêtent à son dernier jour de cotation.
- **Textes répétés** : une seule ligne par texte, l'action la plus échangée (GOOGL ou GOOG, Exelon plutôt que Pepco).

## 2026-12-26 — FinBERT sur Google Colab
- **Choix** : `ProsusAI/finbert`, version figée, calculé sur un GPU Colab avec `notebooks/finbert_colab.ipynb`.
- **Pourquoi** : environ 10 millions de phrases à lire. Le processeur local en traite environ 18 par seconde, soit près d'une semaine.
- **Dépendances** : `torch` et `transformers` ne sont pas ajoutés au projet, car seul le notebook en a besoin et Colab les fournit.
- **Licence** : usage non commercial uniquement (CC BY-NC-SA 4.0).

## 2026-12-27 — Test du signal
- **Choix** : comparer les entreprises entre elles dans chaque trimestre (`evaluation.py`). Mesure principale : la corrélation de rang entre le score et le rendement qui suit, une fois la réaction immédiate prise en compte.
- **Pourquoi** : c'est la question du cadrage, ce que le ton apporte après la réaction. La mesure est fixée avant de voir les vrais rendements.
- **Validation** : données inventées (`simulation.py`), résultats dans `docs/signal.md`. Le test donne environ 6 % de fausses alertes sans signal, et évite les pièges de la réaction et des secteurs quand on les corrige.
- **Limite** : avec 35 trimestres, un signal de 0,02 est trouvé environ une fois sur deux, et une fois sur cinq après correction pour 12 variantes.
- **À décider avant le vrai test** : la variante principale, et les facteurs à corriger en plus (secteur, performance passée, sensibilité au marché, taille).
- **Dépendance ajoutée** : `scipy`, pour les rangs et la loi de Student.

## 2026-12-28 — Hypothèse principale et facteurs, fixés avant tout rendement
- **Choix, validés par l'utilisateur** : la variante principale est le ton global du dictionnaire, jugée seule au seuil de 5 %. Les 11 autres sont secondaires, avec correction pour leur nombre.
- **Facteurs corrigés** : réaction immédiate, secteur, performance passée (un an, sans le dernier mois), sensibilité au marché, taille. Définitions dans `docs/signal.md`.
- **Pourquoi** : une seule hypothèse principale garde plus de chances de détecter un signal faible. Sans ces facteurs, on pourrait prendre pour un effet du ton le fait que l'action montait déjà.
- **Limite** : la taille est approchée par le volume échangé en dollars, faute de capitalisation historique gratuite.

## 2026-12-28 — Secteurs : anciennes versions de Wikipédia
- **Choix** : le secteur GICS vient de la liste Wikipédia des membres du S&P 500, dans la version en ligne au début de chaque trimestre (57 versions, `sectors.py`).
- **Pourquoi** : gratuit, daté, et couvre les sociétés sorties de l'indice depuis. Toutes les conférences de membres ont un secteur.
- **Changements de ticker** : reliés par l'identifiant de la SEC (CIK) indiqué dans les pages, plus 16 cas renseignés à la main.
- **Limite** : pages rédigées par des bénévoles. Une société entrée en cours de trimestre prend le secteur de la version suivante.

## 2026-12-28 — Portefeuille
- **Choix validés par l'utilisateur** : écart de suivi de 3 % par an au plus, coûts de 0,10 % (essai à 0,20 %), rééquilibrage mensuel, 10 % au plus par action (5 % au départ).
- **Réglages par défaut, à confirmer** : achats seulement, investi à 100 %, décision à la clôture de fin de mois et échange à la clôture suivante. Force supposée du signal : 0,02, jamais ajustée aux résultats.
- **Comparaison** : même optimisation avec des rendements attendus nuls (`portfolio.py`, `backtest.py`). La différence ne vient que du signal.
- **Plafond de 10 %** : proposé pour mieux suivre un indice concentré, mais les essais montrent qu'il ne change presque rien. Le portefeuille détient peu des plus grosses actions parce qu'il ne connaît pas les poids de l'indice.
- **Sans poids d'indice** : l'écart avec l'indice est la moyenne pondérée des écarts des actions, car le portefeuille est toujours investi à 100 %.
- **Validation** : données inventées (`portfolio_simulation.py`), résultats dans `docs/portfolio.md`. Elle a révélé un modèle de risque trop optimiste, corrigé avant tout usage réel.
- **Dépendance ajoutée** : `cvxpy`, pour l'optimisation sous contraintes.

## 2026-12-28 — Programme de l'étude réelle
- **Choix** : `study.py` enchaîne alignement, test du signal et portefeuille sur 2011-2019, sans réglage à l'exécution. Il refuse de démarrer s'il manque des cours.
- **Répétition** : `rehearsal.py` l'exécute sur des fichiers inventés au même format que les vrais.
- **Portefeuille de fin 2019** : la réaction aux conférences de fin 2019 est visible (elle précède 2020), mais pas le rendement qui suit.
- **Fixé avant tout résultat** : sous-périodes de trois ans ; au moins 20 conférences par trimestre pour un résultat par secteur.

## 2026-12-30 — Contrôle des noms d'entreprises
- **Choix** : comparer les noms de Tiingo avec les noms et identifiants SEC des anciennes pages Wikipédia (`names.py`). Chaque écart est tranché à la main ; l'étude refuse de démarrer s'il en reste.
- **Pourquoi** : Tiingo range les cours par ticker. Dix tickers donnaient les cours d'une autre société, dont quatre invisibles par le nom seul.
- **Piste à essayer en janvier** : demander les cours par identifiant permanent (`permaTicker`), pour retrouver des sociétés disparues. Essai fait avec LSI : refusé pour le nom, non concluant pour les cours (quota).
