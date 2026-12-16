# Tabele porównawcze ofert

Aplikacja do przygotowywania **tabel porównawczych (TP)** ofert na roboty, materiały i usługi oraz wyboru podwykonawców, dostawców i usługodawców.

## Co potrafi

- **Tabele porównawcze**: pozycje (opis, j.m., ilość, cena budżetowa), dowolna liczba oferentów, ceny pierwotne i po negocjacjach, upusty (kwotowe i pozostałe), warunki handlowe (płatność, zabezpieczenie, gwarancja, termin realizacji, ważność, waluta i kurs, koszty finansowe, uwagi).
- **Wyliczenia automatyczne**: wartości ofert, upusty, ranking, najniższa cena w każdej pozycji, oferta optymalna (najniższe ceny pozycji), porównanie z budżetem (zysk/strata, % budżetu), przyznanie poszczególnych pozycji różnym oferentom.
- **Ścieżka akceptacji**: stanowiska i osoby do podpisu, decyzje i daty.
- **Protokoły z negocjacji**: strony, uczestnicy, przebieg, zestawienie cen przed i po negocjacjach, uzyskany upust, uzgodnione warunki, wnioski.
- **Eksport**: TP do **PDF**, **Word (.docx)** i **Excel (.xlsx)**; protokoły do PDF i Word.
- **Import z Excela**: eksport TP z SAP (`.xlsm`, arkusz „T.P.”) oraz formularz „TABELA PORÓWNAWCZA” (`.xls`/`.xlsx`). Oferenci trafiają do bazy kontrahentów.
- **Baza podwykonawców i dostawców**: dane rejestrowe, osoby kontaktowe, branże, status kwalifikacji, ocena, blokada, historia ofert.
- **Rejestry publiczne**:
  - biała lista podatników VAT (MF/KAS, `wykazpodatnikowvat.mf.gov.pl/api`, adres można zmienić zmienną `TP_MF_URL`): nazwa, adres, REGON, KRS, status VAT, rachunki bankowe, reprezentacja, identyfikator zapytania jako dowód weryfikacji; sprawdzenie rachunku z faktury,
  - VIES: numer VAT UE kontrahentów zagranicznych,
  - KRS (`api-krs.ms.gov.pl`): skład organu, prokurenci, sposób reprezentacji, PKD.

## Uruchomienie (komputer lokalny)

Wymagany Python 3.9 lub nowszy (macOS: `python3` z Xcode Command Line Tools albo z python.org; Windows: python.org).

- **macOS**: dwuklik `start.command` (za pierwszym razem: prawy klik → Otwórz).
- **Windows**: dwuklik `start.bat`.
- Ręcznie:
  ```bash
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
  .venv/bin/python app.py
  ```

Aplikacja otworzy się w przeglądarce pod adresem http://127.0.0.1:5050.
Dane są w pliku `dane/tabele.db` (SQLite). Kopię zapasową pobierzesz w **Ustawienia → Pobierz kopię zapasową bazy**.

## Wersja serwerowa (wspólna baza dla zespołu)

```bash
docker build -t tabele .
docker run -d -p 5050:5050 -v tabele_dane:/data tabele
```

Aplikacja nie ma jeszcze logowania użytkowników, więc serwer uruchamiaj tylko w sieci firmowej lub za VPN / reverse proxy z uwierzytelnieniem.

Zmienne środowiskowe: `TP_DATA_DIR` (katalog bazy), `TP_HOST`, `TP_PORT`.

## Limity API białej listy

Zapytania wyszukujące: 100 dziennie z jednego adresu IP (do 30 podmiotów w zapytaniu). Sprawdzenie rachunku: 5000 dziennie. Klucz API nie jest potrzebny.

## Struktura

| Plik | Zawartość |
|---|---|
| `app.py` | serwer Flask i API REST |
| `db.py` | schemat bazy SQLite, ustawienia, walidacja NIP |
| `calc.py` | wyliczenia tabeli porównawczej |
| `gov_api.py` | biała lista VAT, VIES, KRS |
| `importer.py` | import TP z plików Excel |
| `report_data.py`, `export_pdf.py`, `export_docx.py`, `export_xlsx.py` | dokumenty |
| `static/` | interfejs (HTML/CSS/JS bez frameworków) |
| `tests/` | testy (`python -m pytest tests`) |

Czcionki DejaVu (`fonts/`) na licencji podanej w `fonts/LICENSE-DejaVu.txt` (polskie znaki w PDF).
