@echo off
REM Tabele Porównawcze – uruchomienie na Windows (dwuklik)
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist .venv (
  echo Pierwsze uruchomienie - instaluje biblioteki...
  %PY% -m venv .venv || (echo Brak Pythona 3 - zainstaluj z https://www.python.org/downloads/ & pause & exit /b 1)
)
.venv\Scripts\python -m pip install -q -r requirements.txt || (pause & exit /b 1)
.venv\Scripts\python app.py
pause
