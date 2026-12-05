# Rapport — modèle de prédiction d'engagement

- Données : `posts_synthetic.csv` (6000 publications) — **jeu SIMULÉ**, à remplacer par des données réelles
- Cible : niveau d'engagement (faible / moyen / élevé) par tertiles au sein de chaque plateforme
- Découpage : 80 % entraînement / 20 % test stratifié, validation croisée 5 plis sur l'entraînement

| Modèle | Accuracy | F1 macro | ROC-AUC (OvR) | F1 CV (moy. ± écart-type) |
| --- | --- | --- | --- | --- |
| Régression logistique | 0.513 | 0.499 | 0.684 | 0.488 ± 0.019 |
| Random Forest | 0.518 | 0.511 | 0.714 | 0.513 ± 0.01 |
| XGBoost | 0.529 | 0.523 | 0.726 | 0.508 ± 0.013 |

Modèle exporté : **XGBoost** (explications SHAP natives par prédiction).

## Variables les plus influentes (|SHAP| moyen)

| Variable | Importance |
| --- | --- |
| Nombre de hashtags | 0.2362 |
| Publication en soirée | 0.2052 |
| Question posée | 0.1948 |
| Appel à l'action | 0.1264 |
| Nombre d'emojis | 0.1182 |
| Heure de publication | 0.107 |
| Longueur du texte | 0.0913 |
| Publication à midi | 0.0807 |
| Part de majuscules | 0.0776 |
| Nombre de lignes | 0.0648 |

![confusion_matrix.png](confusion_matrix.png)
![feature_importance.png](feature_importance.png)
