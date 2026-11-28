"""Pruebas de tune_v2 (T06/E4). Correr desde la raiz: python -m pytest tests\\test_tune_v2.py -q -rs"""
import json
import os

import numpy as np
import pandas as pd
import pytest

import conftest  # noqa: F401  (rutas)
import tune_v2 as t
import run_v2 as rv

NORM_DIR = os.path.join(conftest.ROOT, "results_v2", "E4", "norm")   # cache real de las 6 normas
RANGOS = dict(eta_c=(5, 30), p_c=(0.6, 1.0), eta_m=(5, 50), p_m=t.PM_RANGE, F=(0.2, 0.9), CR=(0.1, 1.0),
              prob_neighbor_mating=(0.7, 1.0))


def test_make_instance_pv_distinto_demanda_igual():
    import importlib
    for red in rv.NETS:
        base = importlib.import_module(f"networks_v2.{red}")
        for d in range(3):
            m = t.make_instance(red, d)
            assert len(m.PV_PROFILE_PU) == 24
            assert not np.allclose(m.PV_PROFILE_PU, base.PV_PROFILE_PU)
            assert list(m.DEMAND_PROFILE_PU) == list(base.DEMAND_PROFILE_PU)
            assert list(m.COST_PROFILE_PU) == list(base.COST_PROFILE_PU)
            assert m.NETWORK is base.NETWORK and m.STRUCTURAL_OVERCURRENT == base.STRUCTURAL_OVERCURRENT


def test_norma_por_instancia_nadir_mayor_que_ideal():
    for k in range(t.N_INST):
        red, d = t.instance_of_trial(k)
        ideal, nadir = t.norm_for(red, d, NORM_DIR)
        assert (nadir > ideal).all(), (red, d, ideal, nadir)


@pytest.mark.parametrize("algo,op", [("nsga2", "sbx"), ("moead", "de")])
def test_estudio_corto(tmp_path, algo, op):
    out = str(tmp_path / "E4")
    row = t.tune(algo, op, trials=3, n_eval=400, workers=1, out=out, norm_dir=NORM_DIR)
    assert os.path.exists(os.path.join(out, f"optuna_{algo}_{op}.db"))
    df = pd.read_csv(os.path.join(out, "best_params.csv"))
    r = df[(df.algo == algo) & (df.op == op)].iloc[0]
    assert r.n_trials == 3 and r.valor >= 0
    p = json.loads(r.params)
    for k, v in p.items():
        if k == "n_neighbors":
            assert v in (10, 20, 30, 50)
        else:
            lo, hi = RANGOS[k]
            assert lo <= v <= hi, (k, v)
    assert ("F" in p) == (op == "de") and ("eta_c" in p) == (op == "sbx")
    assert ("n_neighbors" in p) == (algo == "moead")
    # reanudar: no repite trials
    t.tune(algo, op, trials=3, n_eval=400, workers=1, out=out, norm_dir=NORM_DIR)
    assert pd.read_csv(os.path.join(out, "best_params.csv")).n_trials.iloc[0] == 3
