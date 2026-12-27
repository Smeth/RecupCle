@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
if not exist .venv\Scripts\python.exe %PY% -m venv .venv || goto erreur
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller || goto erreur
.venv\Scripts\python.exe -m unittest discover -s tests || goto erreur
.venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --windowed --name RecupCle main.py || goto erreur
echo.
echo Termine : dist\RecupCle.exe
pause
exit /b 0
:erreur
echo.
echo La creation a echoue. Lis le message ci-dessus.
pause
exit /b 1
