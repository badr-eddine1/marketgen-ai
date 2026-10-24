@echo off
REM Envoie le projet sur https://github.com/badr-eddine1/marketgen-ai
cd /d %~dp0
where git >nul 2>nul || (echo Git n'est pas installe : https://git-scm.com/download/win & pause & exit /b 1)

if not exist .git git init -b main
git config user.name >nul 2>nul || git config user.name "Badr-Eddine Ait Benijja"
git config user.email >nul 2>nul || git config user.email "aitbenijjab@gmail.com"

git add .
git commit -m "Semaine 1 : socle MarketGen AI (FastAPI + Next.js)" -m "Auth JWT, profils entreprise, produits, cibles, generation IA multi-plateforme et multilingue (darija), sorties JSON validees, edition, reecriture, planification, tableau de bord." -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_0117SFhMGfztibdxiqZaCSiK"

git remote get-url origin >nul 2>nul || git remote add origin https://github.com/badr-eddine1/marketgen-ai.git
git branch -M main
git push -u origin main

echo.
if %errorlevel%==0 (echo Termine ! https://github.com/badr-eddine1/marketgen-ai) else (echo Echec du push, voir le message ci-dessus.)
pause
