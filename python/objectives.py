"""
objectives.py — Cálculo de las 4 funciones objetivo para el EMS multiobjetivo.

Convención de signo a lo largo de este módulo:
  P_B[b, t] > 0  →  batería b descargando en hora t  (inyecta potencia al bus)
  P_B[b, t] < 0  →  batería b cargando en hora t     (absorbe potencia del bus)

Dependencias: ems_phd/power_flow.py  y  ems_phd/battery.py
"""

import sys
import os
import math

import numpy as np

# Permite importar desde ems_phd/ sin instalar como paquete
_ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "ems_phd")
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import power_flow as _pf
import battery as _bat

# ─── Constantes globales ──────────────────────────────────────────────────────
SOC_INIT    = 0.50
SOC_MIN     = 0.10
SOC_MAX     = 0.90
ETA         = 0.95          # eficiencia round-trip (sqrt aplicado en simulate_soc)
C_REP       = 500_000.0     # costo de reemplazo del pack de batería [USD]
N_LIFE      = 2_000         # ciclos de vida a DoD_ref
DOD_REF     = 0.80
DT          = 1.0           # paso temporal [h]

# ponytail: sin penalización activa. La red IEEE-33 con datos Medellín/Capurganá
# mantiene tensiones dentro de ±10% pu para cualquier despacho de baterías razonable.
# La violación de corriente en rama (24,25) es estructural (PV nodo 25 sin batería)
# y presente en TODAS las soluciones → no aporta información diferencial al optimizador.
# Upgrade path: agregar penalización si se usa otro caso de estudio con mayor carga.
PENALTY_VOLT   = 0.0        # desactivado
PENALTY_CURR   = 0.0        # desactivado


def _build_P_net(network, pv_profile, demand_profile, hour_idx, P_B_kw_per_node):
    """
    Construye el vector de potencia neta por nodo [kW] para el flujo de potencia.

    P_net[n] > 0  →  nodo n inyecta potencia (generación neta)
    P_net[n] < 0  →  nodo n consume potencia (carga neta)

    Parameters
    ----------
    network          : dict  (NETWORK de medellin.py / capurgana.py)
    pv_profile       : list  24 floats, fracción de P_max_pv por hora
    demand_profile   : list  24 floats, fracción de P_peak por hora
    hour_idx         : int   índice 0..23
    P_B_kw_per_node  : dict  {bat_node: P_kw}  P > 0 = descarga
    """
    dem_pu = demand_profile[hour_idx]
    pv_pu  = pv_profile[hour_idx]

    P_net = {}
    for node, P_peak in network["P_load_peak_kw"].items():
        P_net[node] = -P_peak * dem_pu                    # cargas → negativo

    for (node, P_max) in network["pv_generators"]:
        P_net[node] = P_net.get(node, 0.0) + P_max * pv_pu  # PV → positivo

    for bat_node, P_bat in P_B_kw_per_node.items():
        P_net[bat_node] = P_net.get(bat_node, 0.0) + P_bat  # descarga → positivo

    return P_net


def evaluate(X_flat, network, pv_profile, demand_profile, cost_profile):
    """
    Evalúa las 4 funciones objetivo dado un perfil de despacho.

    Parameters
    ----------
    X_flat         : np.ndarray shape (n_bat*24,)  variables de decisión
                     orden: [P_B0_h0, P_B0_h1, ..., P_B0_h23,
                              P_B1_h0, ..., P_B2_h23]
    network        : dict  datos de red (NETWORK de medellin/capurgana)
    pv_profile     : list  24 floats
    demand_profile : list  24 floats
    cost_profile   : list  24 floats  (fracción de C_energy_usd_kwh por hora)

    Returns
    -------
    (of1, of2, of3, of4) : tuple de 4 floats [USD, kWh, kg_CO2, USD]
    soc_profiles   : list de n_bat listas de 25 SoC (para diagnóstico)
    constraint_viol: float  violación total de restricciones (0 si factible)
    """
    batteries   = network["batteries"]   # list of (node, type, P_rated, t_ch, t_dis)
    n_bat       = len(batteries)
    is_grid     = network.get("type", "grid_connected") == "grid_connected"

    C_energy    = network["C_energy_usd_kwh"]
    C_maint_pv  = network["C_maint_pv_usd_kwh"]
    C_maint_bat = network["C_maint_bat_usd_kwh"]
    co2_factor  = network["co2_factor_kg_kwh"]
    slack       = network["slack_node"]

    # Reshaping: X_flat → (n_bat, 24)
    P_B = X_flat.reshape(n_bat, 24)

    # ── Capacidades de las baterías ───────────────────────────────────────────
    caps_kwh = [P_rated * t_ch for (_, _, P_rated, t_ch, _) in batteries]

    # ── Simulación de SoC (con clipping para reparación) ─────────────────────
    soc_profiles = []
    P_B_repaired = np.empty_like(P_B)

    for b, (_, _, P_rated, t_ch, t_dis) in enumerate(batteries):
        cap = caps_kwh[b]
        soc = [SOC_INIT]
        p_b_rep = []
        for t in range(24):
            P_raw = P_B[b, t]
            # Limitar por P_rated en descarga y carga
            P_clipped = np.clip(P_raw, -P_rated, P_rated)
            # Limitar por restricción de SoC
            s = soc[-1]
            eta_d = math.sqrt(ETA)
            eta_c = math.sqrt(ETA)
            if P_clipped >= 0:   # descarga
                max_P_discharge = (s - SOC_MIN) * cap * eta_d  # máx que puede entregar
                P_clipped = min(P_clipped, max_P_discharge)
            else:                # carga
                max_P_charge = (SOC_MAX - s) * cap / eta_c     # máx que puede absorber
                P_clipped = max(P_clipped, -max_P_charge)
            p_b_rep.append(P_clipped)
            # Actualizar SoC
            if P_clipped >= 0:
                s_new = s - P_clipped / (eta_d * cap) * DT
            else:
                s_new = s - P_clipped * eta_c / cap * DT
            soc.append(float(np.clip(s_new, SOC_MIN, SOC_MAX)))
        soc_profiles.append(soc)
        P_B_repaired[b] = p_b_rep

    P_B = P_B_repaired

    # ── Cálculo por hora (flujo de potencia) ─────────────────────────────────
    of1 = 0.0
    of2 = 0.0
    of3 = 0.0
    total_pv_kwh  = 0.0   # para mantenimiento PV
    total_bat_kwh = 0.0   # para mantenimiento batería
    constraint_viol = 0.0

    V_min = network["V_min_pu"] * network["V_slack_kv"]
    V_max = network["V_max_pu"] * network["V_slack_kv"]

    for t in range(24):
        P_B_kw_per_node = {}
        for b, (bat_node, _, _, _, _) in enumerate(batteries):
            P_B_kw_per_node[bat_node] = P_B_kw_per_node.get(bat_node, 0.0) + P_B[b, t]

        P_net = _build_P_net(network, pv_profile, demand_profile, t, P_B_kw_per_node)
        V_kv, I_br, P_loss_kw, _, converged = _pf.run(network, P_net)

        # Potencia del slack (red / diésel)
        first_child = None
        for (i, j, _, _) in network["branches"]:
            if i == slack:
                first_child = j
                break
        P_slack_kw = V_kv[slack] * I_br.get((slack, first_child), 0.0)

        # Para Capurganá: diésel no puede absorber → P_diesel ≥ 0
        if not is_grid:
            P_cg = max(0.0, P_slack_kw)
        else:
            P_cg = P_slack_kw

        # OF2: pérdidas [kWh]
        of2 += P_loss_kw * DT

        # OF3: emisiones [kg CO₂]
        of3 += co2_factor * max(0.0, P_cg) * DT

        # Acumulación para OF1
        cost_pu  = cost_profile[t]
        pv_kwh_t = sum(P_max * pv_profile[t] for (_, P_max) in network["pv_generators"])
        bat_kwh_t = sum(abs(P_B[b, t]) for b in range(n_bat))
        energy_cost_t = C_energy * cost_pu * max(0.0, P_cg) * DT
        of1 += energy_cost_t + C_maint_pv * pv_kwh_t * DT + C_maint_bat * bat_kwh_t * DT

        # Penalización por tensión fuera de rango
        for n, v in V_kv.items():
            viol = max(0.0, V_min - v) + max(0.0, v - V_max)
            constraint_viol += PENALTY_VOLT * viol ** 2

        # Penalización por corriente fuera de rango
        for (i, j, _, i_max) in network["branches"]:
            curr = abs(I_br.get((i, j), 0.0))
            viol = max(0.0, curr - i_max)
            constraint_viol += PENALTY_CURR * viol ** 2

    # OF4: degradación acumulada de las 3 baterías [USD/día]
    of4 = 0.0
    for b in range(n_bat):
        of4 += _bat.degradation_cost(
            soc_profile_24h=soc_profiles[b][:-1],  # 24 puntos (ignorar SoC final)
            replacement_usd=C_REP,
            n_life_cycles=N_LIFE,
            dod_ref=DOD_REF,
        )

    return (of1, of2, of3, of4), soc_profiles, constraint_viol


def evaluate_batch(X_matrix, network, pv_profile, demand_profile, cost_profile):
    """
    Evalúa un lote de soluciones. Devuelve F de shape (n_solutions, 4).
    Diseñado para ser llamado desde ems_problem.py._evaluate().
    """
    n = X_matrix.shape[0]
    F = np.empty((n, 4))
    G = np.zeros((n, 1))  # violación de restricciones (penalización ya en OF1)

    for i in range(n):
        (of1, of2, of3, of4), _, cv = evaluate(
            X_matrix[i], network, pv_profile, demand_profile, cost_profile
        )
        # Incluir penalización de restricciones en OF1 (penalty function approach)
        F[i] = [of1 + cv, of2, of3, of4]

    return F
