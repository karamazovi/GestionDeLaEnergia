"""T06: seleccion robusta de hiperparametros (python/t06_seleccion_v2.py)."""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import t06_seleccion_v2 as sel  # noqa: E402


def _trials():
    # instancia facil (mediana 0.70) e instancia dificil (mediana 0.50)
    return pd.DataFrame([
        dict(number=0, value=0.72, instancia="facil", params={"F": 0.1}),   # 1.03 x mediana
        dict(number=1, value=0.70, instancia="facil", params={"F": 0.2}),
        dict(number=2, value=0.68, instancia="facil", params={"F": 0.3}),
        dict(number=3, value=0.60, instancia="dificil", params={"F": 0.4}),  # 1.20 x mediana: el mejor
        dict(number=4, value=0.50, instancia="dificil", params={"F": 0.4}),  # repetido
        dict(number=5, value=0.40, instancia="dificil", params={"F": 0.5}),
    ])


def test_candidatos_quitan_efecto_instancia_y_repetidos():
    c = sel.candidates(_trials(), "nsga2", "de", k=3)
    assert [n for n, _ in c] == ["default", "trial3", "trial0", "trial1"]
    assert c[0][1] == dict(F=0.5, CR=0.9, eta_m=20.0, p_m=1.0 / 72)


def test_default_moead_y_mopso():
    assert sel.default_params("moead", "sbx") == dict(eta_c=15.0, p_c=0.9, eta_m=20.0, p_m=1.0 / 72,
                                                      n_neighbors=20, prob_neighbor_mating=0.9)
    assert sel.default_params("mopso", "na") == dict(w_max=0.9, w_min=0.4, c1=2.0, c2=2.0)


def test_pick_media_en_instancias():
    u = pd.DataFrame([dict(algo="a", op="de", candidato=c, params=c, hv=h, instancia=i)
                      for c, hs in [("default", (0.6, 0.5)), ("trial3", (0.7, 0.45)), ("trial0", (0.62, 0.49))]
                      for i, h in zip(("x", "y"), hs)])
    s, win = sel.pick(u)
    assert len(s) == 3 and win.candidato.tolist() == ["trial3"]   # media 0.575 > 0.555 > 0.55


def test_analisis_holm_a12_y_archivos():
    import numpy as np
    import t06_analisis_v2 as an
    # Holm: [0.01, 0.04, 0.03] -> [0.03, 0.06, 0.06]
    assert np.allclose(an.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
    assert an.a12([2, 3], [1, 1]) == 1.0 and an.a12([1], [1]) == 0.5
    for red in ("medellin", "capurgana"):
        r, k, _ = an.analyze(red)
        assert len(r) == 13 and r.n.eq(30).all() and set(r.signo) <= {"+", "-", "="}
