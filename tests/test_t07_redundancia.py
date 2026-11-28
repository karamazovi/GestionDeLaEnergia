import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python"))
import t07_redundancia as t7


def _datos_duplicado():
    rng = np.random.default_rng(1)
    t = np.linspace(0, 1, 60)
    # OF1 y OF2 en conflicto, OF3 = OF1, OF4 independiente (en conflicto con todo via t2)
    return np.c_[t, 1 - t, t, rng.random(60)]


def test_duplicado_delta_cero_y_hv():
    F = _datos_duplicado()
    F[:, 3] = 1 - F[:, 0] ** 2  # OF4 funcion de OF1: no agrega informacion nueva fuera de S={1,2}
    assert t7.delta_error(F, [0, 1]) == 0.0
    df = t7.reduccion(F)
    r = df[df.S == "OF1+OF2"].iloc[0]
    assert abs(r.hv4d_ratio - 1) < 1e-9 or r.hv4d_ratio > 0.999


def test_omitir_objetivo_en_conflicto():
    F = _datos_duplicado()
    assert t7.delta_error(F, [0]) > 0  # omite OF2, que esta en conflicto con OF1


def test_pca_no_elige_duplicados():
    F = _datos_duplicado()
    _, sel = t7.pca_seleccion(F)
    assert not ("OF1" in sel and "OF3" in sel)
    assert "OF2" in sel
