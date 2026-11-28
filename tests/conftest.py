"""Rutas compartidas para las pruebas. Ejecutar desde la raíz: python -m pytest tests -q"""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EMS = os.path.abspath(os.path.join(ROOT, "ems_phd"))
for p in (os.path.join(ROOT, "python"), EMS, os.path.join(EMS, "networks")):
    if p not in sys.path:
        sys.path.insert(0, p)
RAW_V1 = os.path.join(ROOT, "results", "raw")
