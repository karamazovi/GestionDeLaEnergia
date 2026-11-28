"""
mopso.py — Multi-Objective PSO (Coello Coello et al., 2004)
para pymoo 0.6.x como subclase de Algorithm.

Referencia: Coello C.A.C., Pulido G.T., Lechuga M.S. (2004).
            "Handling Multiple Objectives with Particle Swarm Optimization".
            IEEE TEC, 8(3), 256–279.

Características implementadas:
  - Archivo externo de no-dominadas con tamaño fijo (crowding distance)
  - Selección de líder por ruleta sobre densidad del archivo
  - Inercia decreciente linealmente: w_init → w_final
  - Límite de velocidad: v_max = 0.2 * (xu - xl)
  - Mutación gaussiana por elemento (probabilidad = mutation_prob)
  - pbest actualizado por dominancia

ponytail: implementación standalone (no usa las clases Mating/Crossover de pymoo
          porque PSO no es crossover). Se adapta a pymoo pegando los hooks mínimos
          de Algorithm (_initialize_infill, _initialize_advance, _infill, _advance).
          Si pymoo 0.6 cambia la API interna de Algorithm, el fallo será obvio.
"""

import numpy as np
from pymoo.core.algorithm import Algorithm
from pymoo.core.population import Population
from pymoo.core.result     import Result
from pymoo.operators.sampling.rnd import FloatRandomSampling


# ─── Utilidades internas ──────────────────────────────────────────────────────

def _is_dominated(a, b):
    """True si b domina a (b ≤ a en todo, b < a en algo)."""
    return np.all(b <= a) and np.any(b < a)


def _non_dominated(F):
    """Filtra soluciones no dominadas de F (n×m). O(n²) — OK para n≤500."""
    n = len(F)
    dom = np.zeros(n, dtype=bool)
    for i in range(n):
        if dom[i]:
            continue
        for j in range(n):
            if i == j or dom[j]:
                continue
            if _is_dominated(F[i], F[j]):
                dom[i] = True
                break
    return np.where(~dom)[0]


def _crowding_distance(F):
    """Crowding distance en espacio objetivo (NSGA-II style)."""
    n, m = F.shape
    if n <= 2:
        return np.full(n, np.inf)
    cd = np.zeros(n)
    for k in range(m):
        idx = np.argsort(F[:, k])
        cd[idx[0]]  = np.inf
        cd[idx[-1]] = np.inf
        rng = F[idx[-1], k] - F[idx[0], k]
        if rng == 0:
            continue
        for i in range(1, n - 1):
            cd[idx[i]] += (F[idx[i+1], k] - F[idx[i-1], k]) / rng
    return cd


class _Archive:
    """Archivo de no-dominadas con capacidad máxima."""

    def __init__(self, max_size):
        self.max_size = max_size
        self._X = None   # (k, n_var)
        self._F = None   # (k, n_obj)

    def __len__(self):
        return 0 if self._F is None else len(self._F)

    def update(self, X_new, F_new):
        """Incorpora nuevas soluciones, elimina dominadas, recorta si lleno."""
        if self._F is None:
            combined_X = X_new
            combined_F = F_new
        else:
            combined_X = np.vstack([self._X, X_new])
            combined_F = np.vstack([self._F, F_new])

        nd_idx = _non_dominated(combined_F)
        self._X = combined_X[nd_idx]
        self._F = combined_F[nd_idx]

        if len(self._F) > self.max_size:
            self._trim()

    def _trim(self):
        """Elimina las soluciones más densas hasta llegar a max_size."""
        while len(self._F) > self.max_size:
            cd = _crowding_distance(self._F)
            worst = np.argmin(cd)
            self._X = np.delete(self._X, worst, axis=0)
            self._F = np.delete(self._F, worst, axis=0)

    def select_leader(self):
        """Selecciona un líder por ruleta inversa sobre crowding distance."""
        if len(self._F) == 0:
            return None
        cd = _crowding_distance(self._F)
        # Sustituir inf por un valor grande finito para la ruleta
        cd = np.where(np.isinf(cd), cd[~np.isinf(cd)].max() * 2 if np.any(~np.isinf(cd)) else 1.0, cd)
        s = cd.sum()
        # Archivo colapsado en puntos identicos: todas las cd valen 0 y la ruleta seria 0/0 -> eleccion uniforme.
        # (Anadido el 27-nov-2026 en T11; no cambia ninguna corrida previa, que habria fallado en este caso.)
        probs = cd / s if np.isfinite(s) and s > 0 else None
        return np.random.choice(len(self._F), p=probs)


# ─── Algoritmo principal ──────────────────────────────────────────────────────

class MOPSO_EMS(Algorithm):
    """
    Multi-Objective PSO (Coello 2004) para pymoo 0.6.x.

    Parámetros
    ----------
    pop_size      : int    tamaño del enjambre
    archive_size  : int    tamaño máximo del archivo externo
    w_init        : float  inercia inicial (0.9)
    w_final       : float  inercia final   (0.4)
    c1            : float  coeficiente cognitivo
    c2            : float  coeficiente social
    mutation_prob : float  probabilidad de mutación por dimensión
    """

    def __init__(self, pop_size=200, archive_size=200,
                 w_init=0.9, w_final=0.4,
                 c1=2.0, c2=2.0,
                 mutation_prob=None,
                 **kwargs):
        super().__init__(**kwargs)
        self.pop_size     = pop_size
        self.archive_size = archive_size
        self.w_init       = w_init
        self.w_final      = w_final
        self.c1           = c1
        self.c2           = c2
        self.mutation_prob = mutation_prob  # None → 1/n_var en setup

        # Estado interno
        self._vel     = None    # (pop, n_var) velocidades
        self._pbest_X = None    # (pop, n_var) mejor posición personal
        self._pbest_F = None    # (pop, n_obj)
        self._archive = None
        self._n_gen   = 0
        self._n_gen_total = None

    def _setup(self, problem, **kwargs):
        super()._setup(problem, **kwargs)
        if self.mutation_prob is None:
            self.mutation_prob = 1.0 / problem.n_var
        self._archive = _Archive(self.archive_size)
        self._v_max = 0.20 * (problem.xu - problem.xl)

    def _initialize_infill(self):
        return FloatRandomSampling().do(self.problem, self.pop_size)

    def _initialize_advance(self, infills=None, **kwargs):
        self.pop = infills
        X = infills.get("X")
        F = infills.get("F")

        self._vel     = np.zeros_like(X)
        self._pbest_X = X.copy()
        self._pbest_F = F.copy()
        self._archive.update(X, F)

    def _infill(self):
        prob    = self.problem
        X       = self.pop.get("X").copy()
        n, d    = X.shape

        # Inercia decreciente lineal
        t       = self.n_gen
        T       = self._n_gen_total if self._n_gen_total else 300
        w       = self.w_init - (self.w_init - self.w_final) * t / max(T, 1)

        X_new = np.empty_like(X)
        for i in range(n):
            # Seleccionar líder del archivo
            lid_idx = self._archive.select_leader()
            if lid_idx is None:
                leader = X[i]
            else:
                leader = self._archive._X[lid_idx]

            r1 = np.random.rand(d)
            r2 = np.random.rand(d)
            v_new = (w * self._vel[i]
                     + self.c1 * r1 * (self._pbest_X[i] - X[i])
                     + self.c2 * r2 * (leader - X[i]))

            # Clip velocidad
            v_new = np.clip(v_new, -self._v_max, self._v_max)
            self._vel[i] = v_new

            x_new = X[i] + v_new

            # Mutación gaussiana
            mask = np.random.rand(d) < self.mutation_prob
            if np.any(mask):
                sigma = 0.1 * (prob.xu - prob.xl)
                x_new[mask] += np.random.randn(mask.sum()) * sigma[mask]

            X_new[i] = np.clip(x_new, prob.xl, prob.xu)

        off = Population.new("X", X_new)
        return off

    def _advance(self, infills=None, **kwargs):
        X_new = infills.get("X")
        F_new = infills.get("F")

        # Actualizar pbest
        for i in range(len(X_new)):
            if _is_dominated(self._pbest_F[i], F_new[i]):
                self._pbest_X[i] = X_new[i].copy()
                self._pbest_F[i] = F_new[i].copy()
            elif not _is_dominated(F_new[i], self._pbest_F[i]):
                # No-dominancia mutua: actualizar con prob 0.5
                if np.random.rand() < 0.5:
                    self._pbest_X[i] = X_new[i].copy()
                    self._pbest_F[i] = F_new[i].copy()

        # Actualizar archivo externo
        self._archive.update(X_new, F_new)

        # self.pop = infills (evaluado por pymoo → FEAS correcto)
        self.pop = infills

    def _set_optimum(self):
        """Frente final = no-dominadas del enjambre actual (Population evaluado = FEAS correcto)."""
        F = self.pop.get("F")
        if F is None or len(F) == 0:
            self.opt = self.pop
            return
        nd_idx = _non_dominated(F)
        self.opt = self.pop[nd_idx]

    def _store_n_gen_total(self, n_gen_total):
        """Hook opcional para que run_single pase el total de generaciones."""
        self._n_gen_total = n_gen_total
