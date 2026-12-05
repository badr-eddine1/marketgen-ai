# Étude — prédiction de l'engagement sur 6740 posts Instagram réels

- Source : *Instagram Data* (Kaggle, propriyam) — 6740 posts uniques de 578 comptes
  (comptes d'au moins 8 posts, doublons supprimés)
- Question : le post fera-t-il **mieux que d'habitude pour ce compte** ? (au-dessus de la médiane du compte)
- Évaluation sur des **comptes jamais vus** à l'entraînement (GroupKFold, 5 plis)

## Résultats (hasard : AUC 0,50 · F1 3 classes ≈ 0,33)

| Variables utilisées | AUC binaire | F1 macro 3 classes |
| --- | --- | --- |
| Modèle actuel de l'application (entraîné sur données simulées) | 0.483 | 0.251 |
| 1. Forme + horaire (XGBoost) | 0.514 ± 0.019 | 0.340 ± 0.009 |
| 2. Forme + horaire + type de média (XGBoost) | 0.542 ± 0.013 | 0.357 ± 0.009 |
| 3. Contenu du texte (TF-IDF + rég. logistique) | 0.534 ± 0.009 | 0.354 ± 0.019 |
| 4. Tout combiné (TF-IDF + variables, rég. logistique) | 0.576 ± 0.008 | 0.378 ± 0.014 |

## Le meilleur modèle bat-il le hasard ?

Meilleur modèle : **4. Tout combiné (TF-IDF + variables, rég. logistique)**. Test de permutation (100 permutations des
étiquettes au sein de chaque compte) : AUC 0.576 contre 0.500 en moyenne
sous le hasard (maximum 0.518), **p ≤ 0.0099** (plus petite valeur possible avec 100 permutations).

**Oui : le signal est statistiquement significatif**, mais modeste.

## Ce que disent les données

- Part des posts au-dessus de la médiane de leur compte : vidéos 0.422, images 0.531
- Carrousels 0.565, posts simples 0.452
- Variables les plus utiles (gain XGBoost) : Carrousel, Vidéo, Appel à l'action, Longueur de l'accroche, Longueur du texte, Question posée, Mentions @, Heure de publication
- Mots associés à un meilleur engagement : lovely, cake, architecture, 2018, good morning, iceland, back, one is, dior, horse, ur fav, no, which one, cat, wearing
- Mots associés à un moins bon engagement : ad, look, vocês, code, merci, go, are you, how, key, nyc, 50, their, tips, autumn, and

## Limites

- Comptes majoritairement anglophones et internationaux (influenceurs, marques) : pas de darija.
- Heures en UTC (fuseau des comptes inconnu) : l'effet de l'horaire est sous-estimé.
- L'image ou la vidéo elle-même n'est pas analysée, seulement son type.
