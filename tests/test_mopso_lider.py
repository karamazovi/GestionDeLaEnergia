"""mopso.py: la ruleta de lideres no falla cuando el archivo colapsa en puntos identicos (fallo de T11, 27-nov-2026)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import mopso  # noqa: E402


def test_lider_con_archivo_colapsado():
    a = mopso._Archive(10)
    a._X, a._F = np.zeros((4, 2)), np.ones((4, 3))
    assert 0 <= a.select_leader() < 4
