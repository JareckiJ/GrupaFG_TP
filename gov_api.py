"""Integracje z rejestrami publicznymi.

* Biała lista podatników VAT (Ministerstwo Finansów / KAS) – https://wykazpodatnikowvat.mf.gov.pl/api
  (od 15.10.2026; stary adres wl-api.mf.gov.pl działał do 1.12.2026). Bez klucza API. Limit: 100 zapytań wyszukujących dziennie z jednego IP (sprawdzenie rachunku – 5000).
* VIES (Komisja Europejska) – weryfikacja unijnego numeru VAT kontrahentów zagranicznych.
* KRS (Ministerstwo Sprawiedliwości) – odpis aktualny: reprezentacja, sposób reprezentacji, PKD.
"""
from __future__ import annotations

import os
import re
from datetime import date

import requests

import db

# Adres można nadpisać zmienną środowiskową TP_MF_URL (np. środowisko testowe:
# https://wykazpodatnikowvat-test.mf.gov.pl/api).
MF_URLS = [u for u in [os.environ.get("TP_MF_URL"), "https://wykazpodatnikowvat.mf.gov.pl/api", "https://wl-api.mf.gov.pl/api"] if u]
VIES_URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{num}"
KRS_URL = "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/{krs}?rejestr={rej}&format=json"
TIMEOUT = 20
HEADERS = {"Accept": "application/json", "User-Agent": "TabelePorownawcze/1.0"}


class ApiError(Exception):
    pass


def _get(url: str) -> dict:
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise _Unreachable(f"Brak połączenia z usługą: {e}") from e
    try:
        data = r.json()
    except ValueError:
        raise ApiError(f"Nieprawidłowa odpowiedź usługi (HTTP {r.status_code})")
    exc = data.get("exception") if isinstance(data, dict) else None
    if r.status_code >= 400 or exc:
        src = exc if isinstance(exc, dict) else (data if isinstance(data, dict) else {})
        msg = src.get("message")
        code = src.get("code")
        raise ApiError(f"{code or 'HTTP ' + str(r.status_code)}: {msg or 'błąd usługi'}")
    return data


class _Unreachable(ApiError):
    pass


def _get_mf(path: str) -> dict:
    """Odpytuje kolejne adresy API MF; przechodzi do następnego tylko przy braku połączenia."""
    last = None
    for base in MF_URLS:
        try:
            return _get(base.rstrip("/") + path)
        except _Unreachable as e:
            last = e
    raise ApiError(
        "Brak połączenia z API białej listy VAT (" + MF_URLS[0] + "). Sprawdź internet lub serwer proxy w firmie. Szczegóły: " + str(last)
    )


def parse_address(addr: str | None) -> dict:
    """'UL. PROSTA 1, 00-950 WARSZAWA' -> {address, postal_code, city}"""
    out = {"address": addr or "", "postal_code": "", "city": ""}
    if not addr:
        return out
    m = re.search(r"(\d{2}-\d{3})\s+(.+)$", addr.strip())
    if m:
        out["postal_code"] = m.group(1)
        out["city"] = m.group(2).strip()
        street = addr[: m.start()].strip().rstrip(",").strip()
        out["address"] = street or addr
    return out


def _person(p: dict) -> str:
    if not p:
        return ""
    if p.get("companyName"):
        return p["companyName"]
    return " ".join(x for x in [p.get("firstName"), p.get("lastName")] if x)


def mf_search_nip(nip: str, on_date: str | None = None) -> dict:
    """Pobiera dane podmiotu z białej listy VAT. Zwraca słownik pól kontrahenta + 'raw'."""
    n = db.norm_nip(nip)
    if not db.valid_nip(n):
        raise ApiError("Nieprawidłowy NIP (błędna suma kontrolna lub długość).")
    d = on_date or date.today().isoformat()
    data = _get_mf(f"/search/nip/{n}?date={d}")
    res = data.get("result") or {}
    s = res.get("subject")
    if not s:
        raise ApiError("Podmiot o tym NIP nie figuruje w wykazie podatników VAT (biała lista).")
    addr = parse_address(s.get("workingAddress") or s.get("residenceAddress"))
    reps = [_person(p) for p in (s.get("representatives") or [])]
    reps += [_person(p) + " (prokurent)" for p in (s.get("authorizedClerks") or [])]
    reps += [_person(p) + " (wspólnik)" for p in (s.get("partners") or [])]
    status = s.get("statusVat") or ""
    if s.get("removalDate"):
        status = f"{status} (wykreślony {s.get('removalDate')}: {s.get('removalBasis') or ''})".strip()
    return {
        "name": s.get("name") or "",
        "nip": db.fmt_nip(s.get("nip") or n),
        "regon": s.get("regon") or "",
        "krs": s.get("krs") or "",
        "address": addr["address"],
        "postal_code": addr["postal_code"],
        "city": addr["city"],
        "country": "Polska",
        "vat_status": status,
        "vat_request_id": res.get("requestId") or "",
        "vat_checked_at": res.get("requestDateTime") or d,
        "bank_accounts": s.get("accountNumbers") or [],
        "has_virtual_accounts": bool(s.get("hasVirtualAccounts")),
        "representatives": [r for r in reps if r],
        "registration_date": s.get("registrationLegalDate") or "",
        "raw": data,
    }


def mf_check_account(nip: str, account: str, on_date: str | None = None) -> dict:
    n = db.norm_nip(nip)
    acc = re.sub(r"\D", "", account or "")
    if len(acc) != 26:
        raise ApiError("Numer rachunku musi mieć 26 cyfr (NRB).")
    d = on_date or date.today().isoformat()
    data = _get_mf(f"/check/nip/{n}/bank-account/{acc}?date={d}")
    res = data.get("result") or {}
    return {"assigned": res.get("accountAssigned") == "TAK", "request_id": res.get("requestId"), "date": res.get("requestDateTime") or d}


def vies_check(vat: str) -> dict:
    v = re.sub(r"[\s\-\.]", "", (vat or "").upper())
    m = re.match(r"^([A-Z]{2})([0-9A-Z]+)$", v)
    if not m:
        raise ApiError("Podaj numer VAT UE z prefiksem kraju, np. DE123456789.")
    cc, num = m.group(1), m.group(2)
    if cc == "GR":
        cc = "EL"
    data = _get(VIES_URL.format(cc=cc, num=num))
    valid = bool(data.get("isValid") or data.get("valid"))
    addr = (data.get("address") or "").replace("\n", ", ").strip(", ")
    return {
        "valid": valid,
        "vat_eu": cc + num,
        "name": (data.get("name") or "").strip() if data.get("name") not in ("---", None) else "",
        "address": addr if addr != "---" else "",
        "request_date": data.get("requestDate"),
        "error": data.get("userError"),
        "raw": data,
    }


def _rep_method(v) -> str:
    if isinstance(v, dict):
        return " ".join(str(x) for x in v.values() if isinstance(x, str))
    if isinstance(v, list):
        return " ".join(_rep_method(x) for x in v)
    return v or ""


def krs_fetch(krs: str) -> dict:
    k = re.sub(r"\D", "", krs or "").zfill(10)
    if not k.strip("0"):
        raise ApiError("Podaj numer KRS.")
    last = None
    for rej in ("P", "S"):
        try:
            data = _get(KRS_URL.format(krs=k, rej=rej))
            break
        except ApiError as e:
            last = e
            data = None
    if not data:
        raise last or ApiError("Nie znaleziono podmiotu w KRS.")
    odpis = data.get("odpis") or {}
    dane = odpis.get("dane") or {}
    d1 = dane.get("dzial1") or {}
    d2 = dane.get("dzial2") or {}
    d3 = dane.get("dzial3") or {}
    name = (d1.get("danePodmiotu") or {}).get("nazwa") or ""
    rep = d2.get("reprezentacja") or {}
    people = []
    for p in rep.get("sklad") or []:
        nm = " ".join(
            x
            for x in [
                (p.get("imiona") or {}).get("imie"),
                (p.get("imiona") or {}).get("imieDrugie"),
                (p.get("nazwisko") or {}).get("nazwiskoICzlon"),
                (p.get("nazwisko") or {}).get("nazwiskoCzlonDrugi"),
            ]
            if x
        )
        fn = p.get("funkcjaWOrganie") or ""
        people.append(f"{nm} – {fn}".strip(" –"))
    for p in (d2.get("prokurenci") or []):
        nm = " ".join(x for x in [(p.get("imiona") or {}).get("imie"), (p.get("nazwisko") or {}).get("nazwiskoICzlon")] if x)
        people.append(f"{nm} – prokurent ({p.get('rodzajProkury') or ''})".strip())
    pkd = []
    pd = d3.get("przedmiotDzialalnosci") or {}
    for key in ("przedmiotPrzewazajacejDzialalnosci", "przedmiotPozostalejDzialalnosci"):
        for x in pd.get(key) or []:
            code = ".".join(str(x.get(k2) or "") for k2 in ("kodDzial", "kodKlasa", "kodPodklasa")).strip(".")
            pkd.append(f"{code} {x.get('opis') or ''}".strip())
    return {
        "krs": k,
        "name": name,
        "representation_method": _rep_method(rep.get("sposobReprezentacji")),
        "representatives": people,
        "pkd": pkd[:15],
    }
