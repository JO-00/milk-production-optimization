"""
Tests du modèle de mélange (model.py + solver.py).

Lancer depuis le dossier du module :   pytest
(adapter les imports selon l'arborescence : voir le bloc try/except ci-dessous)
"""

import json
from pathlib import Path

import pytest

try:
    from schema import BlendingInput
    from solver import solve
except ImportError:
    from schema import BlendingInput
    from solver import solve


def sample_path() -> Path:
    """data/sample_input.json, que les tests soient dans tests/ ou à côté du module."""
    here = Path(__file__).resolve().parent
    for folder in (here, here.parent):
        candidate = folder / "data" / "sample_input.json"
        if candidate.exists():
            return candidate
    raise FileNotFoundError("data/sample_input.json introuvable")


def make(sources, products, penalty=5.0):
    return BlendingInput.model_validate(
        {"sources": sources, "products": products,
         "params": {"shortage_penalty": penalty}}
    )


def liters(out, source, product):
    return sum(a.liters for a in out.allocation
               if a.source == source and a.product == product)


def test_mix_two_milks_to_reach_fat_norm():
    """Exemple du cours : 1000 L à 3,5 % de gras.
    A = 3,2 % à 0,90 D/L ; B = 4,2 % à 1,10 D/L.
    Mélange attendu : 700 L de A + 300 L de B, coût 960 D."""
    inp = make(
        [{"id": "A", "available_l": 5000, "cost": 0.90, "fat": 3.2, "protein": 3.0, "age_class": "P1"},
         {"id": "B", "available_l": 5000, "cost": 1.10, "fat": 4.2, "protein": 3.0, "age_class": "P1"}],
        [{"id": "bouteille", "demand_l": 1000, "fat_min": 3.5, "allowed_age": ["P1"]}],
    )
    out = solve(inp)
    assert out.status == "optimal"
    assert liters(out, "A", "bouteille") == pytest.approx(700)
    assert liters(out, "B", "bouteille") == pytest.approx(300)
    assert out.total_cost == pytest.approx(960)
    assert out.blend_quality["bouteille"].fat == pytest.approx(3.5)
    assert out.shortage["bouteille"] == 0


def test_freshness_is_respected():
    """Un lait P3 (vieux) ne doit jamais aller dans un produit qui n'accepte que P1."""
    inp = make(
        [{"id": "frais", "available_l": 1000, "cost": 2.0, "fat": 3.5, "protein": 3.0, "age_class": "P1"},
         {"id": "vieux", "available_l": 1000, "cost": 0.1, "fat": 3.5, "protein": 3.0, "age_class": "P3"}],
        [{"id": "bouteille", "demand_l": 500, "allowed_age": ["P1"]}],
    )
    out = solve(inp)
    assert liters(out, "vieux", "bouteille") == 0
    assert liters(out, "frais", "bouteille") == pytest.approx(500)


def test_shortage_keeps_model_feasible():
    """Pénurie : pas assez de lait -> le modèle reste réalisable, avec un manque chiffré."""
    inp = make(
        [{"id": "A", "available_l": 100, "cost": 1.0, "fat": 3.5, "protein": 3.0, "age_class": "P1"}],
        [{"id": "p", "demand_l": 150}],
    )
    out = solve(inp)
    assert out.status == "optimal"
    assert out.shortage["p"] == pytest.approx(50)
    assert out.total_cost == pytest.approx(100)          # achat seul
    assert out.objective_value == pytest.approx(100 + 5 * 50)  # + pénalité


def test_impossible_norm_gives_full_shortage_not_failure():
    """Norme impossible à atteindre (gras min 5 % alors que max des sources = 4,2 %) :
    le solveur ne plante pas, il laisse toute la demande non satisfaite."""
    inp = make(
        [{"id": "A", "available_l": 1000, "cost": 1.0, "fat": 4.2, "protein": 3.0, "age_class": "P1"}],
        [{"id": "p", "demand_l": 300, "fat_min": 5.0}],
    )
    out = solve(inp)
    assert out.status == "optimal"
    assert out.shortage["p"] == pytest.approx(300)
    assert out.allocation == []
    assert out.blend_quality["p"].fat is None   # pas de moyenne sans volume


def test_shadow_price_matches_finite_difference():
    """Prix dual = variation réelle de l'objectif pour 1 L de plus."""
    base = json.loads(sample_path().read_text(encoding="utf-8"))
    out = solve(BlendingInput.model_validate(base))
    for src in base["sources"]:
        bumped = json.loads(json.dumps(base))
        for s in bumped["sources"]:
            if s["id"] == src["id"]:
                s["available_l"] += 1
        out2 = solve(BlendingInput.model_validate(bumped))
        delta = out2.objective_value - out.objective_value
        assert delta == pytest.approx(out.shadow_prices[src["id"]], abs=1e-4)


def test_supply_matches_demand_in_sample():
    base = json.loads(sample_path().read_text(encoding="utf-8"))
    inp = BlendingInput.model_validate(base)
    out = solve(inp)
    by_product = out.liters_by_product()
    for p in inp.products:
        assert by_product.get(p.id, 0) + out.shortage[p.id] >= p.demand_l - 1e-6
    # aucune source ne dépasse sa disponibilité
    by_source = out.liters_by_source()
    for s in inp.sources:
        assert by_source.get(s.id, 0) <= s.available_l + 1e-6


def test_output_is_valid_json_contract():
    out = solve(BlendingInput.model_validate_json(sample_path().read_text(encoding="utf-8")))
    again = type(out).model_validate_json(out.model_dump_json())
    assert again == out