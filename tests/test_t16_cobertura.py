"""T16: dominancia debil usada en python/t16_cobertura_v2.py y salidas de E10, E1b y E6."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import t16_cobertura_v2 as cob  # noqa: E402

R2 = os.path.join(os.path.dirname(__file__), "..", "results_v2")


def test_wdom():
    A = np.array([[0.0, 0.0, 1.0], [1.0, 1.0, 0.0]])
    B = np.array([[0.5, 0.5, 1.0],    # dominado por A[0]
                  [0.5, 0.5, 0.5]])   # no dominado en 3 columnas, si en las dos primeras
    assert cob.wdom(A, B, [0, 1, 2]) == 0.5
    assert cob.wdom(A, B, [0, 1]) == 1.0


def test_salidas_completas():
    for red in ("medellin", "capurgana"):
        assert len(pd.read_csv(os.path.join(R2, "E10", f"resumen_{red}.csv"))) == 5
        c = pd.read_csv(os.path.join(R2, "E10", f"cobertura_{red}.csv"))
        assert len(c) == 30 and (c.union >= 1).all() and (c.dom4 <= c.dom123).all()
        assert len(pd.read_csv(os.path.join(R2, "E1b", f"unidades_{red}.csv"))) == 5 * 10 * 3
        d = pd.read_csv(os.path.join(R2, "E6", f"dias_{red}.csv"))
        assert len(d) == 8 and abs(d.peso.sum() - 1) < 1e-9
