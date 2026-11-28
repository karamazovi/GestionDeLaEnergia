"""
objectives_v2.py — Modelo v2 de las 4 funciones objetivo (T02/E1).

Convención: P_B > 0 descarga, P_B < 0 carga. Δt = 1 h. Unidades: kV, kW, A, kWh.
Cambios frente a v1 (controlados por ModelConfig): SoC terminal cíclico por reparación
hacia atrás, degradación Wöhler con costo proporcional a la capacidad, envejecimiento
calendario y restricciones explícitas de corriente y tensión.
"""
import math
import os
import sys
from dataclasses import dataclass

import numpy as np

_EMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ems_phd")
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_EMS, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import power_flow as _pf          # noqa: E402
import objectives as _v1          # noqa: E402  (se reutiliza _build_P_net)
import rainflow as _rf            # noqa: E402

DT = 1.0  # paso temporal [h]


@dataclass
class ModelConfig:
    soc_min: float = 0.20
    soc_max: float = 0.90
    soc_init: float = 0.50
    eta_rt: float = 0.95
    terminal: str = "cyclic"          # "cyclic" | "none"
    battery_model: str = "wohler"     # "wohler" | "linear"
    k_p: float = 1.5
    n_ref: float = 2000.0
    dod_ref: float = 0.80
    c_pack_usd_kwh: float | None = 200.0   # None => usar c_rep_fixed_usd
    c_rep_fixed_usd: float = 500_000.0     # solo para el modo legado
    calendar_years: float | None = 15.0    # None => sin envejecimiento calendario
    constraints: str = "explicit"     # "explicit" | "none"
    deg_use_final_point: bool = True  # v1 descartaba el último punto (soc[:-1]); v2 usa los 25
    bat_maintenance: bool = False     # True: OF1 incluye C_MB·|P_B| de la red (Montano 2024, Tabla 4: 0.2913 USD/kWh).
    # T03, decisión de Jose del 25-nov-2026: en v2 va en False porque el desgaste ya está en OF4
    # (Wöhler + calendario con c_pack); con 0.2913 sobre |P_B| usar baterías nunca bajaba OF1 (doble conteo).
    current_limit: str = "strict"     # "strict": I <= I_max en todo | "base_case": se excluyen de G las
    # ramas-hora que ya violan I_max con despacho cero (sobrecorrientes estructurales por exportación PV).
    # T01 y T03, decisiones de Jose del 25-nov-2026: en esas ramas-hora el despacho solo mueve |I| ±1.3 %
    # (efecto de la tensión), así que un límite exacto max(I_max, I_base) volvía infactible por una
    # diferencia mínima a la mitad de las soluciones. El resto de ramas-hora mantiene I_max estricto.


LEGACY = ModelConfig(soc_min=0.10, terminal="none", battery_model="linear",
                     c_pack_usd_kwh=None, calendar_years=None, constraints="none",
                     deg_use_final_point=False, bat_maintenance=True)


def _dsoc(P, eta, E):
    """Variación de SoC en una hora para la potencia P (kW)."""
    return -P / (eta * E) if P >= 0 else -P * eta / E


def _p_from_dsoc(d, eta, E, p_rated):
    """Inversa de _dsoc, recortada a ±P_rated."""
    P = -d * eta * E if d <= 0 else -d * E / eta
    return min(max(P, -p_rated), p_rated)


def _soc_path(P, eta, E, s0):
    """Trayectoria de SoC (25 puntos) sin recortes adicionales."""
    soc = np.empty(25)
    soc[0] = s0
    for t in range(24):
        soc[t + 1] = soc[t] + _dsoc(P[t], eta, E)
    return soc


def _soc_list(P, eta, E, s0):
    """Como _soc_path pero con listas de floats de Python (más rápido para 24 pasos)."""
    soc = [s0]
    for p in P:
        soc.append(soc[-1] + _dsoc(p, eta, E))
    return soc


def _repair_battery(p_raw, p_rated, E, cfg):
    """Reparación hacia adelante (idéntica a v1) y, si es cíclico, hacia atrás."""
    # T11b: escalares de Python (min/max, listas) en vez de np.clip y arreglos numpy; misma aritmética
    # de doble precisión, resultado idéntico bit a bit al de la versión con np.clip.
    eta = math.sqrt(cfg.eta_rt)
    P = [0.0] * 24
    s = cfg.soc_init
    for t, p in enumerate(np.asarray(p_raw, dtype=float).tolist()):
        p = min(max(p, -p_rated), p_rated)
        if p >= 0:
            p = min(p, (s - cfg.soc_min) * E * eta)
        else:
            p = max(p, -(cfg.soc_max - s) * E / eta)
        P[t] = p
        s = s + _dsoc(p, eta, E)
    soc = _soc_list(P, eta, E, cfg.soc_init)

    if cfg.terminal == "cyclic" and soc[24] < soc[0] - 1e-12:
        # ponytail: reparación hacia atrás codiciosa (de la hora 23 a la 0); no minimiza
        # la desviación respecto al despacho original. Mejora: proyección por LP/QP.
        d = soc[0] - soc[24]
        while d > 1e-9:
            d_prev = d
            for t in range(23, -1, -1):
                if d <= 1e-12:
                    break
                delta_t = _dsoc(P[t], eta, E)
                inc_pot = _dsoc(-p_rated, eta, E) - delta_t
                holgura = cfg.soc_max - max(soc[t + 1:])
                inc = min(d, inc_pot, max(holgura, 0.0))
                if inc <= 0:
                    continue
                P[t] = _p_from_dsoc(delta_t + inc, eta, E, p_rated)
                soc = _soc_list(P, eta, E, cfg.soc_init)
                d = soc[0] - soc[24]
            if d >= d_prev - 1e-15:   # sin progreso
                break
        if soc[24] < soc[0] - 1e-9:
            raise RuntimeError("Reparación cíclica no convergió (el despacho cero es factible: revisar).")
    return np.array(P), np.array(soc)


def degradation_cost(soc_profile, E_kwh, cfg):
    """Costo diario de degradación [USD] de una batería: rainflow + Wöhler (o lineal) + calendario."""
    return _deg_parts(soc_profile, E_kwh, cfg)[0]


def _deg_parts(soc_profile, E_kwh, cfg):
    """Devuelve (total, ciclado, calendario) en USD."""
    s =list(soc_profile) if cfg.deg_use_final_point else list(soc_profile)[:-1]
    cycles = list(_rf.count_cycles(s))
    if cfg.battery_model == "linear":
        k = 1.0
    elif cfg.battery_model == "wohler":
        k = cfg.k_p
    else:
        raise ValueError(f"battery_model desconocido: {cfg.battery_model}")
    if cycles and len(cycles[0]) == 5:
        pairs = [(c[0], c[2]) for c in cycles]
    else:
        pairs = cycles
    dano = sum(cnt * (rng / cfg.dod_ref) ** k / cfg.n_ref for rng, cnt in pairs)
    cal = 1.0 / (365.0 * cfg.calendar_years) if cfg.calendar_years is not None else 0.0
    C = cfg.c_pack_usd_kwh * E_kwh if cfg.c_pack_usd_kwh is not None else cfg.c_rep_fixed_usd
    return C * (dano + cal), C * dano, C * cal


_BASE_CACHE = {}


def base_case_limits(network, pv, demand):
    """Límite de corriente por hora y rama: I_max, o infinito si con despacho cero ya |I| > I_max
    (rama-hora estructural, excluida de G). Lista de 24 dicts."""
    # ponytail: caché por id(network) y perfiles; si se muta el dict de red en sitio, el caché queda viejo
    key = (id(network), tuple(pv), tuple(demand))
    if key not in _BASE_CACHE:
        lims = []
        for t in range(24):
            V, I, *_ = _pf.run(network, _v1._build_P_net(network, pv, demand, t, {}))
            lims.append({(i, j): (imax if abs(I.get((i, j), 0.0)) <= imax else float("inf"))
                         for (i, j, _, imax) in network["branches"]})
        _BASE_CACHE[key] = lims
    return _BASE_CACHE[key]


def evaluate(x, network, pv, demand, cost, cfg: ModelConfig) -> dict:
    """Evalúa F (4,), G (2,), soc (n_bat,25), P (n_bat,24) e info del despacho x."""
    bats = network["batteries"]
    n_bat = len(bats)
    is_grid = network.get("type", "grid_connected") == "grid_connected"
    slack = network["slack_node"]
    X = np.asarray(x, dtype=float).reshape(n_bat, 24)

    P_rep = np.empty((n_bat, 24))
    soc = np.empty((n_bat, 25))
    caps = []
    for b, (_, _, p_rated, t_ch, _) in enumerate(bats):
        E = p_rated * t_ch
        caps.append(E)
        P_rep[b], soc[b] = _repair_battery(X[b], p_rated, E, cfg)

    first_child = next(j for (i, j, _, _) in network["branches"] if i == slack)
    V_base = network["V_base_kv"]
    V_lo, V_hi = network["V_min_pu"] * V_base, network["V_max_pu"] * V_base
    imax_sum = sum(imax for (_, _, _, imax) in network["branches"])
    if cfg.current_limit == "base_case":
        lims = base_case_limits(network, pv, demand)
    elif cfg.current_limit == "strict":
        lims = [{(i, j): imax for (i, j, _, imax) in network["branches"]}] * 24
    else:
        raise ValueError(f"current_limit desconocido: {cfg.current_limit}")

    of1 = of2 = of3 = 0.0
    g0 = g1 = 0.0
    n_viol = 0
    for t in range(24):
        per_node = {}
        for b, (node, *_rest) in enumerate(bats):
            per_node[node] = per_node.get(node, 0.0) + P_rep[b, t]
        P_net = _v1._build_P_net(network, pv, demand, t, per_node)
        V_kv, I_br, P_loss, _, _ = _pf.run(network, P_net)

        P_slack = V_kv[slack] * I_br.get((slack, first_child), 0.0)
        P_cg = P_slack if is_grid else max(0.0, P_slack)
        of2 += P_loss * DT
        of3 += network["co2_factor_kg_kwh"] * max(0.0, P_cg) * DT
        pv_kwh = sum(Pm * pv[t] for (_, Pm) in network["pv_generators"])
        bat_kwh = float(np.abs(P_rep[:, t]).sum())
        of1 += (network["C_energy_usd_kwh"] * cost[t] * max(0.0, P_cg) * DT
                + network["C_maint_pv_usd_kwh"] * pv_kwh * DT
                + (network["C_maint_bat_usd_kwh"] if cfg.bat_maintenance else 0.0) * bat_kwh * DT)

        # violaciones (mismos criterios estrictos que power_flow.check_constraints)
        exc = 0.0
        for (i, j, _, _) in network["branches"]:
            imax = lims[t][(i, j)]
            a = abs(I_br.get((i, j), 0.0))
            if a > imax:
                exc += a - imax
                n_viol += 1
        g0 += exc / imax_sum
        for n, v in V_kv.items():
            if n == slack:
                continue
            if v < V_lo or v > V_hi:
                g1 += (max(0.0, V_lo - v) + max(0.0, v - V_hi)) / V_base
                n_viol += 1

    deg = [_deg_parts(soc[b], caps[b], cfg) for b in range(n_bat)]
    of4 = sum(d[0] for d in deg)
    G = np.array([g0, g1]) if cfg.constraints == "explicit" else np.zeros(2)
    return {
        "F": np.array([of1, of2, of3, of4]),
        "G": G,
        "soc": soc,
        "P": P_rep,
        "info": {"deg_cycle": [d[1] for d in deg], "deg_calendar": [d[2] for d in deg], "n_viol": n_viol},
    }
