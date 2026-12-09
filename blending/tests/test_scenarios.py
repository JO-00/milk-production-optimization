"""Tests des scénarios (apply_scenario, compare, default_scenarios, make_sweep)."""

import json
from pathlib import Path

import pytest

try:
    from schema import BlendingInput
    from scenarios import (
        ALL, Scenario, ScenarioComparison, ScenarioError, apply_scenario,
        compare, default_scenarios, make_sweep, run_scenario,
    )
except ImportError:
    from schema import BlendingInput
    from scenarios import (
        ALL, Scenario, ScenarioComparison, ScenarioError, apply_scenario,
        compare, default_scenarios, make_sweep, run_scenario,
    )


def sample() -> BlendingInput:
    here = Path(__file__).resolve().parent
    for folder in (here, here.parent):
        p = folder / "data" / "sample_input.json"
        if p.exists():
            return BlendingInput.model_validate_json(p.read_text(encoding="utf-8"))
    raise FileNotFoundError("data/sample_input.json introuvable")


def src(inp, sid):
    return next(s for s in inp.sources if s.id == sid)


def test_apply_does_not_modify_base():
    inp = sample()
    before = inp.model_dump_json()
    apply_scenario(inp, Scenario(name="x", supply_factor={ALL: 0.5}, cost_factor={ALL: 2},
                                 demand_factor={ALL: 3}, outages=["ferme_A_P1"]))
    assert inp.model_dump_json() == before


def test_specific_key_overrides_star():
    inp = sample()
    new = apply_scenario(inp, Scenario(name="x", supply_factor={ALL: 0.5, "ferme_B_P1": 0.9}))
    assert src(new, "ferme_A_P1").available_l == pytest.approx(1500)   # 3000 * 0.5
    assert src(new, "ferme_B_P1").available_l == pytest.approx(2250)   # 2500 * 0.9


def test_outage_sets_volume_to_zero():
    new = apply_scenario(sample(), Scenario(name="x", outages=["ferme_C_P2"]))
    assert src(new, "ferme_C_P2").available_l == 0


def test_unknown_id_is_rejected():
    with pytest.raises(ScenarioError) as exc:
        apply_scenario(sample(), Scenario(name="x", outages=["ferme_inconnue"]))
    assert "ferme_inconnue" in str(exc.value)
    with pytest.raises(ScenarioError):
        apply_scenario(sample(), Scenario(name="x", demand_factor={"yaourt": 1.2}))


def test_negative_factor_is_rejected():
    with pytest.raises(ValueError):
        Scenario(name="x", supply_factor={ALL: -0.1})


def test_uniform_cost_increase_scales_total_cost():
    """Tous les coûts +15 % : même allocation, donc coût d'achat ×1,15 exactement."""
    comp = compare(sample(), [Scenario(name="prix +15 %", cost_factor={ALL: 1.15})])
    base, s = comp.results
    assert base.total_cost == pytest.approx(6650)
    assert s.total_cost == pytest.approx(6650 * 1.15)
    assert s.delta_cost == pytest.approx(6650 * 0.15)
    assert s.delta_cost_pct == pytest.approx(15.0)
    assert s.shortage_l == 0


def test_demand_increase_creates_shortage():
    """Offre totale = 10 000 L ; demande 8 500 L ×1,2 = 10 200 L -> manque."""
    comp = compare(sample(), [Scenario(name="demande +20 %", demand_factor={ALL: 1.2})])
    s = comp.results[1]
    assert s.demand_l == pytest.approx(10200)
    assert s.shortage_l > 0
    assert s.service_rate < 100
    assert s.delta_shortage_l == pytest.approx(s.shortage_l)


def test_base_row_has_no_deltas_and_full_service():
    comp = compare(sample(), [])
    base = comp.base
    assert base.name == "Situation de base"
    assert base.delta_cost is None and base.delta_shortage_l is None
    assert base.service_rate == 100.0
    assert base.cost_per_l == pytest.approx(6650 / 8500, rel=1e-3)


def test_outage_never_lowers_objective():
    """Retirer une source ne peut pas améliorer l'objectif (achat + pénalités)."""
    comp = compare(sample(), [Scenario(name="panne A_P3", outages=["ferme_A_P3"])])
    assert comp.results[1].objective_value >= comp.results[0].objective_value - 1e-6


def test_default_scenarios_all_solve():
    comp = compare(sample(), default_scenarios(sample()))
    assert len(comp.results) == 5
    assert all(r.status == "optimal" for r in comp.results)
    # la plus grosse source (ferme_A_P1, 3000 L) est ciblée par la baisse et la panne
    names = [r.name for r in comp.results]
    assert any("ferme_A_P1" in n for n in names)


def test_duplicate_names_rejected():
    with pytest.raises(ScenarioError):
        compare(sample(), [Scenario(name="a"), Scenario(name="a")])
    with pytest.raises(ScenarioError):
        compare(sample(), [Scenario(name="Situation de base")])


def test_sweep_objective_is_monotone():
    """Moins d'approvisionnement ne peut jamais améliorer l'objectif."""
    scenarios = make_sweep("supply", [0.9, 0.8, 0.7, 0.6, 0.5])
    comp = compare(sample(), scenarios)
    objectives = [r.objective_value for r in comp.results]
    assert all(b >= a - 1e-6 for a, b in zip(objectives, objectives[1:]))
    assert objectives[-1] > objectives[0]


def test_table_and_dataframe_and_json_roundtrip():
    comp = compare(sample(), default_scenarios(sample()))
    rows = comp.table()
    assert len(rows) == 5 and "output" not in rows[0]
    df = comp.to_dataframe()
    assert list(df["name"])[0] == "Situation de base"
    again = ScenarioComparison.model_validate_json(comp.model_dump_json())
    assert again == comp


def test_run_scenario_alone():
    r = run_scenario(sample(), Scenario(name="seul", cost_factor={ALL: 2}))
    assert r.total_cost == pytest.approx(6650 * 2)
    assert r.delta_cost is None            # pas de comparaison avec la base ici
