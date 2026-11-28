"""
objectives_v2_vec.py — evaluate_batch: objectives_v2.evaluate para n soluciones a la vez (T11/E9).

Misma semántica que objectives_v2.evaluate (reparación, OF1-OF4, G, n_viol); lo único que cambia es que
los n*24 flujos de potencia se resuelven en una sola llamada a power_flow_vec.run_batch.
La reparación del SoC y el rainflow (OF4) siguen siendo por solución y batería (se importan de v2).
"""
import numpy as np

import objectives_v2 as _v2
import power_flow_vec as _pfv

DT = _v2.DT


def evaluate_batch(X, network, pv, demand, cost, cfg):
    """X (n, n_bat*24) -> dict F (n,4), G (n,2), soc (n,n_bat,25), P (n,n_bat,24), n_viol (n,)."""
    X = np.atleast_2d(np.asarray(X, dtype=float))
    n = X.shape[0]
    bats = network["batteries"]
    n_bat = len(bats)
    is_grid = network.get("type", "grid_connected") == "grid_connected"
    prep = _pfv.prepare(network)
    pos, nn = prep["pos"], prep["n_nodes"]
    slack = network["slack_node"]
    pv_a, dem_a, cost_a = (np.asarray(v, dtype=float) for v in (pv, demand, cost))

    # --- reparación por solución y batería (idéntica a v2) ---
    Xr = X.reshape(n, n_bat, 24)
    P_rep = np.empty((n, n_bat, 24))
    soc = np.empty((n, n_bat, 25))
    caps = [p_rated * t_ch for (_, _, p_rated, t_ch, _) in bats]
    for i in range(n):
        for b, (_, _, p_rated, _, _) in enumerate(bats):
            P_rep[i, b], soc[i, b] = _v2._repair_battery(Xr[i, b], p_rated, caps[b], cfg)

    # --- P_net de las n*24 situaciones (misma lógica que objectives._build_P_net) ---
    base = np.zeros((24, nn))
    for node, P_peak in network["P_load_peak_kw"].items():
        base[:, pos[node]] = -P_peak * dem_a
    for node, P_max in network["pv_generators"]:
        base[:, pos[node]] += P_max * pv_a
    P_net = np.broadcast_to(base, (n, 24, nn)).copy()
    per_node = {}
    for b, (node, *_r) in enumerate(bats):
        per_node[node] = per_node.get(node, 0.0) + P_rep[:, b, :]
    for node, Pn in per_node.items():
        P_net[:, :, pos[node]] += Pn

    V, I, P_loss, _, _ = _pfv.run_batch(prep, P_net.reshape(n * 24, nn))
    V = V.reshape(n, 24, nn)
    I = I.reshape(n, 24, -1)
    P_loss = P_loss.reshape(n, 24)

    # --- objetivos ---
    P_slack = V[:, :, pos[slack]] * I[:, :, prep["slack_branch"]]
    P_cg = P_slack if is_grid else np.maximum(0.0, P_slack)
    P_pos = np.maximum(0.0, P_cg)
    pv_kwh = np.array([sum(Pm * pv_a[t] for (_, Pm) in network["pv_generators"]) for t in range(24)])
    bat_kwh = np.abs(P_rep).sum(axis=1)                      # (n, 24)
    cbm = network["C_maint_bat_usd_kwh"] if cfg.bat_maintenance else 0.0
    of1 = (network["C_energy_usd_kwh"] * cost_a * P_pos * DT
           + network["C_maint_pv_usd_kwh"] * pv_kwh * DT + cbm * bat_kwh * DT).sum(axis=1)
    of2 = (P_loss * DT).sum(axis=1)
    of3 = (network["co2_factor_kg_kwh"] * P_pos * DT).sum(axis=1)

    # --- violaciones (estrictas: > límite; el slack no cuenta en tensión) ---
    if cfg.current_limit == "base_case":
        lims = np.array([[lim[(i, j)] for (i, j, _, _) in network["branches"]]
                         for lim in _v2.base_case_limits(network, pv, demand)])      # (24, nb)
    elif cfg.current_limit == "strict":
        lims = np.broadcast_to(prep["I_max_br"], (24, len(network["branches"])))
    else:
        raise ValueError(f"current_limit desconocido: {cfg.current_limit}")
    imax_sum = prep["I_max_br"].sum()
    a = np.abs(I)
    over = a > lims[None]
    exc = np.where(over, a - lims[None], 0.0).sum(axis=2)    # (n, 24)
    g0 = (exc / imax_sum).sum(axis=1)
    V_base = network["V_base_kv"]
    V_lo, V_hi = network["V_min_pu"] * V_base, network["V_max_pu"] * V_base
    Vn = V[:, :, [k for k in range(nn) if k != pos[slack]]]
    vviol = (Vn < V_lo) | (Vn > V_hi)
    g1 = ((np.maximum(0.0, V_lo - Vn) + np.maximum(0.0, Vn - V_hi)) / V_base).sum(axis=(1, 2))
    n_viol = over.sum(axis=(1, 2)) + vviol.sum(axis=(1, 2))

    of4 = np.array([sum(_v2._deg_parts(soc[i, b], caps[b], cfg)[0] for b in range(n_bat)) for i in range(n)])
    G = np.stack([g0, g1], axis=1) if cfg.constraints == "explicit" else np.zeros((n, 2))
    return {"F": np.stack([of1, of2, of3, of4], axis=1), "G": G, "soc": soc, "P": P_rep,
            "n_viol": n_viol.astype(int)}
