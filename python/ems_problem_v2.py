"""ems_problem_v2.py — Problema pymoo del EMS con el modelo v2 (T02/E1)."""
import numpy as np
from pymoo.core.problem import ElementwiseProblem, Problem

from objectives_v2 import evaluate
from objectives_v2_vec import evaluate_batch


class EMSProblemV2(ElementwiseProblem):
    """72 variables (±P_rated), 4 objetivos normalizados y 2 restricciones si cfg.constraints == 'explicit'."""

    def __init__(self, network, pv, demand, cost, cfg, ideal, scale):
        p = [pr for (_, _, pr, _, _) in network["batteries"]]
        xu = np.repeat(p, 24).astype(float)
        super().__init__(n_var=xu.size, n_obj=4,
                         n_ieq_constr=2 if cfg.constraints == "explicit" else 0,
                         xl=-xu, xu=xu)
        self.network, self.pv, self.demand, self.cost = network, pv, demand, cost
        self.cfg = cfg
        self.ideal = np.asarray(ideal, dtype=float)
        self.scale = np.asarray(scale, dtype=float)

    def _evaluate(self, x, out, *args, **kwargs):
        r = evaluate(x, self.network, self.pv, self.demand, self.cost, self.cfg)
        out["F"] = (r["F"] - self.ideal) / self.scale
        if self.n_ieq_constr == 2:
            out["G"] = r["G"]

    def to_raw(self, F_norm):
        """Convierte F normalizado a unidades físicas [USD, kWh, kgCO2, USD]."""
        return F_norm * self.scale + self.ideal


class EMSProblemV2Batch(Problem):
    """Igual que EMSProblemV2 (misma firma y semántica) pero evalúa todo el lote con una sola
    llamada a objectives_v2_vec.evaluate_batch (T11b)."""

    def __init__(self, network, pv, demand, cost, cfg, ideal, scale):
        p = [pr for (_, _, pr, _, _) in network["batteries"]]
        xu = np.repeat(p, 24).astype(float)
        super().__init__(n_var=xu.size, n_obj=4,
                         n_ieq_constr=2 if cfg.constraints == "explicit" else 0,
                         xl=-xu, xu=xu)
        self.network, self.pv, self.demand, self.cost = network, pv, demand, cost
        self.cfg = cfg
        self.ideal = np.asarray(ideal, dtype=float)
        self.scale = np.asarray(scale, dtype=float)

    def _evaluate(self, X, out, *args, **kwargs):
        r = evaluate_batch(X, self.network, self.pv, self.demand, self.cost, self.cfg)
        out["F"] = (r["F"] - self.ideal) / self.scale
        if self.n_ieq_constr == 2:
            out["G"] = r["G"]

    to_raw = EMSProblemV2.to_raw
