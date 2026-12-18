# Rapport — évaluation de la génération

- Fournisseur : **gemini** (`gemini-3.5-flash-lite`)
- Juge(s) : gemini:gemini-3.1-flash-lite — **indépendant(s) du générateur**
- Autocorrection guidée par le juge : désactivée
- Contenus évalués : 48 (échecs : 0)
- Sorties JSON valides du premier coup : **100 %**
- Score moyen du juge : **8.66 / 10**
- Latence d'une génération (2 variantes) : moyenne 14.19 s, médiane 6.83 s
- Contenus signalés par les garde-fous : 0 %

## Échecs

- Aucun

## Garde-fous : motifs des signalements

- Aucun

Exemples :


## Effet du RAG sur la cohérence de marque

| Configuration | Cohérence de marque (moyenne /10) |
| --- | --- |
| Avec extraits de marque | 8.38 |
| Sans extraits de marque | 7.96 |

Comparaison appariée (12 couples plateforme × langue réussis dans les deux configurations) : avec 8.38 / sans 7.96.

## Score par critère

| Critère | Moyenne /10 |
| --- | --- |
| longueur | 9.51 |
| hashtags | 10.0 |
| cta | 10.0 |
| accroche | 9.98 |
| ton | 7.19 |
| clarte | 8.23 |
| pertinence_cible | 7.96 |
| coherence_marque | 8.17 |

## Score par plateforme et par langue

| Groupe | Moyenne /10 |
| --- | --- |
| langue : ar | 8.59 |
| langue : darija | 8.8 |
| langue : fr | 8.59 |
| plateforme : facebook | 8.79 |
| plateforme : instagram | 8.94 |
| plateforme : linkedin | 8.68 |
| plateforme : tiktok | 8.22 |

## Limites

- Juge(s) différent(s) du générateur (gemini:gemini-3.1-flash-lite) : l'auto-complaisance est limitée, mais un LLM reste un juge imparfait ; la corrélation avec les notes humaines (étude utilisateurs) le vérifie.
- Les critères hashtags, CTA, accroche et longueur sont vérifiés par des règles : 10/10 signifie « format respecté », pas « contenu excellent ».
- Échantillon réduit (48 contenus) : un écart de moins de 0,5 point n'est pas significatif.
