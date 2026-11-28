"""
ems_problem.py — Clase pymoo Problem para el EMS 4-objetivo en microrredes DC.

Los 4 objetivos se normalizan internamente usando estimados del piloto E3
para igualar las escalas antes de entregarlos al optimizador:
    OF_norm = (OF_raw - OF_IDEAL) / OF_SCALE  →  ≈ [0, 1] por objetivo

Para convertir de vuelta a unidades físicas:
    OF_raw = OF_norm * OF_SCALE + OF_IDEAL

ponytail: bounds estimados del piloto E3 (10 runs, 60 gen, Medellín).
          Si los resultados de la red cambian ±30% del rango, actualizar OF_SCALE.
          Capurganá usa placeholders — actualizar tras E3 Capurganá.
"""

import numpy as np
from pymoo.core.problem import ElementwiseProblem

import sys, os
_HERE = os.path.dirname(__file__)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from objectives import evaluate, SOC_INIT, SOC_MIN, SOC_MAX


# ─── Estimados de normalización por red ───────────────────────────────────────
# ideal  ≈ mínimo esperado por objetivo (con margen de seguridad)
# scale  ≈ (nadir - ideal) * 1.3  →  margen para soluciones peores al piloto
#
# Medellín E3 pilot: ideal=[7077, 781, 6754, 187], nadir=[10385, 1057, 6835, 472]
# OF3 range = 81 kg CO₂ (muy estrecho) → scale pequeño pero real
#
# Capurganá: calibrado de frentes físicos previos (1489 sol):
#   OF1 15655–25227 USD/día, OF2 960–1320 kWh, OF3 11556–13203 kg CO₂, OF4 187–910 USD
#   ideal ligeramente por debajo del mínimo observado (margen para DEX)

OF_IDEAL = {
    "medellin_33":  np.array([7_000.0,  750.0, 6_750.0, 150.0]),
    "medellin":     np.array([7_000.0,  750.0, 6_750.0, 150.0]),
    "capurgana_27": np.array([14_000.0, 900.0, 11_000.0, 150.0]),
    "capurgana":    np.array([14_000.0, 900.0, 11_000.0, 150.0]),
}

OF_SCALE = {
    "medellin_33":  np.array([4_500.0, 400.0, 120.0, 450.0]),
    "medellin":     np.array([4_500.0, 400.0, 120.0, 450.0]),
    "capurgana_27": np.array([12_000.0, 500.0, 3_000.0, 800.0]),
    "capurgana":    np.array([12_000.0, 500.0, 3_000.0, 800.0]),
}

# Punto de referencia para el hipervolumen en espacio normalizado.
# Con OF_norm ≈ [0,1], el nadir normalizado es ≈ 1.0, ref = 1.5 da margen.
REF_POINT_NORM_EMS = np.array([1.5, 1.5, 1.5, 1.5])


class EMSProblem(ElementwiseProblem):
    """
    Problema EMS: 72 variables continuas, 4 objetivos normalizados ≈ [0,1],
    sin restricciones explícitas (SoC por reparación en evaluate()).
    """

    def __init__(self, network, pv_profile, demand_profile, cost_profile):
        batteries = network["batteries"]  # [(node, type, P_rated, t_ch, t_dis)]
        n_bat = len(batteries)
        n_var = n_bat * 24

        xl = []
        xu = []
        for (_, _, P_rated, _, _) in batteries:
            xl.extend([-P_rated] * 24)
            xu.extend([ P_rated] * 24)

        super().__init__(
            n_var=n_var,
            n_obj=4,
            n_ieq_constr=0,
            xl=np.array(xl, dtype=float),
            xu=np.array(xu, dtype=float),
        )

        self.network        = network
        self.pv_profile     = pv_profile
        self.demand_profile = demand_profile
        self.cost_profile   = cost_profile

        net_name = network.get("name", "medellin")
        self._ideal = OF_IDEAL.get(net_name, OF_IDEAL["medellin"])
        self._scale = OF_SCALE.get(net_name, OF_SCALE["medellin"])

    def _evaluate(self, x, out, *args, **kwargs):
        (of1, of2, of3, of4), _, cv = evaluate(
            x,
            self.network,
            self.pv_profile,
            self.demand_profile,
            self.cost_profile,
        )
        F_raw = np.array([of1 + cv, of2, of3, of4])
        out["F"] = (F_raw - self._ideal) / self._scale

    def to_raw(self, F_norm):
        """Convierte frente normalizado de vuelta a unidades físicas [USD, kWh, kg, USD]."""
        return F_norm * self._scale + self._ideal
