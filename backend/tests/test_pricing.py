"""Pricing engine tests: the maths must be right before anyone quotes a client."""
import pytest

from app.pricing import Product, compute, tier_discount


def tricou() -> Product:
    return Product(id="t", name="Tricou", unit="buc", material=20.0, ink_per_color=1.0,
                   setup_per_color=30.0, labor_min=1.0, labor_rate=60.0, margin_pct=50.0,
                   min_qty=10, tiers=[(100, 10.0), (50, 5.0)])


def banner() -> Product:
    return Product(id="b", name="Banner", unit="m2", material=40.0, ink_per_color=5.0,
                   setup_per_color=20.0, labor_min=2.0, labor_rate=60.0, margin_pct=40.0,
                   min_qty=1, tiers=[])


def test_tier_picks_highest_qualifying():
    assert tier_discount(120, [(100, 10.0), (50, 5.0)]) == 10.0
    assert tier_discount(60, [(100, 10.0), (50, 5.0)]) == 5.0
    assert tier_discount(10, [(100, 10.0), (50, 5.0)]) == 0.0


def test_unit_cost_math():
    # 100 buc, 2 culori: material 2000 + ink 200 + labor 100 + setup 60 = 2360
    r = compute(tricou(), qty=100, colors=2)
    assert r["cost"]["material"] == 2000
    assert r["cost"]["ink"] == 200
    assert r["cost"]["labor"] == 100
    assert r["cost"]["setup"] == 60
    assert r["cost"]["base"] == 2360
    # 10% tier, then 50% margin
    assert r["discount_pct"] == 10.0
    assert r["price"] == pytest.approx(2360 * 0.9 * 1.5, rel=1e-6)


def test_area_product_uses_square_metres():
    # 2 banners of 3x1 m => 6 m2; material 240, ink 5*2*6=60, labor 6*2*1=12, setup 40
    r = compute(banner(), qty=2, colors=2, width_m=3, height_m=1)
    assert r["cost"]["material"] == 240
    assert r["cost"]["ink"] == 60
    assert r["cost"]["labor"] == 12
    assert r["cost"]["base"] == 352
    assert "6.00 m²" in r["unit_note"]


def test_area_product_requires_dimensions():
    with pytest.raises(ValueError):
        compute(banner(), qty=1, colors=1)


def test_rush_and_shipping_are_added_after_discount():
    base = compute(tricou(), qty=100, colors=1)
    rushed = compute(tricou(), qty=100, colors=1, rush_pct=20, shipping=50)
    expected = base["price"] * 1.2 + 50
    assert rushed["price"] == pytest.approx(expected, rel=1e-6)
    assert rushed["shipping"] == 50


def test_zero_quantity_rejected():
    with pytest.raises(ValueError):
        compute(tricou(), qty=0)
