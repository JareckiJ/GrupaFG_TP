"""Eksport do PDF (reportlab): tabela porównawcza oraz protokół z negocjacji."""
from __future__ import annotations

import io
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from report_data import money, pct, qty, stage_groups

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
_registered = False

HEAD_BG = colors.HexColor("#1f3a5f")
SUB_BG = colors.HexColor("#e8eef6")
SEL_BG = colors.HexColor("#fff4cc")
BEST_BG = colors.HexColor("#d7f0dc")
GRID = colors.HexColor("#9aa7b8")


def _fonts():
    global _registered
    if _registered:
        return
    pdfmetrics.registerFont(TTFont("DV", os.path.join(FONT_DIR, "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DVB", os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily

    registerFontFamily("DV", normal="DV", bold="DVB", italic="DV", boldItalic="DVB")
    _registered = True


def _esc(s) -> str:
    return (str(s if s is not None else "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")


def _styles(base=7.0):
    return {
        "c": ParagraphStyle("c", fontName="DV", fontSize=base, leading=base * 1.2),
        "cb": ParagraphStyle("cb", fontName="DVB", fontSize=base, leading=base * 1.2),
        "cc": ParagraphStyle("cc", fontName="DV", fontSize=base, leading=base * 1.2, alignment=TA_CENTER),
        "ccb": ParagraphStyle("ccb", fontName="DVB", fontSize=base, leading=base * 1.2, alignment=TA_CENTER),
        "hw": ParagraphStyle("hw", fontName="DVB", fontSize=base, leading=base * 1.2, alignment=TA_CENTER, textColor=colors.white),
        "r": ParagraphStyle("r", fontName="DV", fontSize=base, leading=base * 1.2, alignment=TA_RIGHT),
        "rb": ParagraphStyle("rb", fontName="DVB", fontSize=base, leading=base * 1.2, alignment=TA_RIGHT),
        "title": ParagraphStyle("t", fontName="DVB", fontSize=13, leading=16, alignment=TA_CENTER, spaceAfter=4),
        "h2": ParagraphStyle("h2", fontName="DVB", fontSize=10, leading=13, spaceBefore=8, spaceAfter=3),
        "n": ParagraphStyle("n", fontName="DV", fontSize=9, leading=12),
        "nb": ParagraphStyle("nb", fontName="DVB", fontSize=9, leading=12),
        "small": ParagraphStyle("s", fontName="DV", fontSize=7, leading=9, textColor=colors.HexColor("#555555")),
    }


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("DV", 7)
    canvas.setFillColor(colors.HexColor("#666666"))
    w, _ = doc.pagesize
    canvas.drawRightString(w - doc.rightMargin, 8 * mm, f"Strona {doc.page}")
    if getattr(doc, "_tp_label", ""):
        canvas.drawString(doc.leftMargin, 8 * mm, doc._tp_label)
    canvas.restoreState()


def table_pdf(rep: dict) -> bytes:
    _fonts()
    n = len(rep["cols"])
    page = landscape(A3) if n > 4 else landscape(A4)
    base = 7.0 if n <= 4 else 6.8
    st = _styles(base)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=10 * mm, bottomMargin=14 * mm)
    h = rep["header"]
    doc._tp_label = h["title"][:120]
    W = page[0] - 20 * mm
    story = []

    # nagłówek
    top = [
        [Paragraph(_esc(h["company"]), st["cb"]), Paragraph(_esc(h["contract"]), st["ccb"]), Paragraph(_esc(("Nr zad. " + h["task"]) if h["task"] else ""), st["rb"])],
    ]
    t0 = Table(top, colWidths=[W * 0.25, W * 0.5, W * 0.25])
    t0.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [t0, Spacer(1, 2 * mm), Paragraph(_esc(h["title"]), st["title"])]
    meta = []
    for k, v in [
        ("Produkt / grupa", h["product"]),
        ("Rodzaj", h["kind"]),
        ("Kod budowy", h["contract_code"]),
        ("Data", h["date"]),
        ("Os. odpowiedzialna", h["responsible"]),
        ("Status", h["status"]),
    ]:
        if v:
            meta.append(f"<b>{_esc(k)}:</b> {_esc(v)}")
    if meta:
        story.append(Paragraph(" &nbsp;&nbsp;|&nbsp;&nbsp; ".join(meta), ParagraphStyle("m", parent=st["c"], alignment=TA_CENTER, fontSize=8, leading=10)))
    story.append(Spacer(1, 3 * mm))

    # szerokości kolumn
    fixed = [8 * mm, 0, 12 * mm, 14 * mm]
    right = [22 * mm, 18 * mm, 22 * mm]  # rekomendowana wartość, budżet cena, budżet wartość
    per_offer = 2
    off_w = max(17 * mm, min(30 * mm, (W - sum(fixed) - sum(right) - 55 * mm) / max(n, 1) / per_offer))
    desc_w = W - sum(fixed) - sum(right) - off_w * per_offer * n
    fixed[1] = desc_w
    widths = fixed + [off_w] * (per_offer * n) + right

    data = []
    style = [
        ("FONT", (0, 0), (-1, -1), "DV", base),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
    ]
    first_off = 4
    rec_c = first_off + per_offer * n
    # wiersz 0: nazwy dostawców
    r0 = [Paragraph("", st["c"]), Paragraph("OFERENCI", st["hw"]), "", ""]
    for c in rep["cols"]:
        r0 += [Paragraph(_esc(c["name"]) + (" ★" if c["selected"] else ""), st["hw"]), ""]
    r0 += [Paragraph("REKOMENDOWANA OFERTA", st["hw"]), Paragraph("PLANOWANY BUDŻET", st["hw"]), ""]
    data.append(r0)
    style += [("BACKGROUND", (0, 0), (-1, 0), HEAD_BG), ("SPAN", (1, 0), (3, 0)), ("SPAN", (rec_c + 1, 0), (rec_c + 2, 0))]
    for i in range(n):
        style.append(("SPAN", (first_off + i * 2, 0), (first_off + i * 2 + 1, 0)))
    # dane kontaktowe
    for label, key in [("Telefon", "phone"), ("E-mail", "email"), ("Osoba", "person"), ("NIP", "nip")]:
        r = ["", Paragraph(label, st["cb"]), "", ""]
        for c in rep["cols"]:
            r += [Paragraph(_esc(c[key]), st["cc"]), ""]
        r += ["", "", ""]
        ri = len(data)
        data.append(r)
        style += [("SPAN", (1, ri), (3, ri)), ("BACKGROUND", (0, ri), (-1, ri), SUB_BG)]
        for i in range(n):
            style.append(("SPAN", (first_off + i * 2, ri), (first_off + i * 2 + 1, ri)))
    # nagłówek kolumn
    r = [Paragraph("Lp.", st["ccb"]), Paragraph("Opis pozycji", st["ccb"]), Paragraph("J.m.", st["ccb"]), Paragraph("Ilość", st["ccb"])]
    for _ in rep["cols"]:
        r += [Paragraph("Cena jedn.", st["ccb"]), Paragraph("Wartość", st["ccb"])]
    r += [Paragraph("Wartość", st["ccb"]), Paragraph("Cena jedn.", st["ccb"]), Paragraph("Wartość", st["ccb"])]
    hdr_row = len(data)
    data.append(r)
    style.append(("BACKGROUND", (0, hdr_row), (-1, hdr_row), SUB_BG))
    for i, c in enumerate(rep["cols"]):
        if c["selected"]:
            style.append(("BACKGROUND", (first_off + i * 2, 0), (first_off + i * 2 + 1, 0), colors.HexColor("#b8860b")))
    # pozycje
    for it in rep["items"]:
        ri = len(data)
        r = [Paragraph(str(it["lp"]), st["cc"]), Paragraph(_esc(it["description"]), st["c"]), Paragraph(_esc(it["unit"]), st["cc"]), Paragraph(qty(it["qty"]), st["r"])]
        for i, cell in enumerate(it["cells"]):
            r += [Paragraph(money(cell["price"]), st["r"]), Paragraph(money(cell["value"]), st["r"])]
            if cell["best"]:
                style.append(("BACKGROUND", (first_off + i * 2, ri), (first_off + i * 2 + 1, ri), BEST_BG))
            if cell["awarded"]:
                style.append(("BOX", (first_off + i * 2, ri), (first_off + i * 2 + 1, ri), 1.2, colors.HexColor("#b8860b")))
        r += [Paragraph(money(it["recommended_value"]), st["rb"]), Paragraph(money(it["budget_price"]), st["r"]), Paragraph(money(it["budget_value"]), st["r"])]
        data.append(r)
    # podsumowanie
    tot = rep["totals"]
    for idx, (label, vals, numeric) in enumerate(rep["summary"]):
        ri = len(data)
        r = ["", Paragraph(_esc(label), st["cb"]), "", ""]
        for v in vals:
            r += [Paragraph(_esc(v), st["rb"] if numeric else st["cc"]), ""]
        extra = ["", "", ""]
        if label.startswith("Wartość ostateczna"):
            extra = [Paragraph(money(tot["recommended"]), st["rb"]), "", Paragraph(money(tot["budget"]), st["rb"])]
        if label.startswith("Łączny upust") and tot["pct"] is not None:
            extra = [Paragraph(pct(tot["pct"]) + " budżetu", st["r"]), "", Paragraph(money(tot["diff"]), st["rb"])]
        r += extra
        data.append(r)
        style += [("SPAN", (0, ri), (3, ri))]
        for i in range(n):
            style.append(("SPAN", (first_off + i * 2, ri), (first_off + i * 2 + 1, ri)))
        if label.startswith("Wartość ostateczna"):
            style.append(("BACKGROUND", (0, ri), (-1, ri), SEL_BG))
        style[-1:]  # noqa
        r[0] = Paragraph(_esc(label), st["cb"])
        r[1] = ""
    tbl = Table(data, colWidths=widths, repeatRows=hdr_row + 1)
    tbl.setStyle(TableStyle(style))
    story.append(tbl)
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("Zielone tło – najniższa cena w pozycji; ramka – pozycja przyznana oferentowi; ★ – oferta wybrana.", st["small"]))

    # stopka – wybór
    f = rep["footer"]
    rows = [
        [Paragraph("Wybrana oferta:", st["nb"]), Paragraph(_esc(f["selected_name"]) + (f" – {money(f['selected_value'])} {h['currency']} netto" if f["selected_value"] else ""), st["nb"])],
        [Paragraph("Uzasadnienie wyboru:", st["nb"]), Paragraph(_esc(f["justification"]), st["n"])],
    ]
    if f["budget"]:
        res = f["budget_diff"]
        txt = f"{money(f['budget'])} {h['currency']}"
        if res is not None:
            txt += f" &nbsp; | &nbsp; wynik: <b>{money(res)} {h['currency']}</b> ({'zysk' if res >= 0 else 'strata'}), oferta = {pct(f['budget_pct'])} budżetu"
        rows.append([Paragraph("Budżet:", st["nb"]), Paragraph(txt, st["n"])])
    if f["optimal"]:
        rows.append([Paragraph("Oferta optymalna (najniższe ceny):", st["nb"]), Paragraph(f"{money(f['optimal'])} {h['currency']}", st["n"])])
    rows.append([Paragraph("Zapytania wysłano do:", st["nb"]), Paragraph(_esc(f["inquiries"]), st["n"])])
    if f["comments"]:
        rows.append([Paragraph("Uwagi:", st["nb"]), Paragraph(_esc(f["comments"]), st["n"])])
    ft = Table(rows, colWidths=[55 * mm, W - 55 * mm])
    ft.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, GRID)]))
    story += [Spacer(1, 3 * mm), ft, Spacer(1, 8 * mm)]

    # podpisy – pogrupowane wg etapów (sporządził / akceptuje / opiniuje / zatwierdza)
    ap_all = f["approvers"]
    for start in range(0, len(ap_all), 7):
        ap = ap_all[start:start + 7]
        cw = W / max(len(ap), 4)
        stl = ParagraphStyle("sg", parent=st["hw"], fontSize=7.5, leading=9)
        sig = [
            [""] * len(ap),
            [Paragraph(_esc(a.get("role") or ""), ParagraphStyle("sr", parent=st["ccb"], fontSize=7.5, leading=9)) for a in ap],
            [Spacer(1, 12 * mm) for _ in ap],
            [Paragraph("……………………………………", st["cc"]) for _ in ap],
            [Paragraph(_esc(a.get("name") or ""), st["cc"]) for a in ap],
        ]
        if any(a.get("decision") for a in ap):
            sig.append([Paragraph(_esc(" ".join(x for x in [a.get("decision") or "", a.get("date") or ""] if x)), st["cc"]) for a in ap])
        sty = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.4, GRID)]
        for stage, i0, cnt in stage_groups(ap):
            sig[0][i0] = Paragraph(_esc(stage.upper()), stl)
            sty += [("SPAN", (i0, 0), (i0 + cnt - 1, 0)), ("BACKGROUND", (i0, 0), (i0 + cnt - 1, 0), HEAD_BG),
                    ("BOX", (i0, 0), (i0 + cnt - 1, -1), 0.4, GRID)]
        stt = Table(sig, colWidths=[cw] * len(ap))
        stt.setStyle(TableStyle(sty))
        story.append(KeepTogether([stt, Spacer(1, 4 * mm)]))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def negotiation_pdf(r: dict) -> bytes:
    _fonts()
    st = _styles(8)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    doc._tp_label = f"Protokół z negocjacji {r['number']}"
    W = A4[0] - 36 * mm
    cur = r["currency"]
    s = []
    s.append(Paragraph(f"PROTOKÓŁ Z NEGOCJACJI{(' nr ' + _esc(r['number'])) if r['number'] else ''}", st["title"]))
    sub = " · ".join(x for x in [f"Data: {r['date']}" if r["date"] else "", f"Miejsce: {r['place']}" if r["place"] else "", f"Forma: {r['mode']}" if r["mode"] else "", f"Runda: {r['round']}"] if x)
    s.append(Paragraph(_esc(sub), ParagraphStyle("sub", parent=st["n"], alignment=TA_CENTER)))
    s.append(Spacer(1, 4 * mm))

    s.append(Paragraph("1. Strony negocjacji", st["h2"]))
    parties = [
        [Paragraph("<b>Zamawiający:</b>", st["n"]), Paragraph(_esc(" ".join(x for x in [r["company"], r["company_address"], ("NIP " + r["company_nip"]) if r["company_nip"] else ""] if x)), st["n"])],
        [Paragraph("Reprezentowany przez:", st["n"]), Paragraph(_esc(r["our"]), st["n"])],
        [Paragraph("<b>Oferent:</b>", st["n"]), Paragraph(_esc(" ".join(x for x in [r["contractor"], r["contractor_address"], ("NIP " + r["contractor_nip"]) if r["contractor_nip"] else ""] if x)), st["n"])],
        [Paragraph("Reprezentowany przez:", st["n"]), Paragraph(_esc(r["their"]), st["n"])],
    ]
    t = Table(parties, colWidths=[40 * mm, W - 40 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    s.append(t)

    s.append(Paragraph("2. Przedmiot negocjacji", st["h2"]))
    subj = f"Tabela porównawcza nr {r['tp_number']} – {r['tp_title']}"
    if r["contract"]:
        subj += f"; zadanie / kontrakt: {r['contract']}"
    s.append(Paragraph(_esc(subj), st["n"]))
    if r["subject"]:
        s.append(Paragraph(_esc(r["subject"]), st["n"]))

    if r["rows"]:
        s.append(Paragraph("3. Zestawienie cen przed i po negocjacjach", st["h2"]))
        data = [[Paragraph(x, st["ccb"]) for x in ["Lp.", "Opis", "J.m.", "Ilość", "Cena przed", "Wartość przed", "Cena po", "Wartość po"]]]
        for x in r["rows"]:
            data.append(
                [
                    Paragraph(str(x["lp"]), st["cc"]),
                    Paragraph(_esc(x["description"]), st["c"]),
                    Paragraph(_esc(x["unit"]), st["cc"]),
                    Paragraph(qty(x["qty"]), st["r"]),
                    Paragraph(money(x["p0"]), st["r"]),
                    Paragraph(money(x["v0"]), st["r"]),
                    Paragraph(money(x["p1"]), st["r"]),
                    Paragraph(money(x["v1"]), st["r"]),
                ]
            )
        data.append([Paragraph("Razem przed / po negocjacjach (z upustami kwotowymi)", st["cb"]), "", "", "", "", Paragraph(money(r["v0"]), st["rb"]), "", Paragraph(money(r["v1"]), st["rb"])])
        cw = [9 * mm, 0, 11 * mm, 13 * mm, 21 * mm, 24 * mm, 21 * mm, 24 * mm]
        cw[1] = W - sum(cw)
        tt = Table(data, colWidths=cw, repeatRows=1)
        tt.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, GRID),
                    ("BACKGROUND", (0, 0), (-1, 0), SUB_BG),
                    ("BACKGROUND", (0, -1), (-1, -1), SEL_BG),
                    ("SPAN", (0, -1), (4, -1)),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        s.append(tt)
        s.append(Spacer(1, 2 * mm))
        if r["disc"] is not None:
            s.append(Paragraph(f"Uzyskany upust: <b>{money(r['disc'])} {cur}</b> ({pct(r['disc_pct'])}). Wartość oferty przed negocjacjami: {money(r['v0'])} {cur}, po negocjacjach: <b>{money(r['v1'])} {cur}</b> netto.", st["n"]))

    sec = 4 if r["rows"] else 3
    if r["findings"]:
        s.append(Paragraph(f"{sec}. Przebieg i ustalenia", st["h2"]))
        s.append(Paragraph(_esc(r["findings"]), st["n"]))
        sec += 1
    if r["terms"] or r["agreed"]:
        s.append(Paragraph(f"{sec}. Uzgodnione warunki handlowe", st["h2"]))
        if r["terms"]:
            tt = Table([[Paragraph(_esc(a), st["nb"]), Paragraph(_esc(b), st["n"])] for a, b in r["terms"]], colWidths=[55 * mm, W - 55 * mm])
            tt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            s.append(tt)
        if r["agreed"]:
            s.append(Spacer(1, 2 * mm))
            s.append(Paragraph(_esc(r["agreed"]), st["n"]))
        sec += 1
    if r["conclusions"]:
        s.append(Paragraph(f"{sec}. Wnioski", st["h2"]))
        s.append(Paragraph(_esc(r["conclusions"]), st["n"]))
    s.append(Spacer(1, 4 * mm))
    s.append(Paragraph("Protokół sporządzono w dwóch jednobrzmiących egzemplarzach, po jednym dla każdej ze stron. Protokół nie stanowi zawarcia umowy.", st["small"]))
    s.append(Spacer(1, 16 * mm))
    sig = Table(
        [
            [Paragraph("……………………………………………", st["cc"]), Paragraph("……………………………………………", st["cc"])],
            [Paragraph("Za Zamawiającego", st["ccb"]), Paragraph("Za Oferenta", st["ccb"])],
        ],
        colWidths=[W / 2, W / 2],
    )
    s.append(KeepTogether([sig]))
    doc.build(s, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
