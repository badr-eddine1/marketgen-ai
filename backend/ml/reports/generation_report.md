# Rapport — évaluation de la génération

- Fournisseur : **gemini** (`gemini-3.5-flash-lite`)
- Contenus évalués : 48 (échecs : 0)
- Sorties JSON valides du premier coup : **96 %**
- Score moyen du juge : **8.83 / 10**
- Latence d'une génération (2 variantes) : moyenne 31.51 s, médiane 17.56 s
- Contenus signalés par les garde-fous : 0 %

## Échecs

- Aucun

## Garde-fous : motifs des signalements

- Aucun

Exemples :


## Effet du RAG sur la cohérence de marque

| Configuration | Cohérence de marque (moyenne /10) |
| --- | --- |
| Avec extraits de marque | 8.54 |
| Sans extraits de marque | 8.33 |

Comparaison appariée (12 couples plateforme × langue réussis dans les deux configurations) : avec 8.54 / sans 8.33.

## Score par critère

| Critère | Moyenne /10 |
| --- | --- |
| longueur | 9.41 |
| hashtags | 10.0 |
| cta | 10.0 |
| accroche | 10.0 |
| ton | 7.62 |
| clarte | 8.52 |
| pertinence_cible | 8.08 |
| coherence_marque | 8.44 |

## Score par plateforme et par langue

| Groupe | Moyenne /10 |
| --- | --- |
| langue : ar | 8.84 |
| langue : darija | 8.84 |
| langue : fr | 8.81 |
| plateforme : facebook | 9.19 |
| plateforme : instagram | 8.96 |
| plateforme : linkedin | 8.68 |
| plateforme : tiktok | 8.48 |

## Limites

- Le juge utilise le même modèle que le générateur (gemini-3.5-flash-lite) : risque d'auto-complaisance, les scores absolus sont probablement optimistes. Les comparaisons (RAG, langues, plateformes) restent valables.
- Les critères hashtags, CTA, accroche et longueur sont vérifiés par des règles : 10/10 signifie « format respecté », pas « contenu excellent ».
- Échantillon réduit (48 contenus) : un écart de moins de 0,5 point n'est pas significatif.
