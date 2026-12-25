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
- Heures des conférences : concentrées entre 8 h et 12 h, puis 16 h et 17 h, ce qui est compatible avec l'heure de New York. 246 conférences sont enregistrées entre 0 h et 1 h, probablement sans heure réelle.

## 2026-12-26 — Période et orientation
- **Choix** : la période commence en 2011 (développement 2011 à 2019, test final 2020 à 2024 inchangé).
- **Pourquoi** : seulement 63 à 70 % des membres listés ont une conférence dans le trimestre entre 2008 et 2010, contre 75 % en 2011 et plus ensuite.
- **Orientation** : le projet vise un poste en gestion d'actifs ; la partie portefeuille (contraintes, coûts, comparaison avec et sans signal) est donc centrale.
