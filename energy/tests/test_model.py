"""Petits cas dont on connaît la réponse à la main.

Lancer : pytest energy/tests
"""
import pytest

from energy.scenarios import Scenario, apply_scenario
from energy.schema import EnergyInput
from energy.solver import solve


def make(hours, capacity=0, rate=0, eta=1.0, initial=0, grid_max=None, penalty=10):
    return EnergyInput.model_validate({
        "hours": [{"hour": i, "solar_kwh": s, "demand_kwh": d, "grid_price": p}
                  for i, (s, d, p) in enumerate(hours)],
        "battery": {"capacity_kwh": capacity, "max_rate_kwh": rate,
                    "efficiency": eta, "initial_kwh": initial},
        "params": {"grid_max_kwh": grid_max, "shortage_penalty": penalty},
    })


def test_sans_batterie_tout_au_reseau():
    # Pas de solaire, pas de batterie : coût = Σ p·d = 1·10 + 2·10 = 30
    out = solve(make([(0, 10, 1), (0, 10, 2)]))
    assert out.status == "optimal"
    assert out.total_cost == pytest.approx(30, abs=1e-2)


def test_batterie_deplace_l_achat_vers_l_heure_pas_chere():
    # h0 : prix 1, besoin 0 ; h1 : prix 10, besoin 10.
    # Optimal : acheter 10 kWh à h0, les stocker, les utiliser à h1 → coût 10 (au lieu de 100)
    out = solve(make([(0, 0, 1), (0, 10, 10)], capacity=20, rate=20))
    assert out.total_cost == pytest.approx(10, abs=1e-2)
    assert out.schedule[0].charge == pytest.approx(10, abs=1e-3)
    assert out.schedule[1].discharge == pytest.approx(10, abs=1e-3)


def test_rendement_batterie():
    # Avec η = 0.5 : pour sortir 10 kWh il faut acheter 10 / (0.5·0.5) = 40 kWh → coût 40 < 100
    out = solve(make([(0, 0, 1), (0, 10, 10)], capacity=100, rate=100, eta=0.5))
    assert out.total_cost == pytest.approx(40, abs=1e-2)


def test_solaire_gratuit():
    # Le solaire couvre tout le besoin : coût 0
    out = solve(make([(50, 30, 5)]))
    assert out.total_cost == pytest.approx(0, abs=1e-2)
    assert out.schedule[0].solar_curtailed == pytest.approx(20, abs=1e-3)


def test_manque_si_contrat_reseau_trop_petit():
    # Besoin 10, réseau limité à 6 → 4 kWh de manque, payés à la pénalité 10
    out = solve(make([(0, 10, 1)], grid_max=6, penalty=10))
    assert out.kpis.total_shortage_kwh == pytest.approx(4, abs=1e-3)
    assert out.total_cost == pytest.approx(6 * 1 + 4 * 10, abs=1e-2)
    # Le contrat réseau vaut alors pénalité − prix = 9 DT par kWh/h en plus
    assert out.shadow_prices.grid_limit == pytest.approx(9, abs=1e-2)


def test_scenario_sans_batterie_coute_plus():
    base = make([(0, 0, 1), (0, 10, 10)], capacity=20, rate=20)
    sans = apply_scenario(base, Scenario(name="x", battery_capacity_factor=0))
    assert solve(sans).total_cost > solve(base).total_cost
