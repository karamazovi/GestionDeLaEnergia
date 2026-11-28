"""T01/E0: factibilidad del caso base (despacho cero) con los datos de red corregidos de python/networks_v2.
Con despacho cero solo deben aparecer las sobrecorrientes estructurales documentadas en cada módulo
(STRUCTURAL_OVERCURRENT) y ninguna violación de tensión. Ejecutar: python -m pytest tests/test_e0_feasibility.py -q
"""
import importlib

import numpy as np
import pytest

import objectives as v1
import objectives_v2 as v2
import power_flow as pf

REDES = ["medellin", "capurgana"]


def _net(red):
    m = importlib.import_module(f"networks_v2.{red}")
    return m, (m.PV_PROFILE_PU, m.DEMAND_PROFILE_PU, m.COST_PROFILE_PU)


@pytest.mark.parametrize("red", REDES)
def test_base_case_only_documented_structural_violations(red):
    m, prof = _net(red)
    N = m.NETWORK
    imax = {(i, j): im for (i, j, _, im) in N["branches"]}
    found = set()
    for t in range(24):
        V, I, _, _, conv = pf.run(N, v1._build_P_net(N, prof[0], prof[1], t, {}))
        assert conv, f"BFS no convergió en la hora {t}"
        assert not [s for s in pf.check_constraints(N, V, I) if s.startswith("Voltage")]
        found |= {(b, t) for b, a in I.items() if abs(a) > imax[b]}
    expected = {(b, t) for b, hs in m.STRUCTURAL_OVERCURRENT.items() for t in hs}
    assert found == expected


@pytest.mark.parametrize("red", REDES)
def test_base_case_limit_makes_zero_dispatch_feasible(red):
    m, prof = _net(red)
    x0 = np.zeros(len(m.NETWORK["batteries"]) * 24)
    strict = v2.evaluate(x0, m.NETWORK, *prof, v2.ModelConfig(current_limit="strict"))
    base = v2.evaluate(x0, m.NETWORK, *prof, v2.ModelConfig(current_limit="base_case"))
    if m.STRUCTURAL_OVERCURRENT:
        assert strict["G"][0] > 0      # las estructurales sí cuentan con el límite estricto
    else:
        assert np.all(strict["G"] <= 0)  # sin estructurales, el caso base es factible incluso en modo estricto
    assert np.all(base["G"] <= 0)      # con la holgura del caso base siempre es factible


@pytest.mark.parametrize("red", REDES)
def test_base_case_limit_still_penalises_dispatch(red):
    """La holgura no apaga la restricción: G(base_case) <= G(strict), y cargar a potencia
    plena desde la hora 0 sigue produciendo violaciones."""
    m, prof = _net(red)
    ub = np.repeat([p for (_, _, p, _, _) in m.NETWORK["batteries"]], 24).astype(float)
    rng = np.random.default_rng(1)
    for x in list(rng.uniform(-ub, ub, size=(10, ub.size))) + [-ub]:
        s = v2.evaluate(x, m.NETWORK, *prof, v2.ModelConfig(current_limit="strict"))["G"]
        b = v2.evaluate(x, m.NETWORK, *prof, v2.ModelConfig(current_limit="base_case"))["G"]
        assert np.all(b <= s + 1e-12)
    g_full_charge = v2.evaluate(-ub, m.NETWORK, *prof, v2.ModelConfig(current_limit="base_case"))["G"]
    assert g_full_charge.max() > 0
