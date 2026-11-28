"""Instancias de T08 ('red@k') y T11 ('red#n') en exact_front._load_net, y TOPSIS de t17."""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "python"))
import exact_front as ef  # noqa: E402
from t17_modelo_v2 import topsis  # noqa: E402


def test_red_escalada_n_baterias():
    base = ef._load_net("medellin").NETWORK
    for n in (3, 6, 9):
        b = ef._load_net(f"medellin#{n}").NETWORK["batteries"]
        nodos = [x[0] for x in b]
        assert len(b) == n and len(set(nodos)) == n and base["slack_node"] not in nodos
        assert b[:3] == base["batteries"]
    nuevas = [x[0] for x in ef._load_net("medellin#6").NETWORK["batteries"][3:]]
    cargas = base["P_load_peak_kw"]
    libres = [c for c in cargas if c not in {6, 14, 31, base["slack_node"]} and c not in nuevas]
    assert min(cargas[n] for n in nuevas) >= max(cargas[n] for n in libres)
    assert base["batteries"] == ef._load_net("medellin").NETWORK["batteries"]   # no muta la base


def test_dia_tipo_trae_su_pv():
    df = pd.read_csv(os.path.join(HERE, "..", "results_v2", "E6", "dias_tipo_capurgana.csv"))
    m = ef._load_net("capurgana@2")
    assert m.PV_PROFILE_PU == [float(df.loc[2, f"pv_h{h:02d}"]) for h in range(24)]
    assert m.FECHA == df.loc[2, "fecha_medoide"]


def test_topsis_elige_el_compromiso():
    F = np.array([[0.0, 10.0], [10.0, 0.0], [4.0, 4.0], [9.0, 9.0]])
    assert topsis(F) == 2
