"""Testy podstawowe: walidacja NIP, parsowanie odpowiedzi białej listy MF, wyliczenia TP, eksporty."""
import os
import sys
import tempfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TP_DATA_DIR"] = tempfile.mkdtemp()

import calc  # noqa: E402
import db  # noqa: E402
import export_docx  # noqa: E402
import export_pdf  # noqa: E402
import export_xlsx  # noqa: E402
import gov_api  # noqa: E402
import report_data  # noqa: E402

MF_SAMPLE = {
    "result": {
        "subject": {
            "name": "PRZYKŁADOWA FIRMA SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ",
            "nip": "5252776636",
            "statusVat": "Czynny",
            "regon": "123456789",
            "krs": "0000123456",
            "residenceAddress": None,
            "workingAddress": "UL. PROSTA 1, 00-950 WARSZAWA",
            "representatives": [{"firstName": "JAN", "lastName": "KOWALSKI"}],
            "authorizedClerks": [],
            "partners": [],
            "registrationLegalDate": "2010-01-01",
            "accountNumbers": ["12345678901234567890123456"],
            "hasVirtualAccounts": False,
        },
        "requestId": "abcd-1234",
        "requestDateTime": "16-12-2026 12:00:00",
    }
}


def test_nip():
    assert db.valid_nip("525-277-66-36")
    assert not db.valid_nip("5252776637")
    assert db.fmt_nip("5252776636") == "525-277-66-36"


def test_mf_parse():
    resp = mock.Mock(status_code=200)
    resp.json.return_value = MF_SAMPLE
    with mock.patch("gov_api.requests.get", return_value=resp):
        d = gov_api.mf_search_nip("5252776636")
    assert d["vat_status"] == "Czynny"
    assert d["city"] == "WARSZAWA" and d["postal_code"] == "00-950" and d["address"] == "UL. PROSTA 1"
    assert d["representatives"] == ["JAN KOWALSKI"]
    assert d["vat_request_id"] == "abcd-1234"


def _make_table():
    db.init()
    with db.connect() as con:
        c1 = db.insert(con, "contractors", {"name": "A"})
        c2 = db.insert(con, "contractors", {"name": "B"})
        tid = db.insert(con, "tables", {"number": "01", "title": "Test", "currency": "PLN", "approvers": "[]"})
        i1 = db.insert(con, "items", {"table_id": tid, "pos": 1, "description": "Wykopy", "unit": "m3", "qty": 1000, "budget_price": 20})
        i2 = db.insert(con, "items", {"table_id": tid, "pos": 2, "description": "Nasypy", "unit": "m3", "qty": 500, "budget_price": 15})
        o1 = db.insert(con, "offers", {"table_id": tid, "pos": 1, "contractor_id": c1, "extra_neg_discount": 1000})
        o2 = db.insert(con, "offers", {"table_id": tid, "pos": 2, "contractor_id": c2})
        for o, i, pi, pf in [(o1, i1, 20, 18), (o1, i2, 22, 22), (o2, i1, 14, None), (o2, i2, 12, None)]:
            con.execute("INSERT INTO prices VALUES (?,?,?,?)", (o, i, pi, pf))
        db.update(con, "tables", tid, {"selected_offer_id": o1})
        db.insert(con, "negotiations", {"table_id": tid, "offer_id": o1, "number": "N1", "neg_date": "2026-12-16"})
        return tid


def test_calc_and_exports():
    tid = _make_table()
    with db.connect() as con:
        t = calc.load_table(con, tid)
        st = db.get_settings(con)
        o1, o2 = t["offers"]
        assert o1["value_initial"] == 31000
        assert o1["value_final"] == 28000
        assert o1["negotiation_discount"] == 3000
        assert o2["value_final"] == 20000 and o2["rank"] == 1
        assert t["budget_total"] == 27500 and t["budget_diff"] == -500
        assert t["optimal_value"] == 20000
        rep = report_data.table_report(t, st)
        assert export_pdf.table_pdf(rep)[:4] == b"%PDF"
        assert export_docx.table_docx(rep)[:2] == b"PK"
        assert export_xlsx.table_xlsx(rep, t)[:2] == b"PK"
        n = db.row(con, "SELECT * FROM negotiations")
        r = report_data.negotiation_report(t, n, st)
        assert r["disc"] == 3000
        assert export_pdf.negotiation_pdf(r)[:4] == b"%PDF"
        assert export_docx.negotiation_docx(r)[:2] == b"PK"


def test_mf_url_and_exception():
    calls = []
    resp = mock.Mock(status_code=200)
    resp.json.return_value = {"exception": {"code": "WL-113", "message": "Pole 'NIP' ma nieprawidłową długość."}}

    def fake_get(url, **kw):
        calls.append(url)
        return resp

    with mock.patch("gov_api.requests.get", side_effect=fake_get):
        try:
            gov_api.mf_search_nip("5252776636")
            assert False
        except gov_api.ApiError as e:
            assert "WL-113" in str(e)
    assert calls[0].startswith("https://wykazpodatnikowvat.mf.gov.pl/api/search/nip/5252776636?date=")


def test_default_path_and_stage_groups():
    db.init()
    with db.connect() as con:
        pid = db.insert(con, "people", {"name": "Anna Nowak", "position": "Kierownik Budowy", "active": 1})
        st = db.get_settings(con)
        path = st["default_path"]
        path[1]["person_id"] = pid
        db.save_settings(con, {"default_path": path})
        built = db.build_path(con, db.get_settings(con), "Jan Kowalski")
    assert [a["stage"] for a in built] == ["Sporządził", "Akceptuje", "Akceptuje", "Opiniuje / akceptuje", "Opiniuje / akceptuje", "Zatwierdza"]
    assert built[0]["name"] == "Jan Kowalski"
    assert built[1]["name"] == "Anna Nowak" and built[1]["role"] == "Kierownik Budowy"
    assert report_data.stage_groups(built) == [("Sporządził", 0, 1), ("Akceptuje", 1, 2), ("Opiniuje / akceptuje", 3, 2), ("Zatwierdza", 5, 1)]
    with db.connect() as con:
        tid = _make_table()
        db.update(con, "tables", tid, {"approvers": __import__("json").dumps(built, ensure_ascii=False)})
        t = calc.load_table(con, tid)
        rep = report_data.table_report(t, db.get_settings(con))
        assert export_pdf.table_pdf(rep)[:4] == b"%PDF"
        assert export_docx.table_docx(rep)[:2] == b"PK"
        assert export_xlsx.table_xlsx(rep, t)[:2] == b"PK"
