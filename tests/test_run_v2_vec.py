"""T11b: run_v2.py vectorizado y --no-vec dan los mismos resultados (misma semilla => misma trayectoria). < 90 s."""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd

from conftest import ROOT

RUN = os.path.join(ROOT, "python", "run_v2.py")
NORM = os.path.join(ROOT, "results_v2", "norm", "medellin.csv")


def _run(out, *extra):
    os.makedirs(os.path.join(out, "norm"), exist_ok=True)
    shutil.copy(NORM, os.path.join(out, "norm", "medellin.csv"))
    args = ["--exp", "pilot", "--network", "medellin", "--algos", "nsga2,moead", "--runs", "1",
            "--pop", "12", "--ngen", "3", "--workers", "1", "--out", out, *extra]
    r = subprocess.run([sys.executable, RUN, *args], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_vec_igual_a_no_vec(tmp_path):
    a, b = str(tmp_path / "vec"), str(tmp_path / "novec")
    _run(a)
    _run(b, "--no-vec")
    da, db = os.path.join(a, "pilot", "medellin"), os.path.join(b, "pilot", "medellin")
    for tag in ("nsga2_sbx_s7", "moead_de_s7"):
        Fa, Fb = (pd.read_csv(os.path.join(d, f"{tag}_F.csv")).to_numpy() for d in (da, db))
        assert Fa.shape == Fb.shape and Fa.size > 0
        np.testing.assert_allclose(Fa, Fb, rtol=0, atol=1e-6, err_msg=tag)
        ma, mb = (json.load(open(os.path.join(d, f"{tag}_meta.json"))) for d in (da, db))
        assert ma["vectorized"] is True and mb["vectorized"] is False
        for k in ("n_eval", "n_sol", "n_feasible", "n_soc_terminal_viol"):
            assert ma[k] == mb[k], k
