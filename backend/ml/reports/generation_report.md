# Rapport — évaluation de la génération

- Fournisseur : **gemini** (`gemini-3.5-flash-lite`)
- Juge(s) : gemini:gemini-3.1-flash-lite — **indépendant(s) du générateur**
- Autocorrection guidée par le juge : activée — 12 variante(s) réécrite(s), gain moyen +0.61 point(s)
- Contenus évalués : 48 (échecs : 0)
- Sorties JSON valides du premier coup : **100 %**
- Score moyen du juge : **8.71 / 10**
- Latence d'une génération (2 variantes) : moyenne 31.23 s, médiane 22.73 s
- Contenus signalés par les garde-fous : 0 %

## Échecs

- Aucun

## Garde-fous : motifs des signalements

- Aucun

Exemples :


## Effet du RAG sur la cohérence de marque

| Configuration | Cohérence de marque (moyenne /10) |
| --- | --- |
| Avec extraits de marque | 8.33 |
| Sans extraits de marque | 8.08 |

Comparaison appariée (12 couples plateforme × langue réussis dans les deux configurations) : avec 8.33 / sans 8.08.

## Score par critère

| Critère | Moyenne /10 |
| --- | --- |
| longueur | 9.48 |
| hashtags | 10.0 |
| cta | 10.0 |
| accroche | 9.98 |
| ton | 7.27 |
| clarte | 8.46 |
| pertinence_cible | 7.94 |
| coherence_marque | 8.21 |

## Score par plateforme et par langue

| Groupe | Moyenne /10 |
| --- | --- |
| langue : ar | 8.84 |
| langue : darija | 8.75 |
| langue : fr | 8.54 |
| plateforme : facebook | 9.08 |
| plateforme : instagram | 9.06 |
| plateforme : linkedin | 8.66 |
| plateforme : tiktok | 8.06 |

## Limites

- Juge(s) différent(s) du générateur (gemini:gemini-3.1-flash-lite) : l'auto-complaisance est limitée, mais un LLM reste un juge imparfait ; la corrélation avec les notes humaines (étude utilisateurs) le vérifie.
- Les critères hashtags, CTA, accroche et longueur sont vérifiés par des règles : 10/10 signifie « format respecté », pas « contenu excellent ».
- Échantillon réduit (48 contenus) : un écart de moins de 0,5 point n'est pas significatif.
