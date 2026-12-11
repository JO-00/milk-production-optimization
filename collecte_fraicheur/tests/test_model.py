"""Cas simples dont on connaît la réponse à la main.

Lancer (depuis la racine du dépôt) : pytest collecte_fraicheur/tests
"""
import pytest

from collecte_fraicheur.scenarios import Scenario, apply_scenario
from collecte_fraicheur.solver import solve
from collecte_fraicheur.tests.helpers import make


def test_une_ferme_profit_calcule_a_la_main():
    # Ferme à 15 km (9, 12), 1000 L prêts à 5:00. Vitesse 60 km/h : 0,25 h par trajet.
    # Service = 10 min + 1000/500 min = 12 min = 0,2 h.
    # Départ 4:45 (juste à temps), pompage 5:00 → 5:12, retour 5:27 : âge 0,45 h → P1.
    # Profit = (1,30 − 0,85)·1000 − 0,8·30 km − 10·0,7 h − 50 = 450 − 24 − 7 − 50 = 369
    out = solve(make([(9, 12, 1000, 5.0)]))
    assert out.status == "optimal"
    r = out.routes[0]
    assert r.departure == pytest.approx(4.75, abs=1e-3)
    assert r.return_time == pytest.approx(5.45, abs=1e-3)
    assert out.farms[0].age_class == "P1"
    assert out.kpis.profit == pytest.approx(369, abs=0.01)


def test_lait_trop_vieux_pas_collecte():
    # Traite finie à 0:00, le camion ne peut partir qu'à 10:30 : le lait aurait plus de 10 h
    # en arrivant (gâté) → la ferme n'est pas collectée, on paie la pénalité 0,30·1000.
    out = solve(make([(9, 12, 1000, 0.0)], open_time=10.5))
    assert out.status == "optimal"
    assert not out.farms[0].collected
    assert out.kpis.profit == pytest.approx(-300, abs=0.01)
    assert out.integration.pollution["wasted_milk"] == 1


def test_capacite_un_seul_voyage():
    # Deux fermes de 6000 L, une citerne de 10 000 L, un seul voyage : une seule ferme collectée.
    out = solve(make([(9, 12, 6000, 5.0), (-9, 12, 6000, 5.0)], max_trips=1))
    assert sum(f.collected for f in out.farms) == 1
    assert out.kpis.litres_left == pytest.approx(6000)


def test_capacite_deux_voyages():
    # Le même camion repasse au hub pour vider sa citerne : les deux fermes sont collectées.
    out = solve(make([(9, 12, 6000, 5.0), (-9, 12, 6000, 5.0)], max_trips=2))
    assert all(f.collected for f in out.farms)
    assert len(out.routes) == 1 and len(out.routes[0].hub_returns) == 2
    assert out.routes[0].path.count("HUB") == 3


def test_fraicheur_contre_distance():
    # Deux fermes de 5000 L à 60 km, à angle droit. Un seul camion pour les deux : 205 km mais
    # le lait arrive avec 3,1 h → P2. Deux camions : 240 km, lait en P1.
    # La fraîcheur rapporte 2·5000·(1,30 − 1,10) = 2000 DT pour ~28 DT de km et 50 DT de camion.
    farms = [(60, 0, 5000, 5.0), (0, 60, 5000, 5.0)]
    fresh = solve(make(farms, trucks=2, open_time=4.0))
    dist = solve(make(farms, trucks=2, open_time=4.0, objective="distance"))
    assert fresh.kpis.trucks_used == 2
    assert fresh.kpis.litres_by_class["P1"] == pytest.approx(10000)
    assert dist.kpis.trucks_used == 1
    assert dist.kpis.litres_by_class["P2"] == pytest.approx(10000)
    assert dist.kpis.total_km < fresh.kpis.total_km
    assert fresh.kpis.profit - dist.kpis.profit > 1800


def test_on_attend_la_fin_de_la_traite():
    out = solve(make([(9, 12, 1000, 8.0)]))
    stop = out.routes[0].stops[0]
    assert stop.pickup == pytest.approx(8.0, abs=1e-3)
    assert out.routes[0].departure == pytest.approx(7.75, abs=1e-3)   # pas d'attente inutile


def test_heure_limite_de_collecte():
    # La ferme doit être collectée avant 5:10 mais le camion ne peut pas y être avant 5:15.
    inp = make([(9, 12, 1000, 4.0)], open_time=5.0)
    inp.farms[0].latest_pickup = 5.1
    out = solve(inp)
    assert not out.farms[0].collected


def test_graphe_creux_reste_realisable():
    farms = [(x, y, 1500, 5.0 + (k % 3) * 0.5) for k, (x, y) in
             enumerate([(5, 5), (-5, 6), (8, -4), (-7, -6), (12, 1), (-12, 2), (3, 14), (-2, -13)])]
    full = solve(make(farms, trucks=2, max_trips=2))
    sparse = solve(make(farms, trucks=2, max_trips=2, road={"neighbours": 3}))
    assert sparse.status in ("optimal", "feasible")
    assert sparse.model_size["arcs"] < full.model_size["arcs"]
    assert sparse.kpis.profit <= full.kpis.profit + 1e-6     # moins de routes : jamais mieux


def test_sorties_integration():
    out = solve(make([(9, 12, 2000, 5.0), (-9, 12, 1500, 5.0)], trucks=2))
    integ = out.integration
    assert integ.production["tokens_by_class"]["P1"] == round(out.kpis.litres_by_class["P1"] / 1000)
    assert {s["age_class"] for s in integ.blending_sources} <= {"P1", "P2", "P3"}
    assert sum(s["available_l"] for s in integ.blending_sources) == pytest.approx(3500)
    assert all(s["cost"] > 0.85 for s in integ.blending_sources)          # achat + transport
    assert sum(h["kwh"] for h in integ.energy["cooling_kwh_by_hour"]) == pytest.approx(3500 * 0.02)


def test_scenario_panne_reduit_la_flotte():
    base = make([(9, 12, 1000, 5.0)], trucks=2)
    assert apply_scenario(base, Scenario(name="x", trucks_delta=-1)).fleet.trucks == 1
    assert apply_scenario(base, Scenario(name="x", ready_shift_h=1)).farms[0].ready_time == pytest.approx(6.0)


def test_deux_tournees_maximum_par_camion():
    # Trois fermes de 6000 L, une citerne de 10 000 L : chaque tournée ne prend qu'une ferme.
    # Avec 2 tournées max par camion, on ne peut collecter que 2 fermes (le modèle ne doit pas
    # « emprunter » un passage au hub pour faire une 3e tournée).
    out = solve(make([(9, 12, 6000, 5.0), (-9, 12, 6000, 5.0), (12, -9, 6000, 5.0)], max_trips=2,
                     close_time=20.0))
    assert sum(f.collected for f in out.farms) == 2
    assert all(r.path.count("HUB") <= 3 for r in out.routes)
