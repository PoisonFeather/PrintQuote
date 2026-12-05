"""Pricing engine — pure functions, no I/O, so it can be tested and trusted.

Cost model per product (all values in RON, editables in the UI):
    unit_cost   = material + ink_per_color*colors + labor_min*rate/60
    subtotal    = unit_cost*qty + setup_per_color*colors
    rush        = subtotal * rush_pct
    discount    = volume tier by quantity
    price       = (subtotal + rush) * (1 - discount) * (1 + margin) + shipping

Area products (banners, stickers) take dimensions; their material/ink are per square metre.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Product:
    id: str
    name: str
    unit: str                 # "buc" or "m2"
    material: float           # per unit, or per m2
    ink_per_color: float      # per unit / per m2, per colour
    setup_per_color: float    # per order, per colour
    labor_min: float          # minutes per unit / per m2
    labor_rate: float         # RON per hour
    margin_pct: float
    min_qty: float
    tiers: list[tuple[float, float]]  # [(min_qty, discount_pct)] descending


def tier_discount(qty: float, tiers: list[tuple[float, float]]) -> float:
    for min_qty, pct in sorted(tiers, key=lambda t: t[0], reverse=True):
        if qty >= min_qty:
            return pct
    return 0.0


def compute(product: Product, qty: float, colors: int = 1, width_m: float = 0.0,
            height_m: float = 0.0, rush_pct: float = 0.0, shipping: float = 0.0,
            discount_pct: float = 0.0) -> dict:
    if qty <= 0:
        raise ValueError("quantity must be positive")
    colors = max(0, int(colors))

    if product.unit == "m2":
        if width_m <= 0 or height_m <= 0:
            raise ValueError("width and height are required for area products")
        area = width_m * height_m * qty
        material = product.material * area
        ink = product.ink_per_color * colors * area
        labor = product.labor_min * area * product.labor_rate / 60
        setup = product.setup_per_color * colors
        units_note = f"{qty:g} buc × {width_m:g}×{height_m:g} m = {area:.2f} m²"
    else:
        material = product.material * qty
        ink = product.ink_per_color * colors * qty
        labor = product.labor_min * qty * product.labor_rate / 60
        setup = product.setup_per_color * colors
        units_note = f"{qty:g} buc"

    base = material + ink + labor + setup
    discount = max(tier_discount(qty, product.tiers), discount_pct)
    after_discount = base * (1 - discount / 100)
    rush = after_discount * rush_pct / 100
    price = (after_discount + rush) * (1 + product.margin_pct / 100) + shipping
    profit = price - shipping - after_discount - rush

    return {
        "product_id": product.id,
        "product_name": product.name,
        "unit_note": units_note,
        "cost": {
            "material": round(material, 2),
            "ink": round(ink, 2),
            "labor": round(labor, 2),
            "setup": round(setup, 2),
            "base": round(base, 2),
        },
        "discount_pct": discount,
        "rush_pct": rush_pct,
        "shipping": round(shipping, 2),
        "price": round(price, 2),
        "unit_price": round(price / qty, 2) if qty else 0.0,
        "profit": round(profit, 2),
        "margin_real_pct": round(profit / price * 100, 1) if price else 0.0,
    }
