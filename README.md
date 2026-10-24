# MarketGen AI

Application de création intelligente de contenu marketing : à partir du profil d'une entreprise,
elle génère des publications adaptées à Instagram, Facebook, LinkedIn et TikTok, en français,
arabe, anglais et darija, puis permet de les modifier, les réécrire et les planifier.

> Projet EMSI Marrakech — 4e année IA & Data Science · Badr-Eddine Ait Benijja

## État d'avancement (semaine 1 sur 4)

| Module | Statut |
| --- | --- |
| Authentification JWT, comptes | ✅ |
| Profil entreprise, produits, public cible | ✅ |
| Couche LLM interchangeable (mock, OpenAI, Gemini, Anthropic) | ✅ |
| IA-1 Génération par prompt structuré (3 variantes) | ✅ |
| IA-2 Sorties JSON validées + régénération automatique | ✅ |
| IA-4 Multilingue et darija (arabe et latin) | ✅ (corpus à enrichir) |
| Édition, réécriture IA, historique des versions | ✅ |
| Planification et statuts, tableau de bord de base | ✅ |
| IA-3 RAG de marque, IA-5 juge IA | Semaine 3 |
| IA-9 Visuels, calendrier mensuel, campagnes | Semaine 3 |
| IA-7 Prédiction d'engagement | Semaines 3–4 |

## Démarrage rapide (Windows)

Prérequis : Python 3.11+ et Node.js 20+.

1. Double-cliquer sur `start-backend.bat` → API sur http://localhost:8000 (doc : http://localhost:8000/docs)
2. Double-cliquer sur `start-frontend.bat` → application sur http://localhost:3000
3. Créer un compte, renseigner le profil de l'entreprise, puis aller dans « Générer ».

Par défaut, le fournisseur `mock` génère des contenus de démonstration **sans clé API**.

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

## Brancher un vrai LLM

Dans `backend/.env` :

```env
LLM_PROVIDER=gemini          # ou openai, anthropic
GEMINI_API_KEY=ta_cle
LLM_MODEL=                   # vide = modèle par défaut du fournisseur
```

Puis redémarrer le backend. Le modèle actif s'affiche en bas de la barre latérale.

| Fournisseur | Modèle par défaut | Clé |
| --- | --- | --- |
| `gemini` | gemini-2.5-flash | https://aistudio.google.com/apikey |
| `openai` | gpt-4o-mini | https://platform.openai.com/api-keys |
| `anthropic` | claude-haiku-5-5 | https://console.anthropic.com |

## Architecture

```
marketgen-ai/
├── backend/                 FastAPI + SQLAlchemy
│   ├── app/
│   │   ├── ai/
│   │   │   ├── llm.py         Fournisseurs LLM interchangeables (+ mock)
│   │   │   ├── prompts.py     Prompt structuré par blocs, exemples darija
│   │   │   ├── platforms.py   Règles par plateforme, schéma de sortie, contrôles
│   │   │   └── generator.py   LLM → JSON → validation → régénération → résultat
│   │   ├── routers/           auth, profiles, generation, contents
│   │   ├── models.py          Modèle de données (cahier des charges §7)
│   │   └── main.py
│   └── tests/                 25 tests (pytest)
├── frontend/                Next.js 16 + React 19 + Tailwind 4
│   └── src/app/(app)/         Tableau de bord, Générer, Mes contenus, Profil
└── docker-compose.yml       PostgreSQL (pgvector) + API
```

### Flux d'une génération

1. Le backend charge le profil, le produit et la cible.
2. `prompts.py` assemble un prompt par blocs (marque, produit, cible, règles de plateforme, langue, format JSON).
3. Le LLM renvoie un JSON ; `generator.py` le parse et valide chaque variante (Pydantic + contraintes de plateforme).
4. Si aucune variante n'est valide, le modèle reçoit les erreurs et régénère (2 tentatives max).
5. Chaque appel est journalisé dans `generation_logs` (prompt, réponse, latence, variante choisie) :
   ces données serviront à l'évaluation et à l'apprentissage des préférences.

## Tests

```bash
cd backend
pytest -q
```

## Base de données

SQLite par défaut (`backend/marketgen.db`, aucune installation). Pour PostgreSQL :

```bash
docker compose up -d db
# puis dans backend/.env :
DATABASE_URL=postgresql+psycopg://marketgen:marketgen@localhost:5432/marketgen
```
