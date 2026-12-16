"""Eksport do Word (.docx): tabela porównawcza i protokół z negocjacji."""
from __future__ import annotations

import io

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from report_data import money, pct, qty, stage_groups

HEAD = "1F3A5F"
SUB = "E8EEF6"
SEL = "FFF4CC"
BEST = "D7F0DC"


def _shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_)
    tcPr.append(shd)


def _txt(cell, text, bold=False, size=7, align=None, color=None):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    if align == "r":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    elif align == "c":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("" if text is None else str(text))
    run.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    return cell


def _doc(landscape=True, a3=False):
    d = Document()
    st = d.styles["Normal"]
    st.font.name = "Arial"
    st.font.size = Pt(9)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    sec = d.sections[0]
    w, h = (Mm(420), Mm(297)) if a3 else (Mm(297), Mm(210))
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = w, h
    else:
        sec.page_width, sec.page_height = Mm(210), Mm(297)
    for m in ("left_margin", "right_margin"):
        setattr(sec, m, Mm(10 if landscape else 18))
    sec.top_margin = sec.bottom_margin = Mm(10 if landscape else 16)
    return d


def _para(d, text, bold=False, size=9, align=None, space=2):
    p = d.add_paragraph()
    p.paragraph_format.space_after = Pt(space)
    if align == "c":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    return p


def table_docx(rep: dict) -> bytes:
    n = len(rep["cols"])
    d = _doc(landscape=True, a3=n > 4)
    h = rep["header"]
    top = d.add_table(rows=1, cols=3)
    _txt(top.cell(0, 0), h["company"], True, 9)
    _txt(top.cell(0, 1), h["contract"], True, 9, "c")
    _txt(top.cell(0, 2), ("Nr zad. " + h["task"]) if h["task"] else "", True, 9, "r")
    _para(d, h["title"], True, 14, "c", 2)
    meta = " | ".join(f"{k}: {v}" for k, v in [("Produkt / grupa", h["product"]), ("Rodzaj", h["kind"]), ("Kod budowy", h["contract_code"]), ("Data", h["date"]), ("Os. odpowiedzialna", h["responsible"]), ("Status", h["status"])] if v)
    if meta:
        _para(d, meta, False, 8, "c", 6)

    ncol = 4 + 2 * n + 3
    t = d.add_table(rows=0, cols=ncol)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    fo = 4
    rc = fo + 2 * n

    def new_row():
        return t.add_row().cells

    c = new_row()
    c[1].merge(c[3])
    _txt(c[1], "OFERENCI", True, 7, "c", "FFFFFF")
    for i, col in enumerate(rep["cols"]):
        m = c[fo + 2 * i].merge(c[fo + 2 * i + 1])
        _txt(m, col["name"] + (" ★" if col["selected"] else ""), True, 7, "c", "FFFFFF")
    _txt(c[rc], "REKOMENDOWANA OFERTA", True, 7, "c", "FFFFFF")
    m = c[rc + 1].merge(c[rc + 2])
    _txt(m, "PLANOWANY BUDŻET", True, 7, "c", "FFFFFF")
    for x in t.rows[-1].cells:
        _shade(x, HEAD)
    for i, col in enumerate(rep["cols"]):
        if col["selected"]:
            _shade(t.rows[-1].cells[fo + 2 * i], "B8860B")
    for label, key in [("Telefon", "phone"), ("E-mail", "email"), ("Osoba", "person"), ("NIP", "nip")]:
        c = new_row()
        m = c[1].merge(c[3])
        _txt(m, label, True)
        for i, col in enumerate(rep["cols"]):
            mm = c[fo + 2 * i].merge(c[fo + 2 * i + 1])
            _txt(mm, col[key], False, 7, "c")
        for x in t.rows[-1].cells:
            _shade(x, SUB)
    c = new_row()
    heads = ["Lp.", "Opis pozycji", "J.m.", "Ilość"] + ["Cena jedn.", "Wartość"] * n + ["Wartość", "Cena jedn.", "Wartość"]
    for i, hd in enumerate(heads):
        _txt(c[i], hd, True, 7, "c")
        _shade(c[i], SUB)
    for it in rep["items"]:
        c = new_row()
        _txt(c[0], it["lp"], False, 7, "c")
        _txt(c[1], it["description"])
        _txt(c[2], it["unit"], False, 7, "c")
        _txt(c[3], qty(it["qty"]), False, 7, "r")
        for i, cell in enumerate(it["cells"]):
            _txt(c[fo + 2 * i], money(cell["price"]), False, 7, "r")
            _txt(c[fo + 2 * i + 1], money(cell["value"]), cell["awarded"], 7, "r")
            if cell["best"]:
                _shade(c[fo + 2 * i], BEST)
                _shade(c[fo + 2 * i + 1], BEST)
        _txt(c[rc], money(it["recommended_value"]), True, 7, "r")
        _txt(c[rc + 1], money(it["budget_price"]), False, 7, "r")
        _txt(c[rc + 2], money(it["budget_value"]), False, 7, "r")
    tot = rep["totals"]
    for label, vals, numeric in rep["summary"]:
        c = new_row()
        m = c[0].merge(c[3])
        _txt(m, label, True)
        for i, v in enumerate(vals):
            mm = c[fo + 2 * i].merge(c[fo + 2 * i + 1])
            _txt(mm, v, numeric, 7, "r" if numeric else "c")
        if label.startswith("Wartość ostateczna"):
            _txt(c[rc], money(tot["recommended"]), True, 7, "r")
            _txt(c[rc + 2], money(tot["budget"]), True, 7, "r")
            for x in t.rows[-1].cells:
                _shade(x, SEL)
        if label.startswith("Łączny upust") and tot["pct"] is not None:
            _txt(c[rc], pct(tot["pct"]) + " budżetu", False, 7, "r")
            _txt(c[rc + 2], money(tot["diff"]), True, 7, "r")
    _para(d, "Zielone tło – najniższa cena w pozycji; pogrubiona wartość – pozycja przyznana oferentowi; ★ – oferta wybrana.", False, 7, None, 6)

    f = rep["footer"]
    rows = [("Wybrana oferta", f["selected_name"] + (f" – {money(f['selected_value'])} {h['currency']} netto" if f["selected_value"] else "")), ("Uzasadnienie wyboru", f["justification"])]
    if f["budget"]:
        s = f"{money(f['budget'])} {h['currency']}"
        if f["budget_diff"] is not None:
            s += f"; wynik: {money(f['budget_diff'])} {h['currency']} ({'zysk' if f['budget_diff'] >= 0 else 'strata'}), oferta = {pct(f['budget_pct'])} budżetu"
        rows.append(("Budżet", s))
    if f["optimal"]:
        rows.append(("Oferta optymalna (najniższe ceny)", f"{money(f['optimal'])} {h['currency']}"))
    rows.append(("Zapytania wysłano do", f["inquiries"]))
    if f["comments"]:
        rows.append(("Uwagi", f["comments"]))
    ft = d.add_table(rows=0, cols=2)
    for a, b in rows:
        c = ft.add_row().cells
        _txt(c[0], a + ":", True, 9)
        _txt(c[1], b, a == "Wybrana oferta", 9)
    _para(d, "", space=18)
    ap_all = f["approvers"]
    for start in range(0, len(ap_all), 7):
        ap = ap_all[start:start + 7]
        st = d.add_table(rows=4, cols=len(ap))
        st.style = "Table Grid"
        for stage, i0, cnt in stage_groups(ap):
            c = st.cell(0, i0)
            if cnt > 1:
                c = c.merge(st.cell(0, i0 + cnt - 1))
            _txt(c, stage.upper(), True, 8, "c", "FFFFFF")
            _shade(c, HEAD)
        for i, a in enumerate(ap):
            _txt(st.cell(1, i), a.get("role") or "", True, 8, "c")
            _txt(st.cell(2, i), "\n\n\n……………………………………", False, 8, "c")
            line = a.get("name") or ""
            if a.get("decision"):
                line += f"\n{a.get('decision')} {a.get('date') or ''}"
            _txt(st.cell(3, i), line, False, 8, "c")
        _para(d, "", space=6)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def negotiation_docx(r: dict) -> bytes:
    d = _doc(landscape=False)
    cur = r["currency"]
    _para(d, "PROTOKÓŁ Z NEGOCJACJI" + (f" nr {r['number']}" if r["number"] else ""), True, 15, "c", 2)
    sub = " · ".join(x for x in [f"Data: {r['date']}" if r["date"] else "", f"Miejsce: {r['place']}" if r["place"] else "", f"Forma: {r['mode']}" if r["mode"] else "", f"Runda: {r['round']}"] if x)
    _para(d, sub, False, 9, "c", 10)

    _para(d, "1. Strony negocjacji", True, 11, None, 3)
    t = d.add_table(rows=0, cols=2)
    for a, b in [
        ("Zamawiający:", " ".join(x for x in [r["company"], r["company_address"], ("NIP " + r["company_nip"]) if r["company_nip"] else ""] if x)),
        ("Reprezentowany przez:", r["our"]),
        ("Oferent:", " ".join(x for x in [r["contractor"], r["contractor_address"], ("NIP " + r["contractor_nip"]) if r["contractor_nip"] else ""] if x)),
        ("Reprezentowany przez:", r["their"]),
    ]:
        c = t.add_row().cells
        _txt(c[0], a, True, 9)
        _txt(c[1], b, False, 9)
    _para(d, "", space=2)
    _para(d, "2. Przedmiot negocjacji", True, 11, None, 3)
    subj = f"Tabela porównawcza nr {r['tp_number']} – {r['tp_title']}" + (f"; zadanie / kontrakt: {r['contract']}" if r["contract"] else "")
    _para(d, subj, False, 9)
    if r["subject"]:
        _para(d, r["subject"], False, 9)
    sec = 3
    if r["rows"]:
        _para(d, f"{sec}. Zestawienie cen przed i po negocjacjach", True, 11, None, 3)
        sec += 1
        tt = d.add_table(rows=1, cols=8)
        tt.style = "Table Grid"
        for i, hd in enumerate(["Lp.", "Opis", "J.m.", "Ilość", "Cena przed", "Wartość przed", "Cena po", "Wartość po"]):
            _txt(tt.cell(0, i), hd, True, 8, "c")
            _shade(tt.cell(0, i), SUB)
        for x in r["rows"]:
            c = tt.add_row().cells
            for i, v in enumerate([x["lp"], x["description"], x["unit"], qty(x["qty"]), money(x["p0"]), money(x["v0"]), money(x["p1"]), money(x["v1"])]):
                _txt(c[i], v, False, 8, None if i == 1 else ("c" if i in (0, 2) else "r"))
        c = tt.add_row().cells
        m = c[0].merge(c[4])
        _txt(m, "Razem przed / po negocjacjach (z upustami kwotowymi)", True, 8)
        _txt(c[5], money(r["v0"]), True, 8, "r")
        _txt(c[7], money(r["v1"]), True, 8, "r")
        for x in tt.rows[-1].cells:
            _shade(x, SEL)
        if r["disc"] is not None:
            _para(d, f"Uzyskany upust: {money(r['disc'])} {cur} ({pct(r['disc_pct'])}). Wartość oferty przed negocjacjami: {money(r['v0'])} {cur}, po negocjacjach: {money(r['v1'])} {cur} netto.", False, 9, None, 4)
    if r["findings"]:
        _para(d, f"{sec}. Przebieg i ustalenia", True, 11, None, 3)
        _para(d, r["findings"], False, 9)
        sec += 1
    if r["terms"] or r["agreed"]:
        _para(d, f"{sec}. Uzgodnione warunki handlowe", True, 11, None, 3)
        for a, b in r["terms"]:
            p = d.add_paragraph(style="List Bullet")
            ra = p.add_run(a + ": ")
            ra.bold = True
            p.add_run(b)
        if r["agreed"]:
            _para(d, r["agreed"], False, 9)
        sec += 1
    if r["conclusions"]:
        _para(d, f"{sec}. Wnioski", True, 11, None, 3)
        _para(d, r["conclusions"], False, 9)
    _para(d, "Protokół sporządzono w dwóch jednobrzmiących egzemplarzach, po jednym dla każdej ze stron. Protokół nie stanowi zawarcia umowy.", False, 7, None, 30)
    s = d.add_table(rows=2, cols=2)
    _txt(s.cell(0, 0), "……………………………………………", False, 9, "c")
    _txt(s.cell(0, 1), "……………………………………………", False, 9, "c")
    _txt(s.cell(1, 0), "Za Zamawiającego", True, 9, "c")
    _txt(s.cell(1, 1), "Za Oferenta", True, 9, "c")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
