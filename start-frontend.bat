@echo off
REM Lance l'interface Next.js sur http://localhost:3000
cd /d %~dp0frontend
if not exist node_modules npm install
if not exist .env.local copy .env.example .env.local
npm run dev
