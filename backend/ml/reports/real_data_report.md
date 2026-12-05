# Rapport — modèle d'engagement sur données réelles

## Données

- Source : *Instagram Reels: Virality & Engagement Trends 2026* (Kaggle), collecte Apify sur profils publics
- 83 Reels de 4 créateurs (comptes de moins de 6 posts exclus)
- Cible : performance du post **par rapport aux autres posts du même compte** (tertiles du taux d'engagement par créateur) · répartition [28, 26, 29]
- Heures converties en heure locale des créateurs (UTC+5:30)

## Résultats (F1 macro, 3 classes ; hasard ≈ 0,33)

| Expérience | F1 macro |
| --- | --- |
| A. Modèle entraîné sur données simulées, testé sur le réel | 0.31 |
| B. Réel seul, CV 5×20 — Hasard (tirage aléatoire) | 0.34 ± 0.11 |
| B. Réel seul, CV 5×20 — Régression logistique | 0.33 ± 0.10 |
| B. Réel seul, CV 5×20 — Random Forest | 0.24 ± 0.10 |
| B. Réel seul, CV 5×20 — XGBoost | 0.23 ± 0.11 |
| C. Créateur inconnu (un compte exclu) — Hasard (tirage aléatoire) | 0.33 ± 0.13 |
| C. Créateur inconnu (un compte exclu) — Régression logistique | 0.32 ± 0.06 |
| C. Créateur inconnu (un compte exclu) — Random Forest | 0.22 ± 0.04 |
| C. Créateur inconnu (un compte exclu) — XGBoost | 0.21 ± 0.03 |
| D. Hybride simulé + réel, XGBoost (CV 5×20) | 0.25 ± 0.10 |

## Test de significativité (tâche binaire : au-dessus / en dessous de la médiane du compte)

| Modèle | AUC ROC | AUC moyenne sous hasard | p-value (300 permutations) |
| --- | --- | --- | --- |
| Régression logistique | 0.42 | 0.50 | 0.847 |
| Random Forest | 0.41 | 0.50 | 0.874 |

## Conclusion

Aucun modèle ne fait significativement mieux que le hasard sur ces données réelles. Le modèle entraîné sur les données simulées ne se transfère pas non plus (F1 proche du hasard) : les règles marketing encodées dans le jeu simulé (longueur, hashtags, heure, emojis) n'expliquent pas, à elles seules, la performance réelle de ces Reels.

Décision : la prédiction d'engagement reste affichée dans l'application comme **estimation indicative fondée sur des règles marketing générales**, et non comme une prédiction validée.

## Variables les plus influentes sur les données réelles (|SHAP| moyen)

Calculée sur un modèle qui ne bat pas le hasard : à lire comme une description des données, pas comme des leviers d'engagement.

| Variable | Importance |
| --- | --- |
| Nombre de mots | 0.177 |
| Part de majuscules | 0.161 |
| Longueur de l'accroche | 0.160 |
| Nombre de lignes | 0.154 |
| Longueur du texte | 0.146 |
| Heure de publication | 0.099 |
| Chiffres dans le texte | 0.095 |
| Nombre de hashtags | 0.090 |

## Pourquoi ce résultat et limites

- 83 Reels exploitables, c'est très peu : les scores varient fortement d'un pli à l'autre (voir les écarts-types).
- Un seul réseau (Instagram Reels) et des créateurs indiens anglophones / hindiphones : la transposition au public marocain et à la darija reste à valider.
- Les variables ne décrivent que la forme du texte et le moment de publication ; la vidéo elle-même, principal moteur d'un Reel, n'est pas observée. C'est l'explication la plus probable.
- Pistes : ajouter des variables visuelles (embeddings d'image/vidéo), des embeddings du texte, et beaucoup plus de posts (plusieurs milliers).
- Perspective : collecter les publications réelles d'une marque marocaine (export Meta Business Suite) et réentraîner avec `train_engagement.py --csv`.
