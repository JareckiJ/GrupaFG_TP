"""Wczytanie tabeli porównawczej z bazy i wyliczenia (sumy, upusty, ranking, budżet)."""
from __future__ import annotations

import json

import db


def _num(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def load_table(con, table_id: int) -> dict | None:
    t = db.row(con, "SELECT * FROM tables WHERE id = ?", (table_id,))
    if not t:
        return None
    try:
        t["approvers"] = json.loads(t["approvers"] or "[]")
    except Exception:
        t["approvers"] = []
    t["items"] = db.rows(con, "SELECT * FROM items WHERE table_id = ? ORDER BY pos, id", (table_id,))
    offers = db.rows(con, "SELECT * FROM offers WHERE table_id = ? ORDER BY pos, id", (table_id,))
    for o in offers:
        c = db.row(con, "SELECT * FROM contractors WHERE id = ?", (o["contractor_id"],)) if o["contractor_id"] else None
        if c:
            c.pop("gov_raw", None)
            c["contacts"] = db.rows(con, "SELECT * FROM contacts WHERE contractor_id = ? ORDER BY is_primary DESC, id", (c["id"],))
        o["contractor"] = c or {"name": "(brak kontrahenta)", "contacts": []}
        contact = None
        if o["contact_id"]:
            contact = db.row(con, "SELECT * FROM contacts WHERE id = ?", (o["contact_id"],))
        if not contact and c:
            contact = db.row(con, "SELECT * FROM contacts WHERE contractor_id = ? ORDER BY is_primary DESC, id LIMIT 1", (c["id"],))
        o["contact"] = contact or {}
        o["prices"] = {}
        for p in db.rows(con, "SELECT * FROM prices WHERE offer_id = ?", (o["id"],)):
            o["prices"][str(p["item_id"])] = {"price_initial": p["price_initial"], "price_final": p["price_final"]}
        o["negotiations"] = db.rows(con, "SELECT * FROM negotiations WHERE offer_id = ? ORDER BY neg_date, id", (o["id"],))
    t["offers"] = offers
    t["negotiations"] = db.rows(con, "SELECT * FROM negotiations WHERE table_id = ? ORDER BY neg_date, id", (table_id,))
    compute(t)
    return t


def compute(t: dict) -> dict:
    items = t["items"]
    offers = t["offers"]
    sel_id = t.get("selected_offer_id")

    # budżet
    budget_items = 0.0
    has_item_budget = False
    for it in items:
        q = _num(it["qty"]) or 0.0
        bp = _num(it["budget_price"])
        it["budget_value"] = q * bp if bp is not None else None
        if bp is not None:
            has_item_budget = True
            budget_items += q * bp
    budget = _num(t.get("budget_manual"))
    if budget is None and has_item_budget:
        budget = budget_items
    t["budget_total"] = budget

    # oferty
    for o in offers:
        init_sum = 0.0
        fin_sum = 0.0
        any_price = False
        o["item_values"] = {}
        for it in items:
            p = o["prices"].get(str(it["id"]), {})
            pi = _num(p.get("price_initial"))
            pf = _num(p.get("price_final"))
            if pf is None:
                pf = pi
            if pi is None:
                pi = pf
            q = _num(it["qty"]) or 0.0
            if pf is not None:
                any_price = True
                fin_sum += q * pf
                init_sum += q * (pi if pi is not None else pf)
            o["item_values"][str(it["id"])] = {
                "price_initial": pi,
                "price_final": pf,
                "value_initial": q * pi if pi is not None else None,
                "value_final": q * pf if pf is not None else None,
            }
        manual_init = _num(o.get("initial_value_manual"))
        o["value_initial"] = manual_init if manual_init is not None else init_sum
        extra = _num(o.get("extra_neg_discount")) or 0.0
        o["value_after_negotiation"] = fin_sum - extra
        o["negotiation_discount"] = o["value_initial"] - o["value_after_negotiation"]
        other = _num(o.get("other_discounts")) or 0.0
        o["value_final"] = o["value_after_negotiation"] - other
        o["has_prices"] = any_price
        o["discount_pct"] = (o["negotiation_discount"] + other) / o["value_initial"] * 100 if o["value_initial"] else None
        o["protocols"] = ", ".join(
            f"{n.get('number') or ''} / {n.get('neg_date') or ''}".strip(" /") for n in o.get("negotiations", [])
        )

    # najniższe ceny per pozycja + oferta optymalna
    optimal = 0.0
    for it in items:
        best = None
        best_offer = None
        for o in offers:
            pf = o["item_values"][str(it["id"])]["price_final"]
            if pf is not None and pf > 0 and (best is None or pf < best):
                best, best_offer = pf, o["id"]
        it["best_price"] = best
        it["best_offer_id"] = best_offer
        q = _num(it["qty"]) or 0.0
        if best is not None:
            optimal += q * best
    t["optimal_value"] = optimal

    # wartości wybranych pozycji (przyznany zakres)
    for o in offers:
        o["selected_value"] = 0.0
    for it in items:
        aw = it.get("award_offer_id") or sel_id
        it["awarded_offer_id"] = aw
        for o in offers:
            if o["id"] == aw:
                v = o["item_values"][str(it["id"])]["value_final"]
                o["selected_value"] += v or 0.0

    # ranking
    valid = [o for o in offers if o["has_prices"] and o["value_final"] > 0]
    ranked = sorted(valid, key=lambda o: o["value_final"])
    for i, o in enumerate(ranked):
        o["rank"] = i + 1
    for o in offers:
        o.setdefault("rank", None)
    t["cheapest_offer_id"] = ranked[0]["id"] if ranked else None

    sel = next((o for o in offers if o["id"] == sel_id), None)
    awarded_total = sum(o["selected_value"] for o in offers)
    rec_value = awarded_total if any(it.get("award_offer_id") for it in items) else (sel["value_final"] if sel else None)
    t["recommended_value"] = rec_value
    if rec_value is not None and budget:
        t["budget_diff"] = budget - rec_value
        t["budget_pct"] = rec_value / budget * 100
    else:
        t["budget_diff"] = None
        t["budget_pct"] = None
    t["selected_offer"] = sel
    return t
