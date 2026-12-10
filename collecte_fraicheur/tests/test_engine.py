"""Journée simulée : cohérence avec le plan, décisions manuelles, réaction aux imprévus."""
import pytest

from collecte_fraicheur.engine import DayEngine, Disruption, run_day
from collecte_fraicheur.solver import solve
from collecte_fraicheur.tests.helpers import make

FOUR = [(10, 0, 3000, 5.0), (14, 4, 3000, 5.0), (-10, 0, 3000, 5.0), (-14, -4, 3000, 5.0)]


def test_journee_calme_egale_au_plan():
    # Sans bruit ni imprévu, la simulation exécute exactement le plan : même profit.
    inp = make([(9, 12, 1000, 5.0)])
    plan = solve(inp)
    day = run_day(inp, "reoptimisation", [], noise=0.0, seed=1)
    assert day["kpis"]["profit"] == pytest.approx(plan.kpis.profit, abs=0.01)
    assert day["kpis"]["litres_by_class"]["P1"] == 1000


def test_mode_manuel():
    eng = DayEngine(make([(9, 12, 1000, 5.0)]), mode="simulation", disruptions=[], noise=0.0)
    eng.advance()
    st = eng.get_snapshot()
    assert st["awaiting_user"]
    ids = [d["id"] for d in st["available_decisions"]]
    assert ids == ["T1>F1"]
    with pytest.raises(ValueError):
        eng.submit_action("T1>F9")
    eng.submit_action("T1>F1")
    st = eng.get_snapshot()
    assert st["awaiting_user"] and [d["id"] for d in st["available_decisions"]] == ["T1>HUB"]
    eng.submit_action("T1>HUB")
    assert eng.is_finished
    assert eng.final["kpis"]["litres_collected"] == 1000


def test_wait_fait_avancer_l_horloge():
    eng = DayEngine(make([(9, 12, 1000, 5.0)]), mode="simulation", disruptions=[], noise=0.0)
    eng.advance()
    t0 = eng.now
    eng.submit_action("WAIT")
    assert eng.now > t0


def test_hybride_simplexe():
    eng = DayEngine(make(FOUR, trucks=2), mode="hybrid", disruptions=[], noise=0.0)
    eng.advance()
    evs = eng.submit_action("SIMPLEX")
    assert any(e["type"] == "REPLAN" for e in evs)
    assert any(e["type"] == "ACTION_FIRED" and e["source"] == "HYBRID_SIMPLEX" for e in evs)


def test_panne_la_reoptimisation_recupere_le_lait():
    # Le camion 1 (celui qui a la première tournée du plan) tombe en panne juste après le départ.
    # Le plan fixe abandonne la suite de ses tournées ; la ré-optimisation les confie au camion 2.
    inp = make(FOUR, trucks=2, capacity=6000, max_trips=2)
    dis = [Disruption(type="breakdown", truck=1, time=4.6)]
    fixed = run_day(inp, "plan_fixe", dis, noise=0.0, seed=1)
    reopt = run_day(inp, "reoptimisation", dis, noise=0.0, seed=1)
    assert reopt["kpis"]["litres_collected"] > fixed["kpis"]["litres_collected"]
    assert reopt["kpis"]["profit"] > fixed["kpis"]["profit"]
    assert reopt["replans"] >= 2


def test_retard_de_traite_le_camion_attend():
    inp = make([(9, 12, 1000, 5.0)])
    eng = DayEngine(inp, disruptions=[Disruption(type="late_milking", farm="F1", delay_h=1.0)], noise=0.0)
    evs = eng.advance()
    assert any(e.get("transition_id") == "LATE_F1" for e in evs)
    farm = eng.final["farms"][0]
    assert farm["pickup"] >= 6.0 - 1e-6           # pompage après la vraie fin de traite


def test_reproductible():
    inp = make(FOUR, trucks=2)
    a = run_day(inp, "reoptimisation", [], noise=0.2, seed=3)
    b = run_day(inp, "reoptimisation", [], noise=0.2, seed=3)
    assert a["kpis"] == b["kpis"]


def test_replanification_avec_lait_a_bord():
    # L'accident arrive quand les camions ont déjà du lait à bord : le solveur doit repartir
    # de leur position, avec ce lait (et son âge) dans le modèle.
    inp = make(FOUR, trucks=2, max_trips=2)
    dis = [Disruption(type="traffic", time=5.45, end=7.0, factor=1.5)]
    eng = DayEngine(inp, disruptions=dis, noise=0.0)
    evs = eng.advance()
    replans = [e for e in evs if e["type"] == "REPLAN"]
    assert len(replans) >= 2
    assert all(e["status"] in ("optimal", "feasible") for e in replans)
    k = next(i for i, e in enumerate(evs) if e["type"] == "REPLAN" and "accident" in e["reason"])
    before = next(e for e in reversed(evs[:k]) if e.get("snapshot"))
    assert any(t["load"] > 0 for t in before["snapshot"]["trucks"])      # du lait était bien à bord
    assert eng.final["kpis"]["litres_collected"] == 12000


def test_panne_frappe_le_camion_le_plus_charge():
    # Sans numéro de camion, la panne touche celui qui a le plus de lait devant lui (pire cas).
    inp = make(FOUR, trucks=2, capacity=6000, max_trips=2)
    eng = DayEngine(inp, disruptions=[Disruption(type="breakdown", time=4.6)], noise=0.0)
    evs = eng.advance()
    hit = next(e for e in evs if e.get("transition_id", "").startswith("BREAKDOWN_T"))
    first = next(e for e in evs if e["type"] == "REPLAN")["plan"]
    load = {int(k): sum(3000 for f in v if f != "HUB") for k, v in first.items()}
    assert int(hit["transition_id"][-1]) == max(load, key=lambda t: (load[t], -t))


def test_reoptimisation_jamais_pire_que_le_plan_sans_bruit():
    # Même plan du matin, accident imprévu, pas de bruit : le simulateur voit juste, donc un
    # nouveau plan n'est adopté que s'il fait mieux -> la ré-optimisation ne peut pas faire moins bien.
    inp = make(FOUR, trucks=2, max_trips=2)
    dis = [Disruption(type="traffic", time=5.45, end=8.0, factor=1.8)]
    fixed = run_day(inp, "plan_fixe", dis, noise=0.0, seed=1)
    reopt = run_day(inp, "reoptimisation", dis, noise=0.0, seed=1, morning_plan=fixed["morning_plan"])
    assert reopt["kpis"]["profit"] >= fixed["kpis"]["profit"] - 1e-6


def test_decisions_un_camion_a_la_fois():
    eng = DayEngine(make(FOUR, trucks=2), mode="simulation", disruptions=[], noise=0.0)
    eng.advance()
    ids = [d["id"] for d in eng.get_snapshot()["available_decisions"]]
    assert ids and len({i.split(">")[0] for i in ids}) == 1
