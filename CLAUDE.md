# Earnings Call Signal — Du signal au portefeuille
Projet de recherche (CV) : tester si le ton des dirigeants en conférence de résultats prédit les rendements, puis s'il améliore un portefeuille du S&P 500 sous contraintes, coûts compris.

## Commandes
- Installer : `uv sync`
- Vérifier : `bash checks/check.sh` (doit passer avant de considérer un travail comme terminé)

## Ce qu'on fait différemment
- Un résultat nul ou négatif, mesuré proprement, est un succès : ne pas ajuster la méthode pour obtenir un signal.
- Toute variante testée est notée, pas seulement la meilleure.
- Chaque donnée utilisée à une date doit avoir été connue à cette date.
- L'échange avec l'utilisateur se fait en français ; le code et le README sont en anglais.

## Erreurs récurrentes
<!-- Ajouter une ligne quand Claude fait deux fois la même erreur. -->

## Limites
- Le dépôt est public : aucun texte de transcription ni cours de bourse ne doit y être versionné.
- La période de test final n'est utilisée qu'une seule fois, avec l'accord explicite de l'utilisateur.
- Les fichiers de `data/raw/` ne sont jamais modifiés après téléchargement.

## Où trouver quoi
- Lis `Projet_Du_Signal_Au_Portefeuille.md` avant toute question de périmètre ou de méthode (document encore en discussion)
- Lis `docs/decisions.md` avant de changer une dépendance ou un choix d'architecture
- Lis `docs/data_quality.md` avant d'utiliser les transcriptions ou les cours
- Lis `docs/portfolio.md` avant de modifier les règles du portefeuille ou la simulation
- Lis `docs/signal.md` avant de modifier ou d'ajouter un score, et inscris-y toute variante avant de la tester
