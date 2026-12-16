"""Wspólny model danych raportów (PDF / Word / Excel) – tabela porównawcza i protokół negocjacji."""
from __future__ import annotations

from datetime import date


def money(v, dec=2) -> str:
    if v is None or v == "":
        return ""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    s = f"{abs(v):,.{dec}f}".replace(",", " ").replace(".", ",")
    return ("-" if v < 0 else "") + s


def qty(v) -> str:
    if v is None or v == "":
        return ""
    v = float(v)
    if v == int(v):
        return f"{int(v):,}".replace(",", " ")
    return money(v, 3).rstrip("0").rstrip(",")


def pct(v) -> str:
    return "" if v is None else money(v, 2) + " %"


def contractor_label(o: dict) -> str:
    return (o.get("contractor") or {}).get("name") or "(brak)"


def table_report(t: dict, settings: dict) -> dict:
    """Zwraca strukturę: header (pola), offers (kolumny), item_rows, summary_rows, footer."""
    cur = t.get("currency") or "PLN"
    offers = t["offers"]
    sel = t.get("selected_offer_id")
    header = {
        "company": settings.get("company_name") or "",
        "contract": t.get("contract_name") or "",
        "contract_code": t.get("contract_code") or "",
        "task": t.get("task_number") or "",
        "title": f"Tabela porównawcza nr {t.get('number') or ''} – {t.get('title') or ''}".strip(" –"),
        "product": t.get("product") or "",
        "kind": t.get("kind") or "",
        "date": t.get("table_date") or date.today().isoformat(),
        "status": t.get("status") or "",
        "responsible": t.get("responsible") or "",
        "currency": cur,
        "region": t.get("region") or "",
        "purchase_type": t.get("purchase_type") or "",
    }
    cols = []
    for o in offers:
        c = o.get("contractor") or {}
        ct = o.get("contact") or {}
        cols.append(
            {
                "id": o["id"],
                "name": c.get("name") or "",
                "phone": ct.get("phone") or c.get("phone") or "",
                "email": ct.get("email") or c.get("email") or "",
                "person": ct.get("name") or "",
                "nip": c.get("nip") or "",
                "vat": c.get("vat_status") or "",
                "selected": o["id"] == sel,
                "rank": o.get("rank"),
            }
        )
    item_rows = []
    for i, it in enumerate(t["items"], 1):
        cells = []
        for o in offers:
            iv = o["item_values"][str(it["id"])]
            cells.append(
                {
                    "price": iv["price_final"],
                    "value": iv["value_final"],
                    "price_initial": iv["price_initial"],
                    "best": it.get("best_offer_id") == o["id"],
                    "awarded": it.get("awarded_offer_id") == o["id"],
                }
            )
        aw = next((o for o in offers if o["id"] == it.get("awarded_offer_id")), None)
        rec_val = aw["item_values"][str(it["id"])]["value_final"] if aw else None
        item_rows.append(
            {
                "lp": i,
                "description": it.get("description") or "",
                "unit": it.get("unit") or "",
                "qty": it.get("qty"),
                "cells": cells,
                "recommended_value": rec_val,
                "budget_price": it.get("budget_price"),
                "budget_value": it.get("budget_value"),
            }
        )

    def per(fn):
        return [fn(o) for o in offers]

    summary = [
        ("Wartość oferty wg cen jednostkowych", per(lambda o: money(o["value_after_negotiation"] + (float(o.get("extra_neg_discount") or 0)))), True),
        ("Wartość początkowa oferty", per(lambda o: money(o["value_initial"])), True),
        ("Upusty negocjacyjne", per(lambda o: money(o["negotiation_discount"]) if o["negotiation_discount"] else ""), True),
        ("Wartość oferty po upustach negocjacyjnych", per(lambda o: money(o["value_after_negotiation"])), True),
        ("Upusty pozostałe", per(lambda o: money(o.get("other_discounts")) if o.get("other_discounts") else ""), True),
        ("Protokół z negocjacji (nr / data)", per(lambda o: o.get("protocols") or ""), False),
        ("Wartość ostateczna oferty", per(lambda o: money(o["value_final"])), True),
        ("Łączny upust", per(lambda o: pct(o.get("discount_pct")) if o.get("discount_pct") else ""), False),
        ("Forma płatności", per(lambda o: o.get("payment_form") or ""), False),
        ("Termin płatności od otrzymania faktury", per(lambda o: o.get("payment_term") or ""), False),
        ("Zatrzymanie / zabezpieczenie należytego wykonania", per(lambda o: o.get("performance_bond") or ""), False),
        ("Termin realizacji", per(lambda o: o.get("execution_term") or ""), False),
        ("Gwarancja", per(lambda o: o.get("warranty") or ""), False),
        ("Data ważności oferty", per(lambda o: o.get("validity") or ""), False),
        ("Waluta i kurs", per(lambda o: f"{o.get('currency') or cur}" + (f" / {o.get('exchange_rate')}" if o.get("exchange_rate") else "")), False),
        ("Koszty finansowe", per(lambda o: o.get("financial_costs") or ""), False),
        ("Wartość wybranych pozycji", per(lambda o: money(o["selected_value"]) if o["selected_value"] else ""), True),
        ("Miejsce w rankingu (cena)", per(lambda o: str(o["rank"]) if o.get("rank") else ""), False),
        ("Status VAT (biała lista)", per(lambda o: (o.get("contractor") or {}).get("vat_status") or ""), False),
        ("Uwagi", per(lambda o: o.get("comments") or ""), False),
    ]
    always = ("Wartość oferty wg", "Wartość początkowa", "Wartość ostateczna", "Upusty negocjacyjne", "Łączny upust")
    summary = [row for row in summary if row[0].startswith(always) or any(str(v).strip() for v in row[1])]
    sel_o = t.get("selected_offer")
    approvers = [a for a in (t.get("approvers") or []) if a.get("role") or a.get("name") or a.get("stage")]
    if not approvers:
        approvers = [{"stage": e.get("stage") or "", "role": e.get("role") or "", "name": ""} for e in settings.get("default_path") or []]
    footer = {
        "selected_name": contractor_label(sel_o) if sel_o else "",
        "selected_value": t.get("recommended_value"),
        "justification": t.get("justification") or "",
        "inquiries": t.get("inquiries_sent_to") or ", ".join(c["name"] for c in cols),
        "comments": t.get("comments") or "",
        "budget": t.get("budget_total"),
        "budget_diff": t.get("budget_diff"),
        "budget_pct": t.get("budget_pct"),
        "optimal": t.get("optimal_value"),
        "approvers": approvers,
    }
    totals = {
        "recommended": t.get("recommended_value"),
        "budget": t.get("budget_total"),
        "diff": t.get("budget_diff"),
        "pct": t.get("budget_pct"),
    }
    return {"header": header, "cols": cols, "items": item_rows, "summary": summary, "footer": footer, "totals": totals}


def stage_groups(approvers: list) -> list:
    """Sąsiednie osoby z tym samym etapem -> [(etap, start, liczba)] do scalania nagłówka podpisów."""
    groups = []
    for i, a in enumerate(approvers):
        st = (a.get("stage") or "").strip()
        if groups and groups[-1][0] == st:
            groups[-1][2] += 1
        else:
            groups.append([st, i, 1])
    return [tuple(g) for g in groups]


def negotiation_report(t: dict, n: dict, settings: dict) -> dict:
    o = next((x for x in t["offers"] if x["id"] == n.get("offer_id")), None)
    c = (o or {}).get("contractor") or {}
    rows = []
    if o:
        for i, it in enumerate(t["items"], 1):
            iv = o["item_values"][str(it["id"])]
            rows.append(
                {
                    "lp": i,
                    "description": it.get("description") or "",
                    "unit": it.get("unit") or "",
                    "qty": it.get("qty"),
                    "p0": iv["price_initial"],
                    "v0": iv["value_initial"],
                    "p1": iv["price_final"],
                    "v1": iv["value_final"],
                }
            )
    v0 = o["value_initial"] if o else None
    v1 = o["value_final"] if o else None
    disc = (v0 - v1) if (v0 is not None and v1 is not None) else None
    terms = []
    if o:
        for label, key in [
            ("Forma płatności", "payment_form"),
            ("Termin płatności", "payment_term"),
            ("Zabezpieczenie / zatrzymanie", "performance_bond"),
            ("Termin realizacji", "execution_term"),
            ("Gwarancja", "warranty"),
            ("Ważność oferty", "validity"),
        ]:
            if o.get(key):
                terms.append((label, o.get(key)))
    return {
        "number": n.get("number") or "",
        "date": n.get("neg_date") or "",
        "place": n.get("place") or "",
        "mode": n.get("mode") or "",
        "round": n.get("round") or 1,
        "company": settings.get("company_name") or "Zamawiający",
        "company_address": settings.get("company_address") or "",
        "company_nip": settings.get("company_nip") or "",
        "our": n.get("participants_our") or "",
        "their": n.get("participants_their") or "",
        "contractor": c.get("name") or "",
        "contractor_nip": c.get("nip") or "",
        "contractor_address": ", ".join(x for x in [c.get("address"), " ".join(y for y in [c.get("postal_code"), c.get("city")] if y)] if x),
        "tp_number": t.get("number") or "",
        "tp_title": t.get("title") or "",
        "contract": t.get("contract_name") or "",
        "subject": n.get("subject") or "",
        "findings": n.get("findings") or "",
        "agreed": n.get("agreed_terms") or "",
        "conclusions": n.get("conclusions") or "",
        "rows": rows,
        "v0": v0,
        "v1": v1,
        "disc": disc,
        "disc_pct": (disc / v0 * 100) if (disc is not None and v0) else None,
        "terms": terms,
        "currency": (o or {}).get("currency") or t.get("currency") or "PLN",
    }
