@echo off
REM Lance l'API FastAPI sur http://localhost:8000 (documentation : /docs)
cd /d %~dp0backend
if not exist .venv (
  echo Creation de l'environnement virtuel...
  python -m venv .venv
)
call .venv\Scripts\activate
echo Verification des dependances...
pip install -q -r requirements.txt
if not exist .env copy .env.example .env
uvicorn app.main:app --reload --port 8000
