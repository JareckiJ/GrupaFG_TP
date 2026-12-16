"""Eksport tabeli porównawczej do Excela (.xlsx) w układzie zbliżonym do wzorów."""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

thin = Side(style="thin", color="9AA7B8")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
HEAD = PatternFill("solid", fgColor="1F3A5F")
SUB = PatternFill("solid", fgColor="E8EEF6")
SEL = PatternFill("solid", fgColor="FFF4CC")
BEST = PatternFill("solid", fgColor="D7F0DC")
NUM = '#,##0.00'


def table_xlsx(rep: dict, t: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Tabela porównawcza"
    h = rep["header"]
    n = len(rep["cols"])
    fo = 5  # kolumna E
    rc = fo + 2 * n
    last = rc + 2
    ws["A1"] = h["contract"]
    ws["A1"].font = Font(bold=True, size=11)
    ws.cell(row=1, column=last, value=("Nr zad. " + h["task"]) if h["task"] else "").font = Font(bold=True)
    ws["A2"] = h["title"]
    ws["A2"].font = Font(bold=True, size=14)
    ws["A3"] = " | ".join(f"{k}: {v}" for k, v in [("Firma", h["company"]), ("Produkt", h["product"]), ("Data", h["date"]), ("Status", h["status"])] if v)
    r = 5
    ws.cell(row=r, column=2, value="OFERENCI")
    for i, c in enumerate(rep["cols"]):
        col = fo + 2 * i
        ws.cell(row=r, column=col, value=c["name"] + (" ★" if c["selected"] else ""))
        ws.merge_cells(start_row=r, start_column=col, end_row=r, end_column=col + 1)
    ws.cell(row=r, column=rc, value="Rekomendowana oferta")
    ws.cell(row=r, column=rc + 1, value="Planowany budżet")
    ws.merge_cells(start_row=r, start_column=rc + 1, end_row=r, end_column=rc + 2)
    for cc in range(1, last + 1):
        x = ws.cell(row=r, column=cc)
        x.fill = HEAD
        x.font = Font(bold=True, color="FFFFFF")
        x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for label, key in [("Telefon", "phone"), ("E-mail", "email"), ("Osoba", "person"), ("NIP", "nip")]:
        r += 1
        ws.cell(row=r, column=2, value=label).font = Font(bold=True)
        for i, c in enumerate(rep["cols"]):
            col = fo + 2 * i
            ws.cell(row=r, column=col, value=c[key])
            ws.merge_cells(start_row=r, start_column=col, end_row=r, end_column=col + 1)
        for cc in range(1, last + 1):
            ws.cell(row=r, column=cc).fill = SUB
    r += 1
    heads = ["Lp.", "Opis pozycji", "J.m.", "Ilość"] + ["Cena jedn.", "Wartość"] * n + ["Wartość", "Cena jedn.", "Wartość"]
    for i, hd in enumerate(heads, 1):
        x = ws.cell(row=r, column=i, value=hd)
        x.font = Font(bold=True)
        x.fill = SUB
        x.alignment = Alignment(horizontal="center")
    first_item = r + 1
    for it in rep["items"]:
        r += 1
        ws.cell(row=r, column=1, value=it["lp"])
        ws.cell(row=r, column=2, value=it["description"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=r, column=3, value=it["unit"])
        ws.cell(row=r, column=4, value=it["qty"])
        for i, cell in enumerate(it["cells"]):
            col = fo + 2 * i
            ws.cell(row=r, column=col, value=cell["price"])
            if cell["price"] is not None:
                ws.cell(row=r, column=col + 1, value=f"=D{r}*{L(col)}{r}")
            if cell["best"]:
                ws.cell(row=r, column=col).fill = BEST
                ws.cell(row=r, column=col + 1).fill = BEST
            if cell["awarded"]:
                ws.cell(row=r, column=col + 1).font = Font(bold=True)
        ws.cell(row=r, column=rc, value=it["recommended_value"]).font = Font(bold=True)
        ws.cell(row=r, column=rc + 1, value=it["budget_price"])
        if it["budget_price"] is not None:
            ws.cell(row=r, column=rc + 2, value=f"=D{r}*{L(rc + 1)}{r}")
    last_item = r
    for label, vals, numeric in rep["summary"]:
        r += 1
        ws.cell(row=r, column=1, value=label).font = Font(bold=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        for i, v in enumerate(vals):
            col = fo + 2 * i
            o = t["offers"][i]
            if label.startswith("Wartość oferty wg cen") and last_item >= first_item:
                val = f"=SUM({L(col + 1)}{first_item}:{L(col + 1)}{last_item})"
            elif numeric:
                key = {
                    "Wartość początkowa oferty": "value_initial",
                    "Upusty negocjacyjne": "negotiation_discount",
                    "Wartość oferty po upustach negocjacyjnych": "value_after_negotiation",
                    "Upusty pozostałe": "other_discounts",
                    "Wartość ostateczna oferty": "value_final",
                    "Wartość wybranych pozycji": "selected_value",
                }.get(label)
                val = o.get(key) if key else v
            else:
                val = v
            ws.cell(row=r, column=col, value=val)
            ws.merge_cells(start_row=r, start_column=col, end_row=r, end_column=col + 1)
        if label.startswith("Wartość ostateczna"):
            ws.cell(row=r, column=rc, value=rep["totals"]["recommended"])
            if last_item >= first_item and rep["items"] and rep["items"][0]["budget_price"] is not None:
                ws.cell(row=r, column=rc + 2, value=f"=SUM({L(rc + 2)}{first_item}:{L(rc + 2)}{last_item})")
            else:
                ws.cell(row=r, column=rc + 2, value=rep["totals"]["budget"])
            for cc in range(1, last + 1):
                ws.cell(row=r, column=cc).fill = SEL
    for row in ws.iter_rows(min_row=5, max_row=r, max_col=last):
        for x in row:
            x.border = BORDER
            if isinstance(x.value, (int, float)) or (isinstance(x.value, str) and x.value.startswith("=")):
                x.number_format = NUM
    f = rep["footer"]
    r += 2
    for a, b in [
        ("Wybrana oferta", f["selected_name"]),
        ("Wartość rekomendowana", f["selected_value"]),
        ("Uzasadnienie wyboru", f["justification"]),
        ("Budżet", f["budget"]),
        ("Wynik (budżet – oferta)", f["budget_diff"]),
        ("Zapytania wysłano do", f["inquiries"]),
        ("Uwagi", f["comments"]),
    ]:
        ws.cell(row=r, column=1, value=a).font = Font(bold=True)
        x = ws.cell(row=r, column=3, value=b)
        if isinstance(b, (int, float)):
            x.number_format = NUM
        r += 1
    r += 2
    for i, a in enumerate(f["approvers"]):
        col = 2 + i * 2
        ws.cell(row=r, column=col, value=(a.get("stage") or "").upper()).font = Font(bold=True, color="1F3A5F")
        ws.cell(row=r + 1, column=col, value=a.get("role")).font = Font(bold=True)
        ws.cell(row=r + 4, column=col, value="…………………………")
        ws.cell(row=r + 5, column=col, value=a.get("name"))
        if a.get("decision"):
            ws.cell(row=r + 6, column=col, value=f"{a.get('decision')} {a.get('date') or ''}".strip())
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 48
    ws.column_dimensions["C"].width = 7
    ws.column_dimensions["D"].width = 9
    for cc in range(fo, last + 1):
        ws.column_dimensions[L(cc)].width = 15
    ws.freeze_panes = ws.cell(row=first_item, column=fo)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
