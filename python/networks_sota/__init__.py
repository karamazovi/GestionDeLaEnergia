"""
networks_sota — Red de 33 nodos CC de Cortés-Caicedo 2024 (doi 10.1016/j.est.2024.112550) y 2025
(doi 10.1016/j.est.2025.115430), Tabla 2 (2024, p.7) y Tabla 1 (2025, p.8), para T09/E8.
Perfiles: NO se heredan de networks_v2; vienen de results_v2/E8/perfiles_cc_digitalizados.csv.

Verificación contra networks_v2.medellin (hecha con `diferencias_vs_v2()`):
  R_ij: las 32 ramas coinciden (misma topología IEEE-33: 2-19, 3-23, 6-26).
  P_i: coinciden los 32 nodos.
  I_max (CC vs v2), únicas diferencias (verificado por diferencias_vs_v2()):
    1-2: 385 vs 320 | 2-3: 355 vs 280 | 3-4, 4-5, 5-6: 240 vs 195 | 6-7: 110 vs 95 |
    12-13: 55 vs 40 | 24-25: 40 vs 70 (CC más estricta) | 26-27: 110 vs 85 | 27-28: 110 vs 70.
"""
import importlib

# (node_i, node_j, R_ij [ohm], I_max [A]) — línea l = 1..32 en el orden de las tablas de CC
_FROM_TO = [(1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (7, 8), (8, 9), (9, 10), (10, 11), (11, 12),
            (12, 13), (13, 14), (14, 15), (15, 16), (16, 17), (17, 18), (2, 19), (19, 20), (20, 21),
            (21, 22), (3, 23), (23, 24), (24, 25), (6, 26), (26, 27), (27, 28), (28, 29), (29, 30),
            (30, 31), (31, 32), (32, 33)]
_R = [0.0922, 0.4930, 0.3660, 0.3811, 0.8190, 0.1872, 1.7114, 1.0300, 1.0400, 0.1966, 0.3744, 1.4680,
      0.5416, 0.5910, 0.7463, 1.2890, 0.7320, 0.1640, 1.5042, 0.4095, 0.7089, 0.4512, 0.8980, 0.8960,
      0.2030, 0.2842, 1.0590, 0.8042, 0.5075, 0.9744, 0.3105, 0.3410]
# P_i [kW] en el nodo receptor j (idéntica en 2024 y 2025)
_P = [100, 90, 120, 60, 60, 200, 200, 60, 60, 45, 60, 60, 120, 60, 60, 60, 90, 90, 90, 90, 90, 90, 420,
      420, 60, 60, 60, 120, 200, 150, 210, 60]
_IMAX = [385, 355, 240, 240, 240, 110, 85, 70, 70, 55, 55, 55, 40, 25, 20, 20, 20, 40, 25, 20, 20, 85,
         85, 40, 125, 110, 110, 110, 95, 55, 30, 20]

# Costos: Grisales-Noreña 2023 Tabla 5 (los que citan CC; ellos no los reportan)
COSTS = dict(C_energy_usd_kwh=0.1302, C_maint_pv_usd_kwh=0.0019, C_maint_bat_usd_kwh=0.2913,
             co2_factor_kg_kwh=0.1644)


def build_network(name, pv_generators, batteries):
    return {
        "name": name, "type": "grid_connected", "slack_node": 1,
        "V_slack_kv": 12.66, "V_base_kv": 12.66, "V_min_pu": 0.9, "V_max_pu": 1.1,
        "branches": [(i, j, r, im) for (i, j), r, im in zip(_FROM_TO, _R, _IMAX)],
        "P_load_peak_kw": {1: 0, **{j: p for (_, j), p in zip(_FROM_TO, _P)}},
        "pv_generators": pv_generators,
        "batteries": batteries,
        **COSTS,
    }


def diferencias_vs_v2():
    """Lista de diferencias R / P / I_max entre esta red y networks_v2.medellin (vacía = iguales)."""
    v2 = importlib.import_module("networks_v2.medellin").NETWORK
    nw = build_network("x", [], [])
    out = []
    for a, b in zip(nw["branches"], v2["branches"]):
        assert a[:2] == b[:2], (a, b)
        if abs(a[2] - b[2]) > 1e-12:
            out.append(("R", a[:2], a[2], b[2]))
        if a[3] != b[3]:
            out.append(("Imax", a[:2], a[3], b[3]))
    for n, p in nw["P_load_peak_kw"].items():
        if v2["P_load_peak_kw"][n] != p:
            out.append(("P", n, p, v2["P_load_peak_kw"][n]))
    return out
