"""Prueba de humo de run_v2.py (T03). Debe tardar < 60 s."""
import os
import subprocess
import sys

import pandas as pd

from conftest import ROOT

RUN = os.path.join(ROOT, "python", "run_v2.py")


def _run(*args):
    r = subprocess.run([sys.executable, RUN, *map(str, args)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_norm_y_pilot_humo(tmp_path):
    out = str(tmp_path)
    _run("--exp", "norm", "--network", "medellin", "--pop", 10, "--ngen", 2, "--workers", 2, "--out", out)
    df = pd.read_csv(tmp_path / "norm" / "medellin.csv").set_index("tipo")
    assert {"ideal", "nadir"} <= set(df.index)
    cols = ["OF1", "OF2", "OF3", "OF4"]
    assert (df.loc["nadir", cols] >= df.loc["ideal", cols]).all()

    args = ("--exp", "pilot", "--network", "medellin", "--algos", "nsga2", "--runs", 1,
            "--pop", 12, "--ngen", 2, "--workers", 1, "--out", out)
    _run(*args)
    d = tmp_path / "pilot" / "medellin"
    for suf in ("F.csv", "X.csv", "G.csv", "meta.json"):
        assert (d / f"nsga2_sbx_s7_{suf}").exists()
    assert pd.read_csv(d / "nsga2_sbx_s7_F.csv").shape[1] == 4
    m0 = (d / "nsga2_sbx_s7_F.csv").stat().st_mtime_ns
    _run(*args)
    assert (d / "nsga2_sbx_s7_F.csv").stat().st_mtime_ns == m0
