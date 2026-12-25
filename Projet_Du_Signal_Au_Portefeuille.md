# Du signal au portefeuille

## Contexte

Chaque trimestre, les dirigeants des entreprises cotées commentent leurs résultats devant les analystes financiers, puis répondent à leurs questions. Ces conférences contiennent des chiffres, mais aussi un ton : confiant, prudent, évasif.

Les sociétés de gestion cherchent à exploiter ce type d'information, appelée « données alternatives », en complément des prix et des comptes. La difficulté est de prouver que l'information est utile, et qu'elle le reste une fois les contraintes et les coûts réels pris en compte.

## La question

> Le ton des dirigeants pendant les conférences de résultats contient-il une information que le marché n'a pas encore intégrée dans les prix, et cette information améliore-t-elle un vrai portefeuille ?

Elle se découpe en deux :

1. **Le signal prédit-il quelque chose ?** Les entreprises au ton favorable font-elles mieux ensuite que les autres ?
2. **Est-il exploitable ?** Un portefeuille qui l'utilise fait-il mieux que le même portefeuille sans lui, coûts compris ?

## Les étapes

1. **Données** : réunir transcriptions, cours de bourse et composition historique de l'indice, alignés par date.
2. **Signal** : attribuer un score à chaque conférence.
3. **Test du signal** : mesurer son pouvoir prédictif, seul.
4. **Portefeuille** : l'intégrer à une allocation sous contraintes, puis comparer avec et sans signal.

## Les données

### Transcriptions de conférences

- **Source** : https://huggingface.co/datasets/kurry/sp500_earnings_transcripts (copie consultée : https://huggingface.co/datasets/vessel888/sp500_earnings_transcripts)
- **Volume annoncé** : 33 362 transcriptions, 685 entreprises, de 2005 à 2025.
- **Contenu** : entreprise, trimestre, date et heure, texte complet, découpage par intervenant.
- **Limites connues** :
  - couverture faible avant 2007, année 2025 incomplète ;
  - heure donnée sans fuseau horaire ;
  - séance de questions-réponses non identifiée, rôle des intervenants non documenté ;
  - certaines transcriptions sont vides ;
  - origine des textes non précisée.
- **Usage** : licence MIT affichée, avec la mention « recherche et enseignement uniquement ». Les textes ne sont pas republiés dans le dépôt.

### Composition historique du S&P 500

- https://github.com/hanshof/sp500_constituents (depuis 1996)
- https://github.com/unliftedq/index-constitution (utilise les tickers actuels)

### Cours de bourse

- **Source à choisir.** C'est le point faible du projet : les sources gratuites couvrent mal les entreprises rachetées, en faillite ou retirées de la cote.
- **Piste prioritaire** : un accès académique (CRSP via WRDS) par l'une des écoles.
- **À défaut** : une source gratuite, en mesurant et en publiant la part d'entreprises sans cours.

## Cadrage de la version 1

| Élément | Choix |
| --- | --- |
| Univers | Membres du S&P 500 à chaque date |
| Période | 2011 à 2024 |
| Développement | 2011 à 2019 |
| Test final | 2020 à 2024, utilisé une seule fois |
| Jour de la conférence | J |
| Réaction immédiate du marché | Jusqu'à la clôture de J+1, mesurée à part |
| Début de la mesure | À partir de J+2 |
| Horizon | Environ un trimestre, durée fixe |
| Signal de départ | Le ton global, dans sa version la plus simple |
| Comparaisons | Même portefeuille sans signal, pondération égale, indice |
| Coûts de transaction | Inclus, avec une hypothèse explicite |

La réaction immédiate sert d'approximation de la « surprise » sur les résultats, car les prévisions des analystes ne sont pas disponibles gratuitement. Le projet teste donc ce que le ton apporte **après** cette réaction.

## Ce qu'il faudra mesurer

**Pour le signal**

- le lien entre le score et le rendement qui suit ;
- l'écart de rendement entre les entreprises les mieux et les moins bien notées ;
- la stabilité dans le temps et selon les secteurs ;
- ce qui reste du signal une fois la réaction immédiate prise en compte.

**Pour le portefeuille**

- le rendement par unité de risque ;
- la perte maximale et les pertes lors des pires journées ;
- la rotation et le poids des coûts ;
- l'écart avec le portefeuille sans signal.

## Les pièges à éviter

- **Biais d'anticipation** : n'utiliser que ce qui était connu à la date de décision.
- **Mémoire du modèle de langage** : un modèle entraîné sur des textes récents peut déjà « connaître » la suite de l'histoire. Il faut tenir compte de sa date d'entraînement, et vérifier si masquer les noms et les dates change les résultats.
- **Biais du survivant** : garder les entreprises sorties de l'indice, et signaler celles dont les cours manquent.
- **Sur-ajustement** : noter toutes les variantes essayées, pas seulement la meilleure.
- **Coûts oubliés** : un signal qui impose trop d'échanges peut perdre tout son intérêt.

## Vérifications à faire en premier

- [ ] Part des transcriptions vides ou très courtes.
- [ ] Répartition des heures de conférence.
- [ ] Part des membres historiques de l'indice ayant des transcriptions.
- [ ] Part des membres historiques de l'indice ayant des cours de bourse.
- [ ] Correspondance des tickers entre les trois sources.

Selon ces résultats, la période ou l'univers pourront être réduits.

## Livrables attendus

- Un dépôt GitHub public et reproductible, sans les textes des transcriptions.
- Un README qui commence par les résultats, avec et sans signal.
- Une description de la qualité des données.
- Une section « Limites ».
- Une courte démonstration ou un rapport de synthèse illustré.

## Critère de réussite

Le projet est réussi si la réponse est fiable, même si elle est négative. Un signal faible ou nul, mesuré proprement, est un résultat valable.

## Extensions possibles

- L'évolution du ton d'une conférence à l'autre.
- L'écart de ton entre le discours préparé et les questions-réponses.
- L'ajout du sentiment des actualités mondiales (GDELT).

## Hors périmètre

Le trading en temps réel, le conseil en investissement et la prévision à très court terme.
