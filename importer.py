"""Import tabel porównawczych z istniejących plików Excel.

Obsługiwane formaty:
* .xlsm / .xlsx – eksport TP z SAP (arkusz „T.P.” + „Kontrahenci”),
* .xls / .xlsx  – prosty formularz „TABELA PORÓWNAWCZA” (oferenci co 2 kolumny od kolumny E).
Hasła i inne dane techniczne z ukrytych arkuszy nie są odczytywane.
"""
from __future__ import annotations

import re
from datetime import date, datetime

import db


class ImportErrorTP(Exception):
    pass


# ---------- odczyt siatki komórek ----------

def _grid_openpyxl(path, sheet_pred):
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True, keep_vba=False)
    out = {}
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        if not sheet_pred(ws.title):
            continue
        g = {}
        for row in ws.iter_rows():
            for c in row:
                if c.value not in (None, "") and hasattr(c, "row"):
                    g[(c.row, c.column)] = c.value
        out[ws.title] = g
    wb.close()
    return out


def _grid_xlrd(path):
    import xlrd

    wb = xlrd.open_workbook(path)
    out = {}
    for sh in wb.sheets():
        if sh.visibility != 0:
            continue
        g = {}
        for r in range(sh.nrows):
            for c in range(sh.ncols):
                v = sh.cell_value(r, c)
                if v not in ("", None):
                    if sh.cell_type(r, c) == xlrd.XL_CELL_DATE:
                        try:
                            v = xlrd.xldate_as_datetime(v, wb.datemode)
                        except Exception:
                            pass
                    g[(r + 1, c + 1)] = v
        out[sh.name] = g
    return out


def _s(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return str(v).replace("_x000D_", "").replace("\xa0", " ").replace("\t", " ").strip()


def _f(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("\xa0", "").replace(" ", "").replace(",", ".")
    s = s.split("\n")[0]
    try:
        return float(s)
    except ValueError:
        return None


def _find(g, pred, col=None):
    for (r, c), v in sorted(g.items()):
        if col is not None and c != col:
            continue
        if isinstance(v, str) and pred(v):
            return r, c
    return None


def _starts(prefix):
    p = prefix.lower()
    return lambda v: v.strip().lower().startswith(p)


# ---------- format SAP (T.P.) ----------

def _parse_sap(g, kontr):
    tp = {
        "number": _s(g.get((1, 9))),
        "title": _s(g.get((2, 7))),
        "product": _s(g.get((3, 7))),
        "purchase_type": _s(g.get((4, 7))),
        "region": _s(g.get((5, 7))),
        "contract_name": _s(g.get((6, 7))),
        "contract_code": _s(g.get((7, 7))),
        "responsible": _s(g.get((6, 19))),
        "table_date": _s(g.get((7, 19))),
        "status": "Zatwierdzona" if _s(g.get((1, 22))).lower().startswith("zatwierdz") else "Robocza",
        "currency": _s(g.get((4, 21))) or "PLN",
    }
    bm = _f(g.get((5, 19)))
    tp["budget_manual"] = bm if bm else None
    # kolumny dostawców: wiersz 8 'DOSTAWCA' od kolumny P (16) co 3
    sup_cols = sorted(c for (r, c), v in g.items() if r == 8 and isinstance(v, str) and v.strip().upper() == "DOSTAWCA")
    offers = []
    for c in sup_cols:
        name = _s(g.get((9, c)))
        if not name:
            continue
        offers.append(
            {
                "col": c,
                "name": name,
                "phone": _s(g.get((10, c + 1))),
                "person": _s(g.get((11, c + 1))),
                "nip": _s(g.get((12, c + 1))),
            }
        )
    # pozycje: od wiersza 14 do znacznika X1
    end = _find(g, lambda v: v.strip() == "X1", col=1)
    end_row = end[0] if end else 200
    items = []
    for r in range(14, end_row):
        desc = _s(g.get((r, 4)))
        if not desc and g.get((r, 1)) is None:
            continue
        it = {
            "description": desc or _s(g.get((r, 3))),
            "qty": _f(g.get((r, 5))) or 1,
            "unit": _s(g.get((r, 6))),
            "budget_price": _f(g.get((r, 7))),
            "prices": [],
        }
        for o in offers:
            it["prices"].append(_f(g.get((r, o["col"]))))
        items.append(it)
    # podsumowanie
    def row_of(label):
        x = _find(g, _starts(label), col=2)
        return x[0] if x else None

    r_init = row_of("Wartość początkowa")
    r_pay = row_of("Forma i termin")
    r_rem = row_of("Uwagi")
    r_fin = row_of("Koszty finansowe")
    for o in offers:
        c = o["col"]
        o["initial_value_manual"] = _f(g.get((r_init, c))) if r_init else None
        pay = _s(g.get((r_pay, c))) if r_pay else ""
        if ";" in pay:
            a, b = pay.split(";", 1)
            o["payment_form"], o["payment_term"] = a.strip(), b.strip()
        else:
            o["payment_form"], o["payment_term"] = pay, ""
        o["comments"] = _s(g.get((r_rem, c))) if r_rem else ""
        o["financial_costs"] = _s(g.get((r_fin, c))) if r_fin else ""
    # wybrany kontrahent
    sel_name = None
    x = _find(g, _starts("Wybrani kontrahenci"), col=2)
    if x:
        v = _s(g.get((x[0] + 1, 2)))
        if ":" in v:
            sel_name = v.split(":", 1)[1].strip()
        just = _s(g.get((x[0] + 1, 9)))
        # usuń nagłówki komentarza SAP
        just = re.sub(r"Dodał komentarz:.*", "", just).strip()
        tp["justification"] = just.split("\n", 1)[1].strip() if "\n" in just else just
    # akceptacje
    approvers = []
    x = _find(g, _starts("Proces akceptacji"), col=1)
    if x:
        r = x[0] + 1
        while (r, 8) in g:
            dt = g.get((r, 19))
            approvers.append({"stage": "Akceptuje", "role": _s(g.get((r, 8))), "name": _s(g.get((r, 12))), "decision": _s(g.get((r, 16))), "date": dt.strftime("%Y-%m-%d %H:%M") if isinstance(dt, datetime) else _s(dt)})
            r += 1
    tp["approvers"] = approvers
    # dane z arkusza Kontrahenci
    if kontr:
        heads = {c: _s(v) for (r, c), v in kontr.items() if r == 1}
        idx = {v: c for c, v in heads.items()}
        rows = sorted({r for (r, c) in kontr if r > 1})
        for r in rows:
            nm = _s(kontr.get((r, idx.get("Nazwa", 5))))
            for o in offers:
                if o["name"] == nm:
                    o["email"] = _s(kontr.get((r, idx.get("E-mail", 14))))
                    o["city"] = _s(kontr.get((r, idx.get("Miasto", 13))))
                    o["region"] = _s(kontr.get((r, idx.get("Region", 12))))
                    o["country"] = _s(kontr.get((r, idx.get("Kraj", 11)))) or "Polska"
                    o["qualification"] = _s(kontr.get((r, idx.get("Ozn. Statusu kwalifikacji", 10))))
                    o["code"] = _s(kontr.get((r, idx.get("Kod dostawcy", 4))))
    return tp, offers, items, sel_name


# ---------- format prosty (Elbląg) ----------

def _parse_simple(g):
    tp = {"contract_name": _s(g.get((2, 1)))}
    title_cell = _find(g, lambda v: "tabela porównawcza" in v.lower())
    if title_cell:
        t = _s(g[title_cell]).split("\n")[0]
        m = re.search(r"nr\s*([\w/\-\.]+)\s*[-–]\s*(.+)", t, re.I)
        if m:
            tp["number"], tp["title"] = m.group(1), m.group(2).strip()
        else:
            tp["title"] = t
    task = _find(g, lambda v: v.lower().startswith("nr zad"))
    if task:
        tp["task_number"] = _s(g[task]).split("zad", 1)[1].strip(" .:")
        if set(tp["task_number"]) <= set(".… "):
            tp["task_number"] = ""
    dt = _find(g, lambda v: v.lower().startswith("data/date"))
    if dt:
        m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", _s(g[dt]))
        if m:
            tp["table_date"] = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    # wiersz nazw oferentów = wiersz z 'ZAKRES/ SCOPE'
    hdr = _find(g, lambda v: v.upper().startswith("ZAKRES"))
    hr = hdr[0] if hdr else 5
    rec = _find(g, lambda v: v.lower().startswith("rekomendow"))
    bud = _find(g, lambda v: v.lower().startswith("planowany bud"))
    rec_col = rec[1] if rec else 999
    offers = []
    c = 5
    while c < rec_col:
        name = _s(g.get((hr, c)))
        if name:
            offers.append({"col": c, "name": name, "phone": _s(g.get((hr + 1, c + 1))), "email": _s(g.get((hr + 2, c + 1))), "person": _s(g.get((hr + 3, c + 1))), "nip": _s(g.get((hr + 4, c + 1)))})
        c += 2
    # pozycje
    desc_hdr = _find(g, _starts("Opis pozycji"))
    start = (desc_hdr[0] + 1) if desc_hdr else 13
    items = []
    r = start
    while isinstance(g.get((r, 1)), (int, float)):
        it = {"description": _s(g.get((r, 2))), "unit": _s(g.get((r, 3))), "qty": _f(g.get((r, 4))) or 1, "prices": [_f(g.get((r, o["col"]))) for o in offers]}
        it["budget_price"] = _f(g.get((r, bud[1]))) if bud else None
        items.append(it)
        r += 1
    if bud:
        tot = _find(g, _starts("Wartość oferty wg cen"), col=1)
        if tot and not any(i["budget_price"] for i in items):
            tp["budget_manual"] = _f(g.get((tot[0], bud[1] + 1)))

    def lab(prefix):
        x = _find(g, _starts(prefix), col=1)
        return x[0] if x else None

    r_init = lab("Wartość początkowa")
    r_after = lab("Wartość oferty po upustach")
    r_neg = lab("Upusty negocjacyjne")
    r_oth = lab("Upusty pozostałe")
    r_pay = lab("Forma i termin")
    r_bond = lab("ZATRZYMANIA")
    r_val = lab("Data ważności")
    r_cur = lab("Waluty")
    r_prot = lab("Protokól") or lab("Protokół")
    r_com = lab("Uwagi")
    for oi, o in enumerate(offers):
        c = o["col"]
        items_sum = sum((it["qty"] or 0) * (it["prices"][oi] or 0) for it in items)
        init_v = _f(g.get((r_init, c))) if r_init else None
        after_v = _f(g.get((r_after, c))) if r_after else None
        neg_v = _f(g.get((r_neg, c))) if r_neg else None
        if after_v is not None:
            # wartość po negocjacjach z arkusza ma pierwszeństwo – upust "kwotowy" to różnica
            o["extra_neg_discount"] = round(items_sum - after_v, 2) or None
        else:
            o["extra_neg_discount"] = neg_v
        if init_v is not None and abs(init_v - items_sum) > 0.005:
            o["initial_value_manual"] = init_v
        o["other_discounts"] = _f(g.get((r_oth, c))) if r_oth else None
        o["payment_form"] = _s(g.get((r_pay, c))) if r_pay else ""
        o["payment_term"] = _s(g.get((r_pay, c + 1))) if r_pay else ""
        o["performance_bond"] = _s(g.get((r_bond, c))) if r_bond else ""
        o["validity"] = _s(g.get((r_val, c))) if r_val else ""
        o["currency"] = _s(g.get((r_cur, c))) if r_cur else ""
        o["comments"] = " ".join(x for x in [_s(g.get((r_com, c))) if r_com else "", ("Protokół: " + _s(g.get((r_prot, c)))) if r_prot and g.get((r_prot, c)) else ""] if x)
    sel = _find(g, _starts("Nazwa / NAME"), col=1)
    sel_name = None
    if sel:
        sel_name = next((_s(g.get((sel[0], cc))) for cc in range(2, 10) if g.get((sel[0], cc))), None)
    just = _find(g, _starts("Uzasadnienie"), col=1)
    if just:
        tp["justification"] = next((_s(g.get((just[0], cc))) for cc in range(2, 10) if g.get((just[0], cc))), "")
    inq = _find(g, _starts("Zapytania wysłano"), col=1)
    approvers = []
    if inq:
        tp["inquiries_sent_to"] = _s(g[inq]).split("/", 1)[-1].strip()
        r = inq[0]
        for cc in range(2, 30):
            role = _s(g.get((r, cc)))
            if role:
                name = next((_s(g.get((rr, cc))) for rr in range(r + 1, r + 4) if g.get((rr, cc))), "")
                pos = role.split("/")[0].strip() if "/" in role else role
                stage = "Sporządził" if not approvers and "SPECJALISTA" in pos.upper() else ("Zatwierdza" if "GENERALNY" in pos.upper() or "ZARZĄD" in pos.upper() else "Akceptuje")
                approvers.append({"stage": stage, "role": pos.capitalize() if pos.isupper() else pos, "name": name})
    tp["approvers"] = approvers
    return tp, offers, items, sel_name


# ---------- zapis do bazy ----------

def _upsert_contractor(con, o) -> int:
    nip = db.fmt_nip(o.get("nip")) if db.norm_nip(o.get("nip")) else ""
    c = None
    if nip:
        c = db.row(con, "SELECT * FROM contractors WHERE replace(nip,'-','') = ?", (db.norm_nip(nip),))
    if not c:
        c = db.row(con, "SELECT * FROM contractors WHERE lower(name) = lower(?)", (o["name"],))
    data = {
        "name": o["name"],
        "nip": nip,
        "code": o.get("code") or "",
        "email": o.get("email") or "",
        "city": o.get("city") or "",
        "region": o.get("region") or "",
        "country": o.get("country") or "Polska",
        "updated_at": db.now(),
    }
    if o.get("qualification"):
        data["qualification"] = o["qualification"]
    if c:
        cid = c["id"]
        db.update(con, "contractors", cid, {k: v for k, v in data.items() if v and not c.get(k)})
    else:
        data["created_at"] = db.now()
        cid = db.insert(con, "contractors", data)
    contact_id = None
    if o.get("person"):
        ex = db.row(con, "SELECT id FROM contacts WHERE contractor_id = ? AND lower(trim(name)) = lower(trim(?))", (cid, o["person"]))
        if ex:
            contact_id = ex["id"]
        else:
            contact_id = db.insert(con, "contacts", {"contractor_id": cid, "name": o["person"].strip(), "phone": o.get("phone") or "", "email": o.get("email") or "", "is_primary": 1})
    return cid, contact_id


def import_file(con, path: str, filename: str) -> int:
    fn = filename.lower()
    if fn.endswith(".xls"):
        sheets = _grid_xlrd(path)
    else:
        sheets = _grid_openpyxl(path, lambda t: True)
    if "T.P." in sheets:
        tp, offers, items, sel_name = _parse_sap(sheets["T.P."], sheets.get("Kontrahenci"))
    else:
        name = next((n for n in sheets if "TABELA" in n.upper()), None) or next(iter(sheets), None)
        if not name:
            raise ImportErrorTP("Plik nie zawiera arkuszy z danymi.")
        tp, offers, items, sel_name = _parse_simple(sheets[name])
    if not offers and not any(it.get("description") for it in items):
        raise ImportErrorTP("Plik wygląda na pusty szablon – brak oferentów i pozycji do zaimportowania.")
    if not offers and not items:
        raise ImportErrorTP("Nie rozpoznano układu tabeli porównawczej w pliku.")
    import json

    tp["approvers"] = json.dumps(tp.get("approvers") or [], ensure_ascii=False)
    tp["created_at"] = tp["updated_at"] = db.now()
    tp.setdefault("status", "Robocza")
    tp.setdefault("currency", "PLN")
    tp["comments"] = f"Zaimportowano z pliku {filename}"
    tid = db.insert(con, "tables", tp)
    item_ids = []
    for i, it in enumerate(items, 1):
        item_ids.append(db.insert(con, "items", {"table_id": tid, "pos": i, "description": it["description"], "unit": it["unit"], "qty": it["qty"], "budget_price": it.get("budget_price")}))
    sel_offer = None
    for i, o in enumerate(offers):
        cid, contact_id = _upsert_contractor(con, o)
        oid = db.insert(
            con,
            "offers",
            {
                "table_id": tid,
                "pos": i + 1,
                "contractor_id": cid,
                "contact_id": contact_id,
                "initial_value_manual": o.get("initial_value_manual"),
                "extra_neg_discount": o.get("extra_neg_discount"),
                "other_discounts": o.get("other_discounts"),
                "payment_form": o.get("payment_form"),
                "payment_term": o.get("payment_term"),
                "performance_bond": o.get("performance_bond"),
                "validity": o.get("validity"),
                "currency": o.get("currency") or tp["currency"],
                "financial_costs": o.get("financial_costs"),
                "comments": o.get("comments"),
            },
        )
        for it, iid in zip(items, item_ids):
            p = it["prices"][i]
            if p is not None:
                con.execute("INSERT INTO prices(offer_id, item_id, price_initial, price_final) VALUES (?,?,?,?)", (oid, iid, None, p))
        if sel_name and o["name"].strip().lower() == sel_name.strip().lower():
            sel_offer = oid
    if sel_offer:
        db.update(con, "tables", tid, {"selected_offer_id": sel_offer})
    return tid
