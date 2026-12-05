@echo off
REM Envoie le projet sur https://github.com/badr-eddine1/marketgen-ai
REM Usage : double-clic, ou  push-github.bat "message du commit"
cd /d %~dp0
where git >nul 2>nul || (echo Git n'est pas installe : https://git-scm.com/download/win & pause & exit /b 1)

if not exist .git git init -b main
git config user.name >nul 2>nul || git config user.name "Badr-Eddine Ait Benijja"
git config user.email >nul 2>nul || git config user.email "aitbenijjab@gmail.com"

set "MSG=%~1"
if "%MSG%"=="" set "MSG=Mise a jour MarketGen AI"

git add .
git commit -m "%MSG%" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_0117SFhMGfztibdxiqZaCSiK"

git remote get-url origin >nul 2>nul || git remote add origin https://github.com/badr-eddine1/marketgen-ai.git
git branch -M main
git push -u origin main

echo.
if %errorlevel%==0 (echo Termine ! https://github.com/badr-eddine1/marketgen-ai) else (echo Echec du push, voir le message ci-dessus.)
pause
