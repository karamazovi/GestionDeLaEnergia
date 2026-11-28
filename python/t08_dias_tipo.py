"""T08 (E6) pasos 2-3: perfiles PV diarios y dias tipo por k-medoids.

Perfil PV horario en p.u. de la potencia nominal STC:
    T_cel = T2M + (NOCT - 20)/800 * G          (NOCT = 45 C)
    pv    = (G/1000) * [1 - 0.004 * (T_cel - 25)],  recortado a [0, 1]
Supuestos: NOCT 45 C, coeficiente -0.4 %/C, sin perdidas de inversor ni de
suciedad, G = ALLSKY_SFC_SW_DWN (W/m2, plano horizontal, sin inclinacion).

Demanda y precio: se usan los perfiles base de networks_v2, iguales para todos
los dias (supuesto: la variabilidad entre dias viene solo del recurso solar; no
hay datos medidos de demanda).

Dias: solo dias completos de 24 h (hora local = UTC-5) sin NaN.
k-medoids (KMedoids, euclidean, pam, init k-medoids++, random_state=0) sobre los
vectores PV de 24 h; k en 8..12 por maxima silueta.

Salidas en results_v2/E6/: dias_tipo_, silueta_, resumen_, dias_entrenamiento_<sitio>.csv
Uso (desde la raiz): python python/t08_dias_tipo.py
"""
import os
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import silhouette_score
from sklearn_extra.cluster import KMedoids

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "python"))
DATA = os.path.join(ROOT, "data", "nasa_power")
OUT = os.path.join(ROOT, "results_v2", "E6")
SITIOS = ["medellin", "capurgana"]
KS = range(8, 13)
NOCT, GAMMA = 45.0, -0.004
HCOLS = [f"pv_h{h:02d}" for h in range(24)]


def pv_pu(G, T2M):
    tcel = T2M + (NOCT - 20.0) / 800.0 * G
    return np.clip(G / 1000.0 * (1.0 + GAMMA * (tcel - 25.0)), 0.0, 1.0)


def perfil_actual(sitio):
    if sitio == "medellin":
        from networks_v2.medellin import PV_PROFILE_PU
    else:
        from networks_v2.capurgana import PV_PROFILE_PU
    return np.array(PV_PROFILE_PU, float)


def matriz_dias(sitio):
    """(fechas, matriz Nx24, n_descartados_nan, n_parciales)."""
    ruta = os.path.join(DATA, f"{sitio}_2015_2024.csv")
    df = pd.read_csv(ruta, parse_dates=["timestamp_local"]).set_index("timestamp_local")
    df["pv"] = pv_pu(df.G_wm2, df.T2M_C)  # NaN se propaga
    df["fecha"] = df.index.date
    df["h"] = df.index.hour
    n_parc = 0
    filas, fechas, n_nan = [], [], 0
    for f, g in df.groupby("fecha"):
        if len(g) != 24:
            n_parc += 1
            continue
        if g.pv.isna().any():
            n_nan += 1
            continue
        filas.append(g.sort_values("h").pv.values)
        fechas.append(pd.Timestamp(f))
    return np.array(fechas), np.array(filas), n_nan, n_parc


def correr(sitio):
    fechas, X, n_nan, n_parc = matriz_dias(sitio)
    print(f"{sitio}: {len(X)} dias completos; descartados NaN={n_nan}; parciales={n_parc}")
    sil, modelos = {}, {}
    for k in KS:
        km = KMedoids(n_clusters=k, metric="euclidean", method="pam",
                      init="k-medoids++", random_state=0).fit(X)
        sil[k] = silhouette_score(X, km.labels_)
        modelos[k] = km
    kb = max(sil, key=sil.get)
    km = modelos[kb]
    print(f"{sitio}: silueta {({k: round(v, 4) for k, v in sil.items()})} -> k={kb}")

    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame({"k": list(sil), "silueta": list(sil.values())}).to_csv(
        os.path.join(OUT, f"silueta_{sitio}.csv"), index=False)

    n = np.bincount(km.labels_, minlength=kb)
    rows = []
    for c in range(kb):
        i = km.medoid_indices_[c]
        row = {"fecha_medoide": fechas[i].date().isoformat(), "peso": n[c] / len(X),
               "n_dias": int(n[c]), "energia_pv_pu_h": float(X[i].sum())}
        row.update({h: float(v) for h, v in zip(HCOLS, X[i])})
        rows.append(row)
    dt = pd.DataFrame(rows).sort_values("peso", ascending=False).reset_index(drop=True)
    dt.to_csv(os.path.join(OUT, f"dias_tipo_{sitio}.csv"), index=False)
    print(dt[["fecha_medoide", "peso", "n_dias", "energia_pv_pu_h"]].to_string())

    e = X.sum(axis=1)
    act = perfil_actual(sitio)
    res = pd.DataFrame([{
        "n_dias": len(X), "k": kb,
        "E_media_pu_h": e.mean(), "E_p10_pu_h": np.percentile(e, 10),
        "E_p50_pu_h": np.percentile(e, 50), "E_p90_pu_h": np.percentile(e, 90),
        "E_perfil_actual_pu_h": act.sum(),
        "razon_media_NASA_sobre_actual": e.mean() / act.sum(),
        "E_media_ponderada_dias_tipo": float((dt.peso * dt.energia_pv_pu_h).sum()),
    }])
    res.to_csv(os.path.join(OUT, f"resumen_{sitio}.csv"), index=False)
    print(res.T.to_string())

    # Entrenamiento T06: medoides de los 3 clusters de mayor peso; el dia de prueba
    # es el perfil base (no es un dia real), asi que no puede coincidir.
    dt.head(3)[["fecha_medoide", "peso", "n_dias", "energia_pv_pu_h"] + HCOLS].to_csv(
        os.path.join(OUT, f"dias_entrenamiento_{sitio}.csv"), index=False)
    print("entrenamiento:", list(dt.head(3).fecha_medoide))


if __name__ == "__main__":
    for s in (sys.argv[1:] or SITIOS):
        correr(s)
