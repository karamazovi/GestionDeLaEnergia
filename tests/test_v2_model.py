"""T02/E1: criterios de aceptación del modelo v2 (python/objectives_v2.py y python/ems_problem_v2.py).
Mientras objectives_v2 no exista, estas pruebas se SALTAN. T02 solo se da por terminada con 0 saltadas y 0 fallidas:
    python -m pytest tests/test_v2_model.py -q -rs
"""
import glob, os
import numpy as np
import pandas as pd
import pytest

v2 = pytest.importorskip("objectives_v2")
import objectives as v1
import medellin as M
import capurgana as C
from conftest import RAW_V1

NETS = [(M, "medellin"), (C, "capurgana")]
RNG = np.random.default_rng(0)


def profiles(mod):
    return mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, mod.COST_PROFILE_PU


def bounds(net):
    return np.repeat([p for (_, _, p, _, _) in net["batteries"]], 24).astype(float)


def random_x(net, n):
    ub = bounds(net)
    return RNG.uniform(-ub, ub, size=(n, ub.size))


def caps(net):
    return np.array([p * t for (_, _, p, t, _) in net["batteries"]], dtype=float)


# ---------- regresión: el modo LEGACY reproduce v1 ----------
@pytest.mark.parametrize("mod,tag", NETS)
def test_legacy_reproduces_v1(mod, tag):
    files = sorted(glob.glob(os.path.join(RAW_V1, f"nsgaii_{tag}_run00_X.csv")))
    X = pd.read_csv(files[0]).values[:5] if files else random_x(mod.NETWORK, 5)
    for x in X:
        f_old = np.array(v1.evaluate(x, mod.NETWORK, *profiles(mod))[0])
        f_new = v2.evaluate(x, mod.NETWORK, *profiles(mod), v2.LEGACY)["F"]
        np.testing.assert_allclose(f_new, f_old, rtol=1e-6, atol=1e-6)


# ---------- forma de la salida ----------
@pytest.mark.parametrize("mod,tag", NETS)
def test_output_shapes(mod, tag):
    out = v2.evaluate(random_x(mod.NETWORK, 1)[0], mod.NETWORK, *profiles(mod), v2.ModelConfig())
    nb = len(mod.NETWORK["batteries"])
    assert out["F"].shape == (4,)
    assert out["G"].shape == (2,)
    assert out["soc"].shape == (nb, 25)
    assert out["P"].shape == (nb, 24)
    assert np.all(np.isfinite(out["F"]))


# ---------- SoC: límites y condición terminal ----------
@pytest.mark.parametrize("mod,tag", NETS)
def test_soc_bounds_and_cyclic_terminal(mod, tag):
    cfg = v2.ModelConfig(terminal="cyclic")
    for x in random_x(mod.NETWORK, 40):
        out = v2.evaluate(x, mod.NETWORK, *profiles(mod), cfg)
        soc = out["soc"]
        assert soc.min() >= cfg.soc_min - 1e-9
        assert soc.max() <= cfg.soc_max + 1e-9
        assert np.all(soc[:, -1] >= soc[:, 0] - 1e-6), "SoC final < SoC inicial con terminal='cyclic'"


@pytest.mark.parametrize("mod,tag", NETS)
def test_power_within_rating_and_consistent_with_soc(mod, tag):
    cfg = v2.ModelConfig()
    ub = np.array([p for (_, _, p, _, _) in mod.NETWORK["batteries"]], dtype=float)
    E = caps(mod.NETWORK)
    eta = np.sqrt(cfg.eta_rt)
    for x in random_x(mod.NETWORK, 20):
        out = v2.evaluate(x, mod.NETWORK, *profiles(mod), cfg)
        P, soc = out["P"], out["soc"]
        assert np.all(np.abs(P) <= ub[:, None] + 1e-6)
        dsoc = soc[:, 1:] - soc[:, :-1]
        expected = np.where(P >= 0, -P / (eta * E[:, None]), -P * eta / E[:, None])
        np.testing.assert_allclose(dsoc, expected, atol=1e-9)


def test_terminal_none_allows_drain():
    """Con terminal='none', despacho de descarga máxima: SoC termina en soc_min (comportamiento v1)."""
    cfg = v2.ModelConfig(terminal="none")
    x = bounds(M.NETWORK)                           # descarga máxima todas las horas
    out = v2.evaluate(x, M.NETWORK, *profiles(M), cfg)
    np.testing.assert_allclose(out["soc"][:, -1], cfg.soc_min, atol=1e-9)


# ---------- degradación ----------
def _profile(depths, start=0.5):
    """Perfil de SoC de 25 puntos con ciclos simétricos de las profundidades dadas."""
    s = [start]
    for d in depths:
        s += [start - d, start]
    s += [start] * (25 - len(s))
    return np.array(s[:25])


def test_wohler_kp1_equals_linear():
    import battery
    soc = _profile([0.3, 0.2, 0.1])
    cfg = v2.ModelConfig(battery_model="wohler", k_p=1.0, calendar_years=None, c_pack_usd_kwh=None)
    got = v2.degradation_cost(soc, 10_000.0, cfg)
    ref = battery.degradation_cost(list(soc[:-1]), replacement_usd=cfg.c_rep_fixed_usd,
                                   n_life_cycles=int(cfg.n_ref), dod_ref=cfg.dod_ref)
    assert got == pytest.approx(ref, rel=1e-9)


def test_wohler_penalises_deep_cycles_less_than_shallow_ones():
    """Con k_p > 1 un ciclo a DoD_ref cuesta lo mismo que en el modelo lineal y uno poco profundo cuesta menos."""
    base = dict(calendar_years=None, c_pack_usd_kwh=200.0)
    lin = v2.ModelConfig(battery_model="linear", **base)
    woh = v2.ModelConfig(battery_model="wohler", k_p=1.5, **base)
    deep, shallow = _profile([0.4], start=0.85), _profile([0.2])
    assert v2.degradation_cost(_profile([0.0]), 10_000.0, woh) == pytest.approx(0.0, abs=1e-12)
    # DoD = 0.4 < DoD_ref: Wöhler (k_p>1) < lineal
    assert v2.degradation_cost(deep, 10_000.0, woh) < v2.degradation_cost(deep, 10_000.0, lin)
    assert v2.degradation_cost(shallow, 10_000.0, woh) < v2.degradation_cost(shallow, 10_000.0, lin)


def test_calendar_ageing_and_pack_scaling():
    cfg = v2.ModelConfig(battery_model="wohler", calendar_years=15.0, c_pack_usd_kwh=200.0)
    flat = np.full(25, 0.5)
    c10 = v2.degradation_cost(flat, 10_000.0, cfg)
    assert c10 == pytest.approx(200.0 * 10_000.0 / (365.0 * 15.0), rel=1e-9)
    assert v2.degradation_cost(flat, 4_000.0, cfg) == pytest.approx(c10 * 0.4, rel=1e-9)


# ---------- restricciones de red ----------
@pytest.mark.parametrize("mod,tag", NETS)
def test_constraint_vector_consistent_with_check_constraints(mod, tag):
    import power_flow as pf
    net = mod.NETWORK
    x = np.zeros(len(net["batteries"]) * 24)
    out = v2.evaluate(x, net, *profiles(mod), v2.ModelConfig(constraints="explicit"))
    any_viol = False
    for t in range(24):
        Pn = v1._build_P_net(net, *profiles(mod)[:2], t, {})
        V, I, *_ = pf.run(net, Pn)
        any_viol |= bool(pf.check_constraints(net, V, I))
    assert (out["G"].max() > 0) == any_viol


def test_constraints_none_returns_zero_G():
    out = v2.evaluate(np.zeros(72), C.NETWORK, *profiles(C), v2.ModelConfig(constraints="none"))
    assert np.all(out["G"] <= 0)


# ---------- problema pymoo ----------
def test_pymoo_problem_v2():
    pm = pytest.importorskip("ems_problem_v2")
    cfg = v2.ModelConfig()
    prob = pm.EMSProblemV2(M.NETWORK, *profiles(M), cfg, ideal=np.zeros(4), scale=np.ones(4))
    assert prob.n_var == 72 and prob.n_obj == 4 and prob.n_ieq_constr == 2
    res = prob.evaluate(random_x(M.NETWORK, 3), return_as_dictionary=True)
    assert res["F"].shape == (3, 4) and res["G"].shape == (3, 2)
