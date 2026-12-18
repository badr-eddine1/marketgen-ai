# MarketGen AI

Application de création intelligente de contenu marketing. À partir du profil d'une entreprise et de
ses documents de marque, elle génère des publications pour Instagram, Facebook, LinkedIn et TikTok,
en français, arabe, anglais et darija. Elle note chaque variante, prédit son engagement, crée le
visuel, puis organise le tout dans un calendrier éditorial. Un agent IA peut aussi planifier une
campagne complète à partir d'un simple objectif.



## Fonctionnalités

| Module | Détail |
| --- | --- |
| Comptes | Inscription, connexion JWT, plusieurs entreprises par compte, données isolées |
| Profil entreprise | Activité, ton, langues, couleurs, logo, produits, publics cibles |
| Génération | Publications, slogans, descriptions produit, scripts vidéo, légendes · 3 variantes classées |
| Partir d'une photo | Photo produit analysée par un modèle de vision, ajout au catalogue en un clic, photo réutilisée comme visuel |
| Adaptation | Longueur, style, emojis et hashtags propres à chaque plateforme |
| Édition | Éditeur avec aperçu, réécriture par l'IA (« plus court »…), historique des versions, favoris |
| Visuels | Image au format de la plateforme (1:1, 4:5, 9:16) avec accroche, marque et logo |
| Calendrier | Vue mensuelle, glisser-déposer, statuts, export CSV (Excel) |
| Campagnes | Regroupement des contenus, progression, agent IA planificateur |
| Tableau de bord | Contenus, planification, qualité moyenne, engagement prédit, performance de l'IA |

## Composante IA

| Code | Fonctionnalité | Mise en œuvre |
| --- | --- | --- |
| IA-1 | Génération par prompt structuré | Prompt assemblé par blocs (marque, RAG, préférences, produit, cible, plateforme, langue) |
| IA-2 | Sorties structurées | Schéma JSON validé par Pydantic, contraintes par plateforme, régénération automatique avec retour d'erreur |
| IA-3 | RAG d'identité de marque | Import texte / site web / PDF → découpage → embeddings → recherche cosinus → injection dans le prompt |
| IA-4 | Multilingue et darija | Darija en écriture arabe et latine (arabizi), exemples few-shot, affichage RTL, visuels arabes |
| IA-5 | Juge IA (LLM-as-a-judge) | Note /10 : 60 % jugement LLM (ton, clarté, cible, cohérence) + 40 % règles objectives. Juges indépendants du générateur possibles (`JUDGE_MODELS`, notes moyennées, écart entre juges mesuré). Autocorrection : une variante faible est réécrite à partir de la critique du juge et gardée seulement si son score progresse |
| IA-6 | Apprentissage des préférences | Variantes choisies, contenus corrigés et favoris réinjectés comme exemples, et règles apprises des retouches (longueur, emojis, hashtags, questions, mots supprimés), visibles dans Profil et ajoutées au prompt |
| IA-7 | Prédiction d'engagement | XGBoost comparé à la régression logistique et au Random Forest, explications SHAP, meilleur créneau |
| IA-8 | Agent de campagne | Plan JSON validé → relecture humaine → exécution par outils (RAG, génération, juge, visuel, planification) |
| — | Vision (photo produit) | Gemini, OpenAI ou Claude décrivent la photo (produit, matières, couleurs, style, usages) ; la description alimente le prompt |
| IA-9 | Visuels | Prompt d'image rédigé par le LLM → image (locale, Pollinations, Gemini ou OpenAI) → composition Pillow |
| — | Garde-fous | Allégations santé, garanties absolues, prix ou remises inventés · quotas journaliers |

## Démarrage rapide (Windows)

Prérequis : Python 3.11+ et Node.js 20+.

1. Double-cliquer sur `start-backend.bat` → API sur http://localhost:8000 (documentation : http://localhost:8000/docs)
2. Double-cliquer sur `start-frontend.bat` → application sur http://localhost:3000
3. Créer un compte, renseigner le profil et l'identité de marque, puis aller dans « Générer » ou « Campagnes ».

**Sans aucune clé API, tout fonctionne en mode démo** : LLM simulé, embeddings locaux, visuels graphiques.

### Démarrage manuel

```bash
# Backend
cd backend
python -m venv .venv && .venv\Scripts\activate      # Linux/Mac : source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                               # Linux/Mac : cp
uvicorn app.main:app --reload

# Frontend (autre terminal)
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

## Brancher un vrai LLM (recommandé : Gemini, gratuit)

1. Créer une clé sur https://aistudio.google.com/apikey
2. Dans `backend/.env` :

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=ta_cle
EMBEDDING_PROVIDER=gemini     # embeddings sémantiques pour le RAG (optionnel)
IMAGE_PROVIDER=pollinations   # vraies photos générées par IA, sans clé (optionnel)
```

3. Redémarrer le backend. La configuration active s'affiche en bas de la barre latérale.
4. Si tu changes `EMBEDDING_PROVIDER`, réindexe les documents de marque : `POST /profiles/{id}/brand/reindex` depuis `/docs`.

| Variable | Valeurs | Défaut |
| --- | --- | --- |
| `LLM_PROVIDER` | `mock`, `gemini`, `openai`, `anthropic` | `mock` |
| `EMBEDDING_PROVIDER` | `local`, `gemini`, `openai` | `local` |
| `IMAGE_PROVIDER` | `template`, `pollinations`, `gemini`, `openai` | `template` |
| `JUDGE_ENABLED` | `true`, `false` | `true` |
| `DAILY_GENERATION_LIMIT` | nombre | `200` |

## Architecture

```
marketgen-ai/
├── backend/                       FastAPI + SQLAlchemy
│   ├── app/
│   │   ├── ai/
│   │   │   ├── llm.py               Fournisseurs LLM interchangeables (+ mode démo)
│   │   │   ├── prompts.py           Prompt structuré par blocs, exemples darija
│   │   │   ├── platforms.py         Règles par plateforme, schéma de sortie, contrôles
│   │   │   ├── generator.py         LLM → JSON → validation → régénération
│   │   │   ├── embeddings.py        Embeddings locaux / Gemini / OpenAI
│   │   │   ├── rag.py               Import, découpage, indexation, recherche
│   │   │   ├── judge.py             Évaluation hybride LLM + règles
│   │   │   ├── safety.py            Garde-fous
│   │   │   ├── images.py            Génération et composition des visuels
│   │   │   ├── agent.py             Agent planificateur de campagne
│   │   │   └── mock.py              Réponses du mode démo
│   │   ├── ml/
│   │   │   ├── features.py          Variables du modèle d'engagement
│   │   │   ├── engagement.py        Prédiction + explications SHAP
│   │   │   └── engagement_model.json  Modèle XGBoost entraîné
│   │   ├── routers/                 auth, profiles, brand, generation, contents, campaigns
│   │   ├── services.py              Orchestration des briques IA
│   │   └── models.py                Modèle de données
│   ├── ml/
│   │   ├── make_dataset.py          Jeu de données simulé
│   │   ├── train_engagement.py      Entraînement et comparaison des modèles
│   │   ├── evaluate_generation.py   Évaluation de la génération (rapport)
│   │   └── reports/                 Rapports et figures
│   └── tests/                       36 tests (pytest)
├── frontend/                      Next.js 16 + React 19 + Tailwind 4
│   └── src/app/(app)/               Tableau de bord, Générer, Contenus, Calendrier, Campagnes, Profil
└── docker-compose.yml             PostgreSQL (pgvector) + API
```

### Flux d'une génération

1. Le backend charge le profil, le produit, la cible et les contenus validés par l'utilisateur (IA-6).
2. Le RAG retrouve les extraits de marque les plus proches de la demande (IA-3).
3. Le prompt structuré est envoyé au LLM, qui renvoie un JSON validé et régénéré si besoin (IA-1, IA-2).
4. Chaque variante passe par les garde-fous, le juge (IA-5) et le modèle d'engagement (IA-7).
5. Les variantes sont classées par score. L'utilisateur choisit, crée le visuel (IA-9), modifie et planifie.

## Modèle de prédiction d'engagement

```bash
cd backend
python ml/make_dataset.py                       # jeu simulé (6 000 publications)
python ml/train_engagement.py                   # entraîne, compare, exporte le modèle et le rapport
python ml/train_engagement.py --csv mes_posts.csv   # réentraînement sur des données réelles
```

Résultats sur le jeu de test (3 classes, hasard = 0,33) :

| Modèle | F1 macro | ROC-AUC |
| --- | --- | --- |
| Régression logistique | 0,50 | 0,68 |
| Random Forest | 0,51 | 0,71 |
| **XGBoost (retenu)** | **0,52** | **0,73** |

### Validation sur données réelles

Le modèle a été confronté à deux jeux de données Instagram réels (Kaggle).

**1. Petit jeu : 83 Reels de 4 créateurs** (`python ml/real_data_experiment.py`). Aucun modèle ne bat
le hasard (AUC 0,42, p = 0,85), et le modèle entraîné sur données simulées ne se transfère pas.
Avec si peu de posts et seulement la forme du texte, il n'y a pas de signal détectable.

**2. Grand jeu : 6 740 posts de 578 comptes** (`python ml/engagement_study.py --export`), évalué
sur des **comptes jamais vus** à l'entraînement (GroupKFold 5 plis) :

| Variables | AUC (hasard 0,50) | F1 macro 3 classes (hasard 0,33) |
| --- | --- | --- |
| Modèle simulé d'origine | 0,48 | 0,25 |
| Forme du texte + horaire | 0,51 | 0,34 |
| + type de média (vidéo, carrousel) | 0,54 | 0,36 |
| Contenu du texte (TF-IDF) | 0,53 | 0,35 |
| **Tout combiné (retenu)** | **0,58** | **0,38** |

Test de permutation : AUC 0,576 contre 0,50 sous le hasard (maximum 0,518 sur 100 permutations),
**p < 0,01**. Le signal est réel mais modeste.

Ce que révèlent les données : les carrousels font mieux que les posts simples, les vidéos moins
bien que les images (sur ce jeu), et les posts sponsorisés (« ad », « code ») sous-performent.

**Dans l'application** : pour Instagram, la prédiction utilise ce modèle réel, avec un badge
« données réelles » et une explication par variables et par mots. Pour les autres plateformes, elle
reste une estimation indicative fondée sur des règles marketing générales. Rapports :
`backend/ml/reports/engagement_study_report.md` et `real_data_report.md`.

Limites : comptes surtout anglophones et internationaux (pas de darija), heures en UTC, image ou
vidéo non analysée. Perspective : ajouter des variables visuelles et les posts réels d'une marque
marocaine.

## Évaluation de la génération

Avec un vrai LLM configuré :

```bash
cd backend
python ml/evaluate_generation.py --n 2
```

Le script produit `ml/reports/generation_report.md` : taux de JSON valides du premier coup, score
moyen du juge par critère, par plateforme et par langue, latence, effet du RAG sur la cohérence de
marque et part des contenus signalés.

## Tests

```bash
cd backend
pytest -q        # 50 tests : API, sécurité, isolation, RAG, juge, garde-fous, visuels, agent, migration
```

## Base de données

SQLite par défaut (`backend/marketgen.db`, aucune installation requise). Les nouvelles tables et
colonnes sont ajoutées automatiquement au démarrage, sans perte de données. Pour PostgreSQL :

```bash
docker compose up -d db
# puis dans backend/.env :
DATABASE_URL=postgresql+psycopg://marketgen:marketgen@localhost:5432/marketgen
```

## Mise en ligne gratuite (Render + Vercel)

| Partie | Hébergeur | Offre |
| --- | --- | --- |
| API FastAPI + PostgreSQL | Render | Free (veille après 15 min, réveil en ~1 min ; base valable 30 jours) |
| Interface Next.js | Vercel | Hobby |

1. **Render** → *New* → *Blueprint* → choisir ce dépôt. Le fichier `render.yaml` crée l'API et la base.
   Saisir la clé Gemini quand `GEMINI_API_KEY` est demandée. Noter l'adresse de l'API (`https://….onrender.com`).
2. **Vercel** → *Add New* → *Project* → ce dépôt, **Root Directory : `frontend`**, nom du projet commençant par
   `marketgen`. Variable d'environnement : `NEXT_PUBLIC_API_URL` = l'adresse Render. *Deploy*.
3. Ouvrir l'adresse Vercel, créer un compte, puis le profil de marque.

Le disque de Render est temporaire : les photos importées et les visuels générés disparaissent à chaque mise en
veille (les contenus, eux, restent dans PostgreSQL). Créer la base moins de 30 jours avant la soutenance.

## Mettre à jour le dépôt GitHub

Double-cliquer sur `push-github.bat`, ou lancer `push-github.bat "message du commit"`.
