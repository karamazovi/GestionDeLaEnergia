"""T05: una unidad minima de cada algoritmo x operador del factorial E3 termina y escribe sus 4 archivos. < 120 s."""
import json
import os
import shutil
import subprocess
import sys

import pandas as pd

from conftest import ROOT

RUN = os.path.join(ROOT, "python", "run_v2.py")
NORM = os.path.join(ROOT, "results_v2", "norm")
NATIVE = {"nsga2", "nsga3", "rvea", "agemoea2", "smsemoa"}
POP, NEVAL = 30, 300


def _run(out, *extra):
    r = subprocess.run([sys.executable, RUN, *map(str, extra), "--out", out], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def _norm(out, final=True):
    os.makedirs(os.path.join(out, "norm"), exist_ok=True)
    for f in ("medellin.csv", "medellin_final.csv") if final else ("medellin.csv",):
        shutil.copy(os.path.join(NORM, f), os.path.join(out, "norm", f))


def test_e3_todos_los_algoritmos_y_operadores(tmp_path):
    out = str(tmp_path)
    _norm(out)
    args = ("--exp", "E3", "--network", "medellin", "--algos", "all", "--operator", "sbx,de", "--runs", 1,
            "--pop", POP, "--n-eval", NEVAL, "--workers", 4)
    _run(out, *args)
    d = tmp_path / "E3" / "medellin"
    esperadas = [f"{a}_{o}_s7" for a in ("nsga2", "nsga3", "moead", "rvea", "agemoea2", "smsemoa")
                 for o in ("sbx", "de")] + ["mopso_na_s7"]
    for t in esperadas:
        for suf in ("F.csv", "X.csv", "G.csv", "meta.json"):
            assert (d / f"{t}_{suf}").exists(), f"{t}_{suf}"
        m = json.load(open(d / f"{t}_meta.json"))
        algo = t.split("_")[0]
        assert m["norm_source"] == "final" and m["vectorized"] is True
        assert m["constraint_handling"] == ("constraint_domination" if algo in NATIVE else "penalty M=1e3")
        assert m["n_eval"] == NEVAL, (t, m["n_eval"])      # mismo presupuesto para todos
        assert m["n_soc_terminal_viol"] == 0 and m["n_sol"] >= 1
        assert pd.read_csv(d / f"{t}_F.csv").shape[1] == 4
    assert len(pd.read_csv(d / "metrics.csv")) == len(esperadas) == 13
    assert not list(d.glob("*_error.txt"))


def test_e3_sin_norm_final_avisa_y_usa_de(tmp_path):
    out = str(tmp_path)
    _norm(out, final=False)
    so = _run(out, "--exp", "E3", "--network", "medellin", "--algos", "nsga2", "--operator", "sbx",
              "--runs", 1, "--pop", POP, "--n-eval", NEVAL, "--workers", 1)
    assert "AVISO" in so
    m = json.load(open(tmp_path / "E3" / "medellin" / "nsga2_sbx_s7_meta.json"))
    assert m["norm_source"] == "de"
