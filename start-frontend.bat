@echo off
REM Lance l interface Next.js sur http://localhost:3000
cd /d %~dp0frontend
REM npm install est rapide si tout est a jour, et applique les correctifs de securite
call npm install --no-audit --no-fund
if not exist .env.local copy .env.example .env.local
npm run dev
