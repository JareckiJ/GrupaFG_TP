"""Baza danych SQLite aplikacji Tabele Porównawcze."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime

DATA_DIR = os.environ.get("TP_DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "dane")
DB_PATH = os.path.join(DATA_DIR, "tabele.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS contractors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT,
    name TEXT NOT NULL,
    nip TEXT,
    regon TEXT,
    krs TEXT,
    vat_eu TEXT,
    country TEXT DEFAULT 'Polska',
    region TEXT,
    city TEXT,
    postal_code TEXT,
    address TEXT,
    phone TEXT,
    email TEXT,
    website TEXT,
    kind TEXT DEFAULT 'Podwykonawca',
    categories TEXT,
    qualification TEXT DEFAULT 'brak kwalifikacji',
    rating INTEGER,
    blocked INTEGER DEFAULT 0,
    notes TEXT,
    vat_status TEXT,
    vat_checked_at TEXT,
    vat_request_id TEXT,
    bank_accounts TEXT,
    representatives TEXT,
    registration_date TEXT,
    gov_raw TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_contr_nip ON contractors(nip);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contractor_id INTEGER NOT NULL REFERENCES contractors(id) ON DELETE CASCADE,
    name TEXT,
    position TEXT,
    phone TEXT,
    email TEXT,
    is_primary INTEGER DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS tables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT,
    title TEXT,
    kind TEXT DEFAULT 'Roboty',
    product TEXT,
    contract_name TEXT,
    contract_code TEXT,
    task_number TEXT,
    region TEXT,
    purchase_type TEXT,
    responsible TEXT,
    table_date TEXT,
    offers_deadline TEXT,
    currency TEXT DEFAULT 'PLN',
    budget_manual REAL,
    status TEXT DEFAULT 'Robocza',
    selected_offer_id INTEGER,
    justification TEXT,
    inquiries_sent_to TEXT,
    comments TEXT,
    approvers TEXT,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_id INTEGER NOT NULL REFERENCES tables(id) ON DELETE CASCADE,
    pos INTEGER,
    description TEXT,
    unit TEXT,
    qty REAL DEFAULT 1,
    budget_price REAL,
    award_offer_id INTEGER
);

CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_id INTEGER NOT NULL REFERENCES tables(id) ON DELETE CASCADE,
    pos INTEGER,
    contractor_id INTEGER REFERENCES contractors(id),
    contact_id INTEGER,
    offer_number TEXT,
    offer_date TEXT,
    initial_value_manual REAL,
    extra_neg_discount REAL,
    other_discounts REAL,
    payment_form TEXT,
    payment_term TEXT,
    performance_bond TEXT,
    validity TEXT,
    warranty TEXT,
    execution_term TEXT,
    currency TEXT,
    exchange_rate REAL,
    financial_costs TEXT,
    comments TEXT,
    received INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS prices (
    offer_id INTEGER NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    price_initial REAL,
    price_final REAL,
    PRIMARY KEY (offer_id, item_id)
);

CREATE TABLE IF NOT EXISTS people (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    position TEXT,
    department TEXT,
    email TEXT,
    phone TEXT,
    default_stage TEXT,
    active INTEGER DEFAULT 1,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS negotiations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_id INTEGER NOT NULL REFERENCES tables(id) ON DELETE CASCADE,
    offer_id INTEGER REFERENCES offers(id) ON DELETE CASCADE,
    number TEXT,
    neg_date TEXT,
    place TEXT,
    mode TEXT,
    participants_our TEXT,
    participants_their TEXT,
    subject TEXT,
    findings TEXT,
    agreed_terms TEXT,
    conclusions TEXT,
    round INTEGER DEFAULT 1,
    created_at TEXT
);
"""

DEFAULT_SETTINGS = {
    "company_name": "",
    "company_address": "",
    "company_nip": "",
    "default_currency": "PLN",
    "default_payment_form": "przelew",
    "default_payment_term": "30 dni od daty otrzymania faktury",
    "default_justification": "Oferta rekomendowana – najkorzystniejsza cenowo i warunkowo",
    "approver_roles": [
        "Kierownik Budowy / Kierownik Projektu",
        "Dyrektor ds. Ofertowania i Przygotowania Produkcji",
        "Dyrektor Operacyjny",
        "Dyrektor Generalny",
    ],
    "approval_stages": ["Sporządził", "Akceptuje", "Opiniuje / akceptuje", "Zatwierdza"],
    "default_path": [
        {"stage": "Sporządził", "role": "", "person_id": None},
        {"stage": "Akceptuje", "role": "Kierownik Budowy", "person_id": None},
        {"stage": "Akceptuje", "role": "Kierownik Projektu", "person_id": None},
        {"stage": "Opiniuje / akceptuje", "role": "Dyrektor Działu Drogowego", "person_id": None},
        {"stage": "Opiniuje / akceptuje", "role": "Dyrektor", "person_id": None},
        {"stage": "Zatwierdza", "role": "Zarząd Spółki", "person_id": None},
    ],
    "qualification_statuses": [
        "brak kwalifikacji",
        'kwalifikacja wstępna "W"',
        'kwalifikowany "K"',
        "zdyskwalifikowany",
    ],
    "statuses": ["Robocza", "Zapytania wysłane", "W negocjacjach", "Do akceptacji", "Zatwierdzona", "Odrzucona", "Anulowana"],
}


def build_path(con, settings: dict, responsible: str = "") -> list:
    """Ścieżka akceptacji dla nowej TP na podstawie ścieżki domyślnej z ustawień."""
    out = []
    for e in settings.get("default_path") or []:
        person = None
        if e.get("person_id"):
            person = row(con, "SELECT * FROM people WHERE id = ?", (e["person_id"],))
        name = person["name"] if person else ""
        role = e.get("role") or (person["position"] if person else "") or ""
        if not name and e.get("stage") == "Sporządził" and responsible:
            name = responsible
            pr = row(con, "SELECT * FROM people WHERE lower(name) = lower(?)", (responsible,))
            if pr:
                role = role or pr.get("position") or ""
                person = pr
        out.append({"stage": e.get("stage") or "", "role": role, "name": name, "person_id": person["id"] if person else None, "decision": "", "date": ""})
    return out


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init() -> None:
    with connect() as con:
        con.executescript(SCHEMA)
        for k, v in DEFAULT_SETTINGS.items():
            con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))


def rows(con, sql, params=()):
    return [dict(r) for r in con.execute(sql, params).fetchall()]


def row(con, sql, params=()):
    r = con.execute(sql, params).fetchone()
    return dict(r) if r else None


def get_settings(con) -> dict:
    out = {}
    for r in con.execute("SELECT key, value FROM settings"):
        try:
            out[r["key"]] = json.loads(r["value"])
        except Exception:
            out[r["key"]] = r["value"]
    return out


def save_settings(con, data: dict) -> None:
    for k, v in data.items():
        con.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))


def columns(con, table: str) -> list[str]:
    return [r[1] for r in con.execute(f"PRAGMA table_info({table})")]


def insert(con, table: str, data: dict) -> int:
    cols = [c for c in columns(con, table) if c in data and c != "id"]
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})"
    cur = con.execute(sql, [data[c] for c in cols])
    return cur.lastrowid


def update(con, table: str, id_: int, data: dict) -> None:
    cols = [c for c in columns(con, table) if c in data and c != "id"]
    if not cols:
        return
    sql = f"UPDATE {table} SET {', '.join(c + ' = ?' for c in cols)} WHERE id = ?"
    con.execute(sql, [data[c] for c in cols] + [id_])


def norm_nip(nip) -> str:
    if nip is None:
        return ""
    if isinstance(nip, float):
        nip = str(int(nip))
    s = "".join(ch for ch in str(nip) if ch.isdigit())
    return s


def fmt_nip(nip) -> str:
    s = norm_nip(nip)
    if len(s) == 10:
        return f"{s[0:3]}-{s[3:6]}-{s[6:8]}-{s[8:10]}"
    return str(nip or "")


def valid_nip(nip) -> bool:
    s = norm_nip(nip)
    if len(s) != 10:
        return False
    w = [6, 5, 7, 2, 3, 4, 5, 6, 7]
    c = sum(int(s[i]) * w[i] for i in range(9)) % 11
    return c != 10 and c == int(s[9])
