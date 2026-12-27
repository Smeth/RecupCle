@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
if not exist .venv\Scripts\python.exe (
  echo Premier lancement : installation en cours...
  %PY% -m venv .venv || goto erreur
)
.venv\Scripts\python.exe -c "import PySide6" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt || goto erreur
start "" .venv\Scripts\pythonw.exe main.py
exit /b 0
:erreur
echo.
echo L'installation a echoue. Verifie que Python 3.10 ou plus recent est installe et que tu es connecte a Internet.
pause
exit /b 1
