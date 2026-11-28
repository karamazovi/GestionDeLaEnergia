"""La copia de ems_phd dentro del repo (para que el repo público sea autocontenido) debe ser idéntica
al original de la tesis cuando este existe al lado (../ems_phd, solo lectura)."""
import filecmp
import os

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ORIG = os.path.abspath(os.path.join(ROOT, "..", "ems_phd"))
ARCHIVOS = ["power_flow.py", "battery.py", "networks/__init__.py", "networks/medellin.py", "networks/capurgana.py"]


@pytest.mark.parametrize("rel", ARCHIVOS)
def test_copia_existe(rel):
    assert os.path.isfile(os.path.join(ROOT, "ems_phd", rel))


@pytest.mark.skipif(not os.path.isdir(ORIG), reason="sin ../ems_phd (clon público): no hay original con qué comparar")
@pytest.mark.parametrize("rel", ARCHIVOS)
def test_copia_igual_al_original(rel):
    assert filecmp.cmp(os.path.join(ROOT, "ems_phd", rel), os.path.join(ORIG, rel), shallow=False), rel
