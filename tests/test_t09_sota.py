"""T09/E8: redes CC (variantes A y B), despacho cero y NLP min f1 de la variante A reevaluado."""
import numpy as np
import pytest

pytest.importorskip("pyomo")
import conftest  # noqa: F401
import exact_front as ef
import objectives_v2 as ov2
import t09_sota as t9


def test_cargan_las_dos_variantes_y_difieren_solo_donde_deben():
    import networks_sota
    a, _ = t9.load("A")
    b, _ = t9.load("B")
    assert [x[0] for x in a.NETWORK["pv_generators"]] == [13, 25, 30]
    assert [x[0] for x in b.NETWORK["pv_generators"]] == [12, 25, 30]
    assert [bb[2] * bb[3] for bb in a.NETWORK["batteries"]] == [2000, 1000, 1500]      # kWh
    assert [bb[2] * bb[3] for bb in b.NETWORK["batteries"]] == [10000, 6000, 4000]
    assert len(a.PV_PROFILE_PU) == len(a.DEMAND_PROFILE_PU) == len(a.COST_PROFILE_PU) == 24
    # R y P iguales a networks_v2; solo cambia I_max
    assert all(d[0] == "Imax" for d in networks_sota.diferencias_vs_v2())


@pytest.mark.parametrize("var", ["A", "B"])
def test_despacho_cero_factible(var):
    b = t9.base_case(var)
    assert b["G0"] == 0 and b["G1"] == 0, b


def test_nlp_min_f1_A_coincide_con_OF1():
    nm, (net, pv, dem, cost) = t9.load("A")
    cfg = t9.cfg_cc()
    m = ef.build_model(nm, cfg, terminal_equal=True)
    ef.set_objective(m, 1)
    ef.warm_start(m)
    r = ef.solve(m)
    assert r["status"] == "ok", r
    ev = ef.reevaluate(ef.extract_x(m), nm, cfg)
    assert np.all(ev["G"] <= 1e-6)
    assert abs(ev["F"][0] - r["f1"]) <= 5e-3 * abs(r["f1"]), (ev["F"][0], r["f1"])
