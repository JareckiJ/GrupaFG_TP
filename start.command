#!/bin/bash
# Tabele Porównawcze – uruchomienie na macOS / Linux (dwuklik w Finderze)
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Brak Pythona 3. Zainstaluj go z https://www.python.org/downloads/ i uruchom ponownie."
  read -r -p "Naciśnij Enter, aby zamknąć…"; exit 1
fi
if [ ! -d .venv ]; then
  echo "Pierwsze uruchomienie – instaluję biblioteki (ok. 1 min)…"
  python3 -m venv .venv || exit 1
  .venv/bin/pip install --upgrade pip -q
fi
.venv/bin/pip install -q -r requirements.txt || { read -r -p "Błąd instalacji. Enter, aby zamknąć…"; exit 1; }
.venv/bin/python app.py
