"""T08 paso 1: descarga NASA POWER horario (2015-2024) para Medellin y Capurgana.

API: https://power.larc.nasa.gov/api/temporal/hourly/point
Parametros: community=RE, parameters=ALLSKY_SFC_SW_DWN,T2M, format=JSON,
time-standard=LST (hora solar local de la longitud del sitio).
Se pide un ano por llamada (el rango horario esta limitado).

Zona horaria: LST de POWER es la hora solar media del sitio (lon/15), NO la hora
civil de Colombia (UTC-5). Para respetar el pedido (hora local colombiana) se
descarga en UTC (time-standard=UTC) y se desplaza -5 h. Colombia no tiene
horario de verano. Por eso timestamp_local = UTC - 5 h.

Salida: data/nasa_power/<sitio>_2015_2024.csv con timestamp_local, G_wm2, T2M_C.
Los faltantes (-999) se guardan como NaN.

Uso (desde la raiz): python python/nasa_power.py
"""
import os
import sys
import time

import pandas as pd
import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(ROOT, "data", "nasa_power")
URL = "https://power.larc.nasa.gov/api/temporal/hourly/point"
SITIOS = {
    "medellin": (6.2442, -75.5812),
    "capurgana": (8.6339, -77.3500),
}
ANIOS = range(2015, 2025)
UTC_OFFSET_H = -5


def pedir(lat, lon, anio, reintentos=5):
    params = {
        "community": "RE",
        "parameters": "ALLSKY_SFC_SW_DWN,T2M",
        "latitude": lat,
        "longitude": lon,
        "start": f"{anio}0101",
        "end": f"{anio}1231",
        "format": "JSON",
        "time-standard": "UTC",
    }
    err = None
    for i in range(reintentos):
        try:
            r = requests.get(URL, params=params, timeout=120,
                             headers={"User-Agent": "python-requests-client"})
            if r.status_code == 200:
                return r.json()["properties"]["parameter"]
            err = f"HTTP {r.status_code}: {r.text[:200]}"
        except (requests.RequestException, KeyError, ValueError) as e:
            err = repr(e)
        espera = 5 * 2 ** i
        print(f"  reintento {i + 1}/{reintentos} en {espera}s ({err})", flush=True)
        time.sleep(espera)
    raise RuntimeError(f"fallo {lat},{lon},{anio}: {err}")


def descargar(nombre):
    lat, lon = SITIOS[nombre]
    partes = []
    for a in ANIOS:
        par = pedir(lat, lon, a)
        g, t = par["ALLSKY_SFC_SW_DWN"], par["T2M"]
        df = pd.DataFrame({"G_wm2": pd.Series(g), "T2M_C": pd.Series(t)})
        df.index = pd.to_datetime(df.index, format="%Y%m%d%H")
        partes.append(df)
        print(f"{nombre} {a}: {len(df)} filas", flush=True)
    df = pd.concat(partes).sort_index()
    df = df.replace(-999, float("nan")).replace(-999.0, float("nan"))
    df.index = df.index + pd.Timedelta(hours=UTC_OFFSET_H)
    df.index.name = "timestamp_local"
    os.makedirs(OUT_DIR, exist_ok=True)
    ruta = os.path.join(OUT_DIR, f"{nombre}_2015_2024.csv")
    df.to_csv(ruta)
    print(f"{nombre}: {len(df)} filas, NaN G={df.G_wm2.isna().sum()}, "
          f"NaN T2M={df.T2M_C.isna().sum()} -> {ruta}", flush=True)


if __name__ == "__main__":
    for s in (sys.argv[1:] or SITIOS):
        descargar(s)
