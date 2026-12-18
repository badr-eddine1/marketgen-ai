@echo off
REM Deuxieme passage de l evaluation (avec autocorrection), en gardant le rapport du premier passage
cd /d %~dp0backend
call .venv\Scripts\activate
copy /y ml\reports\generation_report.md ml\reports\generation_report_sans_autocorrection.md
python ml\evaluate_generation.py --pause 6 --refine
copy /y ml\reports\generation_report.md ml\reports\generation_report_avec_autocorrection.md
echo.
echo Termine ! Les deux rapports sont dans backend\ml\reports
pause
