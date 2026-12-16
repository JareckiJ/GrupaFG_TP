"""Tabele Porównawcze – serwer aplikacji (Flask).

Uruchomienie:  python app.py   (domyślnie http://127.0.0.1:5050)
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import webbrowser

from flask import Flask, Response, jsonify, request, send_from_directory

import calc
import db
import export_docx
import export_pdf
import export_xlsx
import gov_api
import importer
import report_data

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(BASE, "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
app.json.ensure_ascii = False


def err(msg, code=400):
    return jsonify({"error": msg}), code


@app.errorhandler(gov_api.ApiError)
def _api_error(e):
    return err(str(e), 502)


@app.errorhandler(importer.ImportErrorTP)
def _imp_error(e):
    return err(str(e), 422)


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ---------------- ustawienia ----------------

@app.get("/api/settings")
def settings_get():
    with db.connect() as con:
        return jsonify(db.get_settings(con))


@app.put("/api/settings")
def settings_put():
    with db.connect() as con:
        db.save_settings(con, request.get_json(force=True) or {})
        return jsonify(db.get_settings(con))


# ---------------- kontrahenci ----------------

CONTRACTOR_FIELDS = [
    "code", "name", "nip", "regon", "krs", "vat_eu", "country", "region", "city", "postal_code", "address", "phone", "email",
    "website", "kind", "categories", "qualification", "rating", "blocked", "notes", "vat_status", "vat_checked_at",
    "vat_request_id", "bank_accounts", "representatives", "registration_date",
]


def _contractor_payload(data: dict) -> dict:
    out = {k: data.get(k) for k in CONTRACTOR_FIELDS if k in data}
    for k in ("bank_accounts", "representatives"):
        if isinstance(out.get(k), list):
            out[k] = json.dumps(out[k], ensure_ascii=False)
    if out.get("nip") and db.norm_nip(out["nip"]) and len(db.norm_nip(out["nip"])) == 10:
        out["nip"] = db.fmt_nip(out["nip"])
    return out


def _contractor_out(con, c: dict) -> dict:
    for k in ("bank_accounts", "representatives"):
        try:
            c[k] = json.loads(c.get(k) or "[]")
        except Exception:
            c[k] = []
    c["contacts"] = db.rows(con, "SELECT * FROM contacts WHERE contractor_id = ? ORDER BY is_primary DESC, id", (c["id"],))
    c["offers_count"] = con.execute("SELECT COUNT(*) FROM offers WHERE contractor_id = ?", (c["id"],)).fetchone()[0]
    c["won_count"] = con.execute(
        "SELECT COUNT(*) FROM tables t JOIN offers o ON o.id = t.selected_offer_id WHERE o.contractor_id = ?", (c["id"],)
    ).fetchone()[0]
    c.pop("gov_raw", None)
    return c


@app.get("/api/contractors")
def contractors_list():
    q = (request.args.get("q") or "").strip().lower()
    with db.connect() as con:
        sql = """SELECT c.*, (SELECT name FROM contacts WHERE contractor_id = c.id ORDER BY is_primary DESC, id LIMIT 1) AS contact_name,
                 (SELECT COUNT(*) FROM offers WHERE contractor_id = c.id) AS offers_count
                 FROM contractors c"""
        params = []
        if q:
            like = f"%{q}%"
            sql += """ WHERE lower(c.name) LIKE ? OR replace(c.nip,'-','') LIKE ? OR lower(ifnull(c.city,'')) LIKE ?
                       OR lower(ifnull(c.categories,'')) LIKE ? OR lower(ifnull(c.code,'')) LIKE ?
                       OR c.id IN (SELECT contractor_id FROM contacts WHERE lower(ifnull(name,'')) LIKE ? OR lower(ifnull(email,'')) LIKE ?)"""
            params = [like, f"%{db.norm_nip(q) or q}%", like, like, like, like, like]
        sql += " ORDER BY lower(c.name)"
        res = db.rows(con, sql, params)
        for c in res:
            c.pop("gov_raw", None)
        return jsonify(res)


@app.get("/api/contractors/<int:cid>")
def contractor_get(cid):
    with db.connect() as con:
        c = db.row(con, "SELECT * FROM contractors WHERE id = ?", (cid,))
        if not c:
            return err("Nie znaleziono kontrahenta", 404)
        c = _contractor_out(con, c)
        c["history"] = db.rows(
            con,
            """SELECT t.id, t.number, t.title, t.table_date, t.status, o.id AS offer_id, (t.selected_offer_id = o.id) AS won
               FROM offers o JOIN tables t ON t.id = o.table_id WHERE o.contractor_id = ? ORDER BY t.id DESC""",
            (cid,),
        )
        for h in c["history"]:
            tt = calc.load_table(con, h["id"])
            o = next((x for x in tt["offers"] if x["id"] == h["offer_id"]), None)
            h["value_final"] = o["value_final"] if o else None
            h["rank"] = o["rank"] if o else None
        return jsonify(c)


@app.post("/api/contractors")
def contractor_create():
    data = request.get_json(force=True) or {}
    if not (data.get("name") or "").strip():
        return err("Podaj nazwę kontrahenta")
    with db.connect() as con:
        nip = db.norm_nip(data.get("nip"))
        if nip:
            ex = db.row(con, "SELECT id, name FROM contractors WHERE replace(nip,'-','') = ?", (nip,))
            if ex:
                return err(f"Kontrahent z tym NIP już istnieje: {ex['name']}", 409)
        p = _contractor_payload(data)
        p["created_at"] = p["updated_at"] = db.now()
        cid = db.insert(con, "contractors", p)
        for ct in data.get("contacts") or []:
            ct["contractor_id"] = cid
            db.insert(con, "contacts", ct)
        return jsonify(_contractor_out(con, db.row(con, "SELECT * FROM contractors WHERE id = ?", (cid,))))


@app.put("/api/contractors/<int:cid>")
def contractor_update(cid):
    data = request.get_json(force=True) or {}
    with db.connect() as con:
        p = _contractor_payload(data)
        p["updated_at"] = db.now()
        db.update(con, "contractors", cid, p)
        return jsonify(_contractor_out(con, db.row(con, "SELECT * FROM contractors WHERE id = ?", (cid,))))


@app.delete("/api/contractors/<int:cid>")
def contractor_delete(cid):
    with db.connect() as con:
        n = con.execute("SELECT COUNT(*) FROM offers WHERE contractor_id = ?", (cid,)).fetchone()[0]
        if n:
            return err(f"Kontrahent występuje w {n} ofertach – nie można go usunąć. Możesz go zablokować.", 409)
        con.execute("DELETE FROM contractors WHERE id = ?", (cid,))
        return jsonify({"ok": True})


@app.post("/api/contractors/<int:cid>/contacts")
def contact_create(cid):
    data = request.get_json(force=True) or {}
    data["contractor_id"] = cid
    with db.connect() as con:
        if data.get("is_primary"):
            con.execute("UPDATE contacts SET is_primary = 0 WHERE contractor_id = ?", (cid,))
        i = db.insert(con, "contacts", data)
        return jsonify(db.row(con, "SELECT * FROM contacts WHERE id = ?", (i,)))


@app.put("/api/contacts/<int:i>")
def contact_update(i):
    data = request.get_json(force=True) or {}
    with db.connect() as con:
        if data.get("is_primary"):
            c = db.row(con, "SELECT contractor_id FROM contacts WHERE id = ?", (i,))
            con.execute("UPDATE contacts SET is_primary = 0 WHERE contractor_id = ?", (c["contractor_id"],))
        data.pop("contractor_id", None)
        db.update(con, "contacts", i, data)
        return jsonify(db.row(con, "SELECT * FROM contacts WHERE id = ?", (i,)))


@app.delete("/api/contacts/<int:i>")
def contact_delete(i):
    with db.connect() as con:
        con.execute("UPDATE offers SET contact_id = NULL WHERE contact_id = ?", (i,))
        con.execute("DELETE FROM contacts WHERE id = ?", (i,))
        return jsonify({"ok": True})


# ---------------- osoby (sporządzający, opiniujący, akceptujący) ----------------

PEOPLE_FIELDS = ["name", "position", "department", "email", "phone", "default_stage", "active", "notes"]


@app.get("/api/people")
def people_list():
    with db.connect() as con:
        return jsonify(db.rows(con, "SELECT * FROM people ORDER BY active DESC, lower(name)"))


@app.post("/api/people")
def people_create():
    data = request.get_json(force=True) or {}
    if not (data.get("name") or "").strip():
        return err("Podaj imię i nazwisko")
    with db.connect() as con:
        i = db.insert(con, "people", {k: data.get(k) for k in PEOPLE_FIELDS if k in data})
        return jsonify(db.row(con, "SELECT * FROM people WHERE id = ?", (i,)))


@app.put("/api/people/<int:i>")
def people_update(i):
    data = request.get_json(force=True) or {}
    with db.connect() as con:
        db.update(con, "people", i, {k: data.get(k) for k in PEOPLE_FIELDS if k in data})
        return jsonify(db.row(con, "SELECT * FROM people WHERE id = ?", (i,)))


@app.delete("/api/people/<int:i>")
def people_delete(i):
    with db.connect() as con:
        con.execute("DELETE FROM people WHERE id = ?", (i,))
        st = db.get_settings(con)
        path = [dict(e, person_id=None) if e.get("person_id") == i else e for e in st.get("default_path") or []]
        db.save_settings(con, {"default_path": path})
        return jsonify({"ok": True})


@app.get("/api/default-path")
def default_path():
    with db.connect() as con:
        return jsonify(db.build_path(con, db.get_settings(con), request.args.get("responsible") or ""))


# ---------------- rejestry publiczne ----------------

@app.get("/api/gov/nip/<nip>")
def gov_nip(nip):
    d = gov_api.mf_search_nip(nip, request.args.get("date"))
    d.pop("raw", None)
    with db.connect() as con:
        ex = db.row(con, "SELECT id, name FROM contractors WHERE replace(nip,'-','') = ?", (db.norm_nip(nip),))
        d["existing"] = ex
    return jsonify(d)


@app.post("/api/contractors/<int:cid>/refresh-vat")
def contractor_refresh_vat(cid):
    with db.connect() as con:
        c = db.row(con, "SELECT * FROM contractors WHERE id = ?", (cid,))
        if not c:
            return err("Nie znaleziono kontrahenta", 404)
        d = gov_api.mf_search_nip(c["nip"])
        upd = {
            "vat_status": d["vat_status"],
            "vat_checked_at": d["vat_checked_at"],
            "vat_request_id": d["vat_request_id"],
            "bank_accounts": json.dumps(d["bank_accounts"]),
            "representatives": json.dumps(d["representatives"], ensure_ascii=False),
            "gov_raw": json.dumps(d["raw"], ensure_ascii=False),
            "updated_at": db.now(),
        }
        for k in ("regon", "krs", "address", "postal_code", "city", "registration_date"):
            if d.get(k) and not c.get(k):
                upd[k] = d[k]
        db.update(con, "contractors", cid, upd)
        return jsonify(_contractor_out(con, db.row(con, "SELECT * FROM contractors WHERE id = ?", (cid,))))


@app.get("/api/gov/account")
def gov_account():
    return jsonify(gov_api.mf_check_account(request.args.get("nip", ""), request.args.get("account", "")))


@app.get("/api/gov/vies/<vat>")
def gov_vies(vat):
    d = gov_api.vies_check(vat)
    d.pop("raw", None)
    return jsonify(d)


@app.get("/api/gov/krs/<krs>")
def gov_krs(krs):
    return jsonify(gov_api.krs_fetch(krs))


# ---------------- tabele porównawcze ----------------

TABLE_FIELDS = [
    "number", "title", "kind", "product", "contract_name", "contract_code", "task_number", "region", "purchase_type",
    "responsible", "table_date", "offers_deadline", "currency", "budget_manual", "status", "selected_offer_id",
    "justification", "inquiries_sent_to", "comments", "approvers",
]
OFFER_FIELDS = [
    "contractor_id", "contact_id", "offer_number", "offer_date", "initial_value_manual", "extra_neg_discount", "other_discounts",
    "payment_form", "payment_term", "performance_bond", "validity", "warranty", "execution_term", "currency", "exchange_rate",
    "financial_costs", "comments", "received", "pos",
]


@app.get("/api/tables")
def tables_list():
    with db.connect() as con:
        res = []
        for t in db.rows(con, "SELECT id FROM tables ORDER BY id DESC"):
            x = calc.load_table(con, t["id"])
            sel = x.get("selected_offer")
            res.append(
                {
                    "id": x["id"],
                    "number": x["number"],
                    "title": x["title"],
                    "kind": x["kind"],
                    "contract_name": x["contract_name"],
                    "table_date": x["table_date"],
                    "status": x["status"],
                    "offers": len(x["offers"]),
                    "items": len(x["items"]),
                    "selected": (sel or {}).get("contractor", {}).get("name") if sel else None,
                    "recommended_value": x["recommended_value"],
                    "budget": x["budget_total"],
                    "currency": x["currency"],
                    "updated_at": x["updated_at"],
                }
            )
        return jsonify(res)


def _next_number(con):
    nums = [r[0] for r in con.execute("SELECT number FROM tables")]
    mx = 0
    for n in nums:
        m = re.match(r"^\s*(\d{1,4})\s*$", str(n or ""))
        if m:
            mx = max(mx, int(m.group(1)))
    return f"{mx + 1:02d}"


@app.post("/api/tables")
def table_create():
    data = request.get_json(force=True) or {}
    with db.connect() as con:
        st = db.get_settings(con)
        p = {k: data.get(k) for k in TABLE_FIELDS if k in data}
        p.setdefault("number", _next_number(con))
        p.setdefault("currency", st.get("default_currency") or "PLN")
        p.setdefault("status", "Robocza")
        p.setdefault("justification", st.get("default_justification") or "")
        from datetime import date

        p.setdefault("table_date", date.today().isoformat())
        p["approvers"] = json.dumps(data.get("approvers") or db.build_path(con, st, p.get("responsible") or ""), ensure_ascii=False)
        p["created_at"] = p["updated_at"] = db.now()
        tid = db.insert(con, "tables", p)
        db.insert(con, "items", {"table_id": tid, "pos": 1, "description": "", "unit": "kpl", "qty": 1})
        return jsonify(calc.load_table(con, tid))


@app.get("/api/tables/<int:tid>")
def table_get(tid):
    with db.connect() as con:
        t = calc.load_table(con, tid)
        if not t:
            return err("Nie znaleziono tabeli", 404)
        return jsonify(t)


@app.put("/api/tables/<int:tid>")
def table_save(tid):
    """Zapis całej tabeli: nagłówek + pozycje + oferty + ceny (jedna transakcja)."""
    data = request.get_json(force=True) or {}
    with db.connect() as con:
        if not db.row(con, "SELECT id FROM tables WHERE id = ?", (tid,)):
            return err("Nie znaleziono tabeli", 404)
        p = {k: data.get(k) for k in TABLE_FIELDS if k in data}
        if isinstance(p.get("approvers"), list):
            p["approvers"] = json.dumps(p["approvers"], ensure_ascii=False)
        p["updated_at"] = db.now()

        # pozycje
        item_map = {}
        if "items" in data:
            keep = []
            for i, it in enumerate(data["items"], 1):
                rec = {"table_id": tid, "pos": i, "description": it.get("description"), "unit": it.get("unit"), "qty": it.get("qty"), "budget_price": it.get("budget_price"), "award_offer_id": it.get("award_offer_id")}
                if it.get("id") and isinstance(it["id"], int) and db.row(con, "SELECT id FROM items WHERE id = ? AND table_id = ?", (it["id"], tid)):
                    db.update(con, "items", it["id"], rec)
                    iid = it["id"]
                else:
                    iid = db.insert(con, "items", rec)
                item_map[str(it.get("id") if it.get("id") is not None else it.get("tmp"))] = iid
                keep.append(iid)
            q = "DELETE FROM items WHERE table_id = ?" + (f" AND id NOT IN ({','.join('?' * len(keep))})" if keep else "")
            con.execute(q, [tid] + keep)
        # oferty
        offer_map = {}
        if "offers" in data:
            keep = []
            for i, o in enumerate(data["offers"], 1):
                rec = {k: o.get(k) for k in OFFER_FIELDS if k in o}
                rec["table_id"] = tid
                rec["pos"] = i
                if o.get("id") and isinstance(o["id"], int) and db.row(con, "SELECT id FROM offers WHERE id = ? AND table_id = ?", (o["id"], tid)):
                    db.update(con, "offers", o["id"], rec)
                    oid = o["id"]
                else:
                    oid = db.insert(con, "offers", rec)
                offer_map[str(o.get("id") if o.get("id") is not None else o.get("tmp"))] = oid
                keep.append(oid)
                for key, pr in (o.get("prices") or {}).items():
                    iid = item_map.get(str(key)) or (int(key) if str(key).isdigit() else None)
                    if not iid:
                        continue
                    con.execute(
                        "INSERT OR REPLACE INTO prices(offer_id, item_id, price_initial, price_final) VALUES (?,?,?,?)",
                        (oid, iid, pr.get("price_initial"), pr.get("price_final")),
                    )
            q = "DELETE FROM offers WHERE table_id = ?" + (f" AND id NOT IN ({','.join('?' * len(keep))})" if keep else "")
            con.execute(q, [tid] + keep)
            # przypisania pozycji do ofert (tymczasowe id)
            for it in data.get("items") or []:
                aw = it.get("award_offer_id")
                if aw is not None and str(aw) in offer_map:
                    iid = item_map.get(str(it.get("id") if it.get("id") is not None else it.get("tmp")))
                    con.execute("UPDATE items SET award_offer_id = ? WHERE id = ?", (offer_map[str(aw)], iid))
            con.execute(
                "UPDATE items SET award_offer_id = NULL WHERE table_id = ? AND award_offer_id IS NOT NULL AND award_offer_id NOT IN (SELECT id FROM offers WHERE table_id = ?)",
                (tid, tid),
            )
        sel = p.get("selected_offer_id")
        if sel is not None and str(sel) in offer_map:
            p["selected_offer_id"] = offer_map[str(sel)]
        if p.get("selected_offer_id") and not db.row(con, "SELECT id FROM offers WHERE id = ? AND table_id = ?", (p["selected_offer_id"], tid)):
            p["selected_offer_id"] = None
        db.update(con, "tables", tid, p)
        return jsonify(calc.load_table(con, tid))


@app.delete("/api/tables/<int:tid>")
def table_delete(tid):
    with db.connect() as con:
        con.execute("DELETE FROM tables WHERE id = ?", (tid,))
        return jsonify({"ok": True})


@app.post("/api/tables/<int:tid>/copy")
def table_copy(tid):
    with db.connect() as con:
        t = calc.load_table(con, tid)
        if not t:
            return err("Nie znaleziono tabeli", 404)
        p = {k: t.get(k) for k in TABLE_FIELDS}
        p["approvers"] = json.dumps(t["approvers"], ensure_ascii=False)
        p["number"] = _next_number(con)
        p["title"] = (t["title"] or "") + " (kopia)"
        p["status"] = "Robocza"
        p["selected_offer_id"] = None
        p["created_at"] = p["updated_at"] = db.now()
        nid = db.insert(con, "tables", p)
        imap = {}
        for it in t["items"]:
            imap[it["id"]] = db.insert(con, "items", {"table_id": nid, "pos": it["pos"], "description": it["description"], "unit": it["unit"], "qty": it["qty"], "budget_price": it["budget_price"]})
        for o in t["offers"]:
            rec = {k: o.get(k) for k in OFFER_FIELDS}
            rec["table_id"] = nid
            oid = db.insert(con, "offers", rec)
            for iid, pr in o["prices"].items():
                con.execute("INSERT INTO prices VALUES (?,?,?,?)", (oid, imap[int(iid)], pr["price_initial"], pr["price_final"]))
        return jsonify({"id": nid})


@app.post("/api/import")
def import_tp():
    f = request.files.get("file")
    if not f:
        return err("Brak pliku")
    suffix = os.path.splitext(f.filename or "")[1].lower()
    if suffix not in (".xls", ".xlsx", ".xlsm"):
        return err("Obsługiwane są pliki .xls, .xlsx i .xlsm")
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    try:
        f.save(path)
        with db.connect() as con:
            tid = importer.import_file(con, path, f.filename)
        return jsonify({"id": tid})
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ---------------- negocjacje ----------------

NEG_FIELDS = ["offer_id", "number", "neg_date", "place", "mode", "participants_our", "participants_their", "subject", "findings", "agreed_terms", "conclusions", "round"]


@app.post("/api/tables/<int:tid>/negotiations")
def neg_create(tid):
    data = request.get_json(force=True) or {}
    with db.connect() as con:
        rec = {k: data.get(k) for k in NEG_FIELDS if k in data}
        rec["table_id"] = tid
        rec["created_at"] = db.now()
        if not rec.get("number"):
            t = db.row(con, "SELECT number FROM tables WHERE id = ?", (tid,))
            cnt = con.execute("SELECT COUNT(*) FROM negotiations WHERE table_id = ?", (tid,)).fetchone()[0]
            rec["number"] = f"TP{t['number'] or tid}/N{cnt + 1}"
        i = db.insert(con, "negotiations", rec)
        return jsonify(db.row(con, "SELECT * FROM negotiations WHERE id = ?", (i,)))


@app.put("/api/negotiations/<int:nid>")
def neg_update(nid):
    data = request.get_json(force=True) or {}
    with db.connect() as con:
        db.update(con, "negotiations", nid, {k: data.get(k) for k in NEG_FIELDS if k in data})
        return jsonify(db.row(con, "SELECT * FROM negotiations WHERE id = ?", (nid,)))


@app.delete("/api/negotiations/<int:nid>")
def neg_delete(nid):
    with db.connect() as con:
        con.execute("DELETE FROM negotiations WHERE id = ?", (nid,))
        return jsonify({"ok": True})


# ---------------- eksport ----------------

def _safe(s: str) -> str:
    s = re.sub(r"[^\w\-. ]+", "_", s or "", flags=re.UNICODE).strip()
    return re.sub(r"\s+", "_", s)[:80] or "dokument"


def _file(content: bytes, name: str, mime: str):
    from urllib.parse import quote

    disp = "inline" if mime == "application/pdf" and request.args.get("inline") else "attachment"
    return Response(content, mimetype=mime, headers={"Content-Disposition": f"{disp}; filename*=UTF-8''{quote(name)}"})


MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@app.get("/api/tables/<int:tid>/export.<fmt>")
def table_export(tid, fmt):
    with db.connect() as con:
        t = calc.load_table(con, tid)
        if not t:
            return err("Nie znaleziono tabeli", 404)
        rep = report_data.table_report(t, db.get_settings(con))
    name = _safe(f"TP_{t['number'] or tid}_{t['title'] or ''}")
    if fmt == "pdf":
        return _file(export_pdf.table_pdf(rep), name + ".pdf", MIME["pdf"])
    if fmt == "docx":
        return _file(export_docx.table_docx(rep), name + ".docx", MIME["docx"])
    if fmt == "xlsx":
        return _file(export_xlsx.table_xlsx(rep, t), name + ".xlsx", MIME["xlsx"])
    return err("Nieznany format")


@app.get("/api/negotiations/<int:nid>/export.<fmt>")
def neg_export(nid, fmt):
    with db.connect() as con:
        n = db.row(con, "SELECT * FROM negotiations WHERE id = ?", (nid,))
        if not n:
            return err("Nie znaleziono protokołu", 404)
        t = calc.load_table(con, n["table_id"])
        r = report_data.negotiation_report(t, n, db.get_settings(con))
    name = _safe(f"Protokol_negocjacji_{r['number']}_{r['contractor']}")
    if fmt == "pdf":
        return _file(export_pdf.negotiation_pdf(r), name + ".pdf", MIME["pdf"])
    if fmt == "docx":
        return _file(export_docx.negotiation_docx(r), name + ".docx", MIME["docx"])
    return err("Nieznany format")


# ---------------- kopia zapasowa ----------------

@app.get("/api/backup")
def backup():
    with open(db.DB_PATH, "rb") as fh:
        from datetime import datetime

        return _file(fh.read(), f"tabele_kopia_{datetime.now():%Y%m%d_%H%M}.db", "application/octet-stream")


def main():
    db.init()
    host = os.environ.get("TP_HOST", "127.0.0.1")
    port = int(os.environ.get("TP_PORT", "5050"))
    if "--no-browser" not in sys.argv and host in ("127.0.0.1", "localhost"):
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    print(f"Tabele Porównawcze działa: http://{host}:{port}  (Ctrl+C aby zakończyć)")
    app.run(host=host, port=port, debug=False)


db.init()

if __name__ == "__main__":
    main()
