"""T01/E0: el barrido hacia atrás/adelante coincide con un solver nodal independiente.
Estado al 25-nov-2026: PASA (error máximo de 1.8e-12 kV)."""
import pytest
from scipy.optimize import fsolve
import power_flow as pf
import objectives as ob
import medellin as M
import capurgana as C


def nodal_solve(net, P_net):
    nodes = sorted({n for br in net["branches"] for n in br[:2]})
    s, V0 = net["slack_node"], net["V_slack_kv"]
    nb = [n for n in nodes if n != s]

    def F(v):
        V = {s: V0, **{n: v[k] for k, n in enumerate(nb)}}
        inj = {n: 0.0 for n in nodes}
        for i, j, R, _ in net["branches"]:
            I = (V[i] - V[j]) * 1000.0 / R          # kV/Ω -> A
            inj[i] += I
            inj[j] -= I
        return [V[n] * inj[n] - P_net.get(n, 0.0) for n in nb]   # kV·A = kW

    v = fsolve(F, [V0] * len(nb), xtol=1e-13)
    return {s: V0, **{n: v[k] for k, n in enumerate(nb)}}


@pytest.mark.parametrize("mod", [M, C], ids=["medellin", "capurgana"])
@pytest.mark.parametrize("hour", [0, 12, 18])
def test_bfs_matches_nodal_solver(mod, hour):
    net = mod.NETWORK
    Pn = ob._build_P_net(net, mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, hour, {})
    Vb, _, _, _, conv = pf.run(net, Pn, tol=1e-10, max_iter=500)
    assert conv
    Vn = nodal_solve(net, Pn)
    assert max(abs(Vb[n] - Vn[n]) for n in Vn) < 1e-8
