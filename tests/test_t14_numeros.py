"""T14: check_numbers.py no deja números del manuscrito sin origen."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
TEX = os.path.join(os.path.dirname(__file__), "..", "JES_submission", "manuscript_JES.tex")


@pytest.mark.skipif(not os.path.isfile(TEX), reason="el manuscrito no va en el repo público")
def test_cero_numeros_sin_origen():
    import check_numbers
    assert check_numbers.main() == 0