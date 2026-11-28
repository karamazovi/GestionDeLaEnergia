"""T07 (E5): redundancia de objetivos. Correlaciones, PCA (Deb y Saxena), delta-error (Brockhoff y Zitzler)
y conservacion del HV 4D al reducir objetivos.  Uso: python python\\t07_redundancia.py --network all
"""
import argparse
import itertools
import glob
import os
import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
from pymoo.indicators.hv import HV

OBJ = ["OF1", "OF2", "OF3", "OF4"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results_v2")
G_TOL = 1e-9
VAR_UMBRAL = 0.954
MAX_N = 3000
HV_REF = 1.1


def nd(F):
    """Filas no dominadas (minimizacion)."""
    if len(F) == 0:
        return F
    return F[NonDominatedSorting().do(F, only_non_dominated_front=True)]


def cargar_conjuntos(red):
    ideal_nadir = pd.read_csv(os.path.join(RES, "norm", f"{red}_final.csv")).set_index("tipo")
    ideal = ideal_nadir.loc["ideal", OBJ].to_numpy(float)
    nadir = ideal_nadir.loc["nadir", OBJ].to_numpy(float)
    norm = lambda F: (F - ideal) / (nadir - ideal)
    exacto = pd.read_csv(os.path.join(RES, "E2", red, "exact_front.csv"))[OBJ].to_numpy(float)
    frentes, n_fact = [], 0
    for fp in sorted(glob.glob(os.path.join(RES, "E3", red, "*_F.csv"))):
        F = pd.read_csv(fp)[OBJ].to_numpy(float)
        G = pd.read_csv(fp[:-6] + "_G.csv").to_numpy(float)
        ok = (G <= G_TOL).all(axis=1)
        n_fact += int(ok.sum())
        if ok.any():
            frentes.append(nd(F[ok]))
    moea = nd(np.vstack(frentes))
    exacto = nd(exacto)
    pool = nd(np.vstack([exacto, moea]))
    info = {"n_factibles_moea": n_fact, "n_archivos": len(frentes)}
    return {"exacto": norm(exacto), "moea": norm(moea), "pool": norm(pool)}, info


def correlaciones(F, nombre):
    filas = []
    for i, j in itertools.combinations(range(4), 2):
        kt, kp = kendalltau(F[:, i], F[:, j])
        sr, sp = spearmanr(F[:, i], F[:, j])
        filas.append(dict(conjunto=nombre, obj_i=OBJ[i], obj_j=OBJ[j], kendall_tau=kt, kendall_p=kp,
                          spearman_rho=sr, spearman_p=sp, n=len(F)))
    return filas


def pca_seleccion(F, umbral=VAR_UMBRAL):
    """PCA sobre la matriz de correlacion. Devuelve (DataFrame, lista de objetivos seleccionados)."""
    C = np.corrcoef(F, rowvar=False)
    w, V = np.linalg.eigh(C)
    o = np.argsort(w)[::-1]
    w, V = np.clip(w[o], 0, None), V[:, o]
    var = w / w.sum()
    acum = np.cumsum(var)
    sel, filas = [], []
    k_stop = int(np.argmax(acum >= umbral - 1e-12))
    for k in range(len(w)):
        v = V[:, k]
        elegidos = []
        if k <= k_stop:
            if (v > 0).all() or (v < 0).all():
                elegidos = [int(np.argmax(np.abs(v)))]
            else:
                elegidos = [int(np.argmax(v)), int(np.argmin(v))]
            for e in elegidos:
                if e not in sel:
                    sel.append(e)
        filas.append(dict(componente=f"PC{k+1}", autovalor=w[k], var_explicada=var[k], var_acumulada=acum[k],
                          **{f"carga_{OBJ[i]}": v[i] for i in range(len(OBJ))},
                          elegidos_en_componente="+".join(OBJ[e] for e in elegidos), usada=k <= k_stop))
    seleccion = [OBJ[e] for e in sorted(sel)]
    filas.append(dict(componente="SELECCION", elegidos_en_componente="+".join(seleccion),
                      var_acumulada=acum[k_stop]))
    return pd.DataFrame(filas), seleccion


def delta_error(F, S):
    """delta(S) = max sobre pares x<=y en S de max_{i no en S}(f_i(x)-f_i(y)), acotado en 0."""
    resto = [i for i in range(F.shape[1]) if i not in S]
    if not resto:
        return 0.0
    FS, FR = F[:, S], F[:, resto]
    d = 0.0
    for a in range(len(F)):
        m = (FS[a] <= FS).all(axis=1)  # a <= b en S
        if m.any():
            d = max(d, float((FR[a] - FR[m]).max()))
    return max(d, 0.0)


def hv4(F):
    F = F[(F < HV_REF).all(axis=1)]
    return float(HV(ref_point=np.full(4, HV_REF))(F)) if len(F) else 0.0


def reduccion(F, semilla=0):
    n_pool = len(F)
    sub = "no"
    if n_pool > MAX_N:
        idx = np.random.default_rng(semilla).choice(n_pool, MAX_N, replace=False)
        F = F[idx]
        sub = f"{MAX_N} de {n_pool} (semilla {semilla})"
    hv_full = hv4(F)
    filas = []
    for k in (1, 2, 3):
        for S in itertools.combinations(range(4), k):
            Fs = F[NonDominatedSorting().do(F[:, list(S)], only_non_dominated_front=True)]
            filas.append(dict(S="+".join(OBJ[i] for i in S), k=k, delta_error=delta_error(F, list(S)),
                              hv4d_ratio=hv4(Fs) / hv_full if hv_full > 0 else np.nan,
                              n_nd_en_S=len(Fs), n_pool=n_pool, submuestra=sub))
    return pd.DataFrame(filas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--network", default="all")
    a = ap.parse_args()
    redes = ["medellin", "capurgana"] if a.network == "all" else [a.network]
    out = os.path.join(RES, "E5")
    os.makedirs(out, exist_ok=True)
    for red in redes:
        conj, info = cargar_conjuntos(red)
        print(red, {k: len(v) for k, v in conj.items()}, info)
        pd.DataFrame([r for k, F in conj.items() for r in correlaciones(F, k)]).to_csv(
            os.path.join(out, f"corr_{red}.csv"), index=False)
        pca, sel = pca_seleccion(conj["pool"])
        pca.to_csv(os.path.join(out, f"pca_{red}.csv"), index=False)
        print(" PCA:", sel)
        reduccion(conj["pool"]).to_csv(os.path.join(out, f"reduction_{red}.csv"), index=False)


if __name__ == "__main__":
    main()
