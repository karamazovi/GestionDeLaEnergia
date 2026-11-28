"""T11/E9 parte 1: el flujo de potencia y la evaluación vectorizados reproducen a los escalares.
    python -m pytest tests/test_vectorized_pf.py -q -rs
"""
import numpy as np
import pytest

import power_flow as pf
import objectives as v1
import objectives_v2 as v2
import power_flow_vec as pfv
import objectives_v2_vec as v2vec
import medellin as M1            # redes originales (ems_phd/networks)
import capurgana as C1
from networks_v2 import medellin as M2, capurgana as C2

NETS = [(M2, "medellin_v2"), (C2, "capurgana_v2"), (M1, "medellin_orig"), (C1, "capurgana_orig")]
CFGS = [("base_case", v2.ModelConfig(current_limit="base_case")), ("default", v2.ModelConfig()),
        ("legacy", v2.LEGACY)]


def profiles(mod):
    return mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, mod.COST_PROFILE_PU


def mixed_x(net, n, rng):
    """Despacho mixto como la inicialización de T03: ceros, ±5 % y ±100 % de P_rated."""
    pr = np.repeat([p for (_, _, p, _, _) in net["batteries"]], 24).astype(float)
    frac = rng.choice([0.0, 0.05, -0.05, 1.0, -1.0], size=(n, pr.size))
    return frac * pr


@pytest.mark.parametrize("mod,tag", NETS)
def test_run_batch_matches_scalar(mod, tag):
    net = mod.NETWORK
    pv, dem, _ = profiles(mod)
    rng = np.random.default_rng(1)
    prep = pfv.prepare(net)
    rows, refs = [], []
    for _ in range(20):
        t = int(rng.integers(24))
        per_node = {}
        for (node, _, pr, _, _) in net["batteries"]:
            per_node[node] = per_node.get(node, 0.0) + rng.uniform(-pr, pr)
        P_net = v1._build_P_net(net, pv, dem, t, per_node)
        refs.append(pf.run(net, P_net))
        row = np.zeros(prep["n_nodes"])
        for node, p in P_net.items():
            row[prep["pos"][node]] = p
        rows.append(row)
    V, I, loss, n_it, conv = pfv.run_batch(prep, np.array(rows))
    for m, (Vr, Ir, Lr, itr, cr) in enumerate(refs):
        np.testing.assert_allclose(V[m], [Vr[n] for n in prep["nodes"]], rtol=0, atol=1e-9)
        np.testing.assert_allclose(I[m], [Ir[(i, j)] for (i, j, _, _) in net["branches"]], rtol=0, atol=1e-9)
        np.testing.assert_allclose(loss[m], Lr, rtol=0, atol=1e-9)
        assert n_it[m] == itr and conv[m] == cr


@pytest.mark.parametrize("mod,tag", NETS)
@pytest.mark.parametrize("name,cfg", CFGS)
def test_evaluate_batch_matches_scalar(mod, tag, name, cfg):
    net = mod.NETWORK
    X = mixed_x(net, 15, np.random.default_rng(2))
    out = v2vec.evaluate_batch(X, net, *profiles(mod), cfg)
    assert out["F"].shape == (15, 4) and out["G"].shape == (15, 2) and out["n_viol"].shape == (15,)
    for i, x in enumerate(X):
        ref = v2.evaluate(x, net, *profiles(mod), cfg)
        for k in ("F", "G", "soc", "P"):
            np.testing.assert_allclose(out[k][i], ref[k], rtol=1e-9, atol=1e-9, err_msg=f"{k} fila {i}")
        assert out["n_viol"][i] == ref["info"]["n_viol"]


def test_evaluate_batch_single():
    net = M2.NETWORK
    x = mixed_x(net, 1, np.random.default_rng(3))
    out = v2vec.evaluate_batch(x, net, *profiles(M2), v2.ModelConfig())
    ref = v2.evaluate(x[0], net, *profiles(M2), v2.ModelConfig())
    assert out["F"].shape == (1, 4) and out["soc"].shape == (1, 3, 25)
    np.testing.assert_allclose(out["F"][0], ref["F"], rtol=1e-9, atol=1e-9)
    # también con un vector 1-D
    out1 = v2vec.evaluate_batch(x[0], net, *profiles(M2), v2.ModelConfig())
    np.testing.assert_allclose(out1["F"], out["F"])
