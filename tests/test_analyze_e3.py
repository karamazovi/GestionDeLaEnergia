"""Pruebas rapidas de analyze_E3 con datos sinteticos (no lee results_v2)."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import analyze_E3 as ae  # noqa: E402


def test_hv_punto_conocido():
    z, o = np.zeros(4), np.ones(4)
    hv = ae.hv_of(np.full((1, 4), 0.5), np.zeros((1, 2)), z, o)
    assert abs(hv - 0.6 ** 4) < 1e-12
    # infactible o fuera de 1.1 no cuentan
    assert ae.hv_of(np.full((1, 4), 0.5), np.ones((1, 2)), z, o) == 0.0
    assert ae.hv_of(np.full((1, 4), 1.2), np.zeros((1, 2)), z, o) == 0.0


def test_a12():
    assert ae.a12([5, 6, 7], [1, 2, 3]) == 1.0
    assert ae.a12([1, 2, 3], [5, 6, 7]) == 0.0
    assert ae.a12([1, 2, 3], [1, 2, 3]) == 0.5


def test_holm():
    p = np.array([0.04, 0.001, 0.02, 0.5])
    h = ae.holm(p)
    assert (h >= p).all() and (h <= 1).all()
    assert (np.argsort(h, kind="stable") == np.argsort(p, kind="stable")).all()
    assert abs(h[1] - 0.004) < 1e-12


def test_art():
    rng = np.random.default_rng(0)
    rows = [dict(y=10 * (a == "A1") + rng.normal(), a=a, b=b)
            for a in ["A0", "A1"] for b in ["B0", "B1"] for _ in range(30)]
    t = ae.art_anova(pd.DataFrame(rows)).set_index("efecto")
    assert t.loc["a", "p"] < 1e-6 and t.loc["a", "eta2_parcial"] > 0.5
    assert t.loc["a:b", "p"] > 0.01
