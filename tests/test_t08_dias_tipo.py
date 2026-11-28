"""T08: comprobaciones sobre los dias tipo ya generados (sin red)."""
import os

import numpy as np
import pandas as pd
import pytest

from conftest import ROOT

SITIOS = ["medellin", "capurgana"]
HCOLS = [f"pv_h{h:02d}" for h in range(24)]


@pytest.mark.parametrize("sitio", SITIOS)
def test_dias_tipo(sitio):
    csv = os.path.join(ROOT, "data", "nasa_power", f"{sitio}_2015_2024.csv")
    assert os.path.exists(csv), f"Falta {csv}: correr python/nasa_power.py"
    dt_path = os.path.join(ROOT, "results_v2", "E6", f"dias_tipo_{sitio}.csv")
    rs_path = os.path.join(ROOT, "results_v2", "E6", f"resumen_{sitio}.csv")
    assert os.path.exists(dt_path), f"Falta {dt_path}: correr python/t08_dias_tipo.py"
    dt = pd.read_csv(dt_path)
    rs = pd.read_csv(rs_path)
    assert abs(dt.peso.sum() - 1.0) < 1e-9
    assert dt[HCOLS].values.min() >= 0.0 and dt[HCOLS].values.max() <= 1.0
    assert 8 <= len(dt) <= 12
    media = rs.E_media_pu_h.iloc[0]
    pond = float((dt.peso * dt.energia_pv_pu_h).sum())
    assert abs(pond - media) / media < 0.05
