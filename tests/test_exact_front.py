"""T04 etapa A: el NLP de exact_front.py reproduce el BFS y su solución se valida con objectives_v2."""
import numpy as np
import pytest

pytest.importorskip("pyomo")
import conftest  # noqa: F401
import exact_front as ef
import objectives_v2 as ov2
import power_flow as pf
import objectives as v1

CFG = ov2.ModelConfig(current_limit="base_case")


@pytest.mark.parametrize("name", ["medellin", "capurgana"])
def test_cero_coincide_con_bfs(name):
    nm = ef._load_net(name)
    m = ef.build_model(nm, CFG)
    for b in range(m.nB):
        for t in range(24):
            m.Pch[b, t].fix(0.0)
            m.Pdis[b, t].fix(0.0)
    ef.set_objective(m, 2)
    ef.warm_start(m)
    r = ef.solve(m)
    assert r["status"] == "ok", r
    net = nm.NETWORK
    loss = 0.0
    for t in range(24):
        V, I, pl, *_ = pf.run(net, v1._build_P_net(net, nm.PV_PROFILE_PU, nm.DEMAND_PROFILE_PU, t, {}))
        loss += pl
        for n in m.free:
            assert abs(m.V[n, t].value - V[n]) < 1e-6
        for (i, j) in m.br_list:
            assert abs(m.I[i, j, t].value - I[(i, j)]) < 1e-4
    assert abs(r["f2"] - loss) < 1e-4 * max(1.0, abs(loss)) + 1e-4


def _check(name, k):
    nm = ef._load_net(name)
    m = ef.build_model(nm, CFG)
    ef.set_objective(m, k)
    ef.warm_start(m)
    r = ef.solve(m)
    assert r["status"] == "ok", r
    x = ef.extract_x(m)
    ev = ef.reevaluate(x, nm, CFG)
    assert np.all(ev["G"] <= 1e-6), ev["G"]
    assert np.all(ev["soc"][:, 24] >= ev["soc"][:, 0] - 1e-6)
    for i, key in enumerate(("f1", "f2", "f3")):
        assert abs(ev["F"][i] - r[key]) <= 5e-3 * abs(r[key]), (key, ev["F"][i], r[key])
    return r, ef.reevaluate(np.zeros(72), nm, CFG)


def test_min_f1_medellin():
    r, base = _check("medellin", 1)
    assert r["f1"] <= base["F"][0] + 1e-6


def test_min_f2_capurgana():
    r, base = _check("capurgana", 2)
    assert r["f2"] <= base["F"][1] + 1e-6


@pytest.mark.parametrize("name,k", [("medellin", 1), ("medellin", 2), ("capurgana", 1), ("capurgana", 2)])
def test_relajacion_es_cota_inferior(name, k):
    pytest.importorskip("cvxpy")
    nm = ef._load_net(name)
    rel = ef.build_relaxation(nm, CFG, with_eps=False).solve(k)
    assert rel["status"] in ("optimal", "optimal_inaccurate"), rel
    m = ef.build_model(nm, CFG)
    ef.set_objective(m, k)
    ef.warm_start(m)
    r = ef.solve(m)
    assert r["status"] == "ok", r
    nlp = r[f"f{k}"]
    print(f"\n{name} min f{k}: LB={rel['LB']:.6f} NLP={nlp:.6f} brecha_exactitud={rel['exact_gap']:.3e}")
    assert rel["LB"] <= nlp + 1e-6 * abs(nlp)
