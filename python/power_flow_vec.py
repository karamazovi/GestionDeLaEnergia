"""
power_flow_vec.py — Barrido hacia atrás/adelante (flujo DC radial) vectorizado sobre lotes (T11/E9).

Mismo algoritmo que ems_phd/power_flow.run (DFS con hijos ordenados, tol=1e-6, max_iter=100), pero
con M flujos independientes a la vez. Cada fila se congela en la MISMA iteración en que convergería el
escalar (las filas convergidas salen del lote de trabajo), así que los resultados coinciden con
power_flow.run salvo redondeo (orden de suma de hijos).

Unidades: V [kV], P [kW], I [A], R [Ohm]. Las columnas de nodos siguen prep["nodes"] (orden DFS desde
el slack; el índice de un nodo es prep["pos"][nodo]); las columnas de ramas siguen network["branches"].
"""
import numpy as np

_CACHE = {}


def _dfs(node, children):
    order = [node]
    for ch in sorted(children.get(node, [])):
        order.extend(_dfs(ch, children))
    return order


def prepare(network):
    """Estructura precomputada de la red (cacheada por id(network))."""
    hit = _CACHE.get(id(network))
    if hit is not None and hit[0] is network:
        return hit[1]
    slack = network["slack_node"]
    br = network["branches"]
    children, parent = {}, {}
    for (i, j, _, _) in br:
        children.setdefault(i, []).append(j)
        parent[j] = i
    nodes = _dfs(slack, children)
    pos = {n: k for k, n in enumerate(nodes)}
    n = len(nodes)
    par = np.full(n, -1, dtype=int)
    R_node = np.zeros(n)
    imax_node = np.zeros(n)
    for (i, j, r, imax) in br:
        par[pos[j]] = pos[i]
        R_node[pos[j]] = r
        imax_node[pos[j]] = imax
    first_child = next(j for (i, j, _, _) in br if i == slack)
    prep = {
        "nodes": nodes, "pos": pos, "n_nodes": n, "slack": slack, "V0": float(network["V_slack_kv"]),
        "parent": par, "R_node": R_node, "I_max_node": imax_node,
        "br_child_pos": np.array([pos[j] for (_, j, _, _) in br], dtype=int),
        "R_br": np.array([r for (_, _, r, _) in br], dtype=float),
        "I_max_br": np.array([m for (_, _, _, m) in br], dtype=float),
        "first_child": first_child,
        # índice (en network["branches"]) de la rama (slack, primer hijo) que usa objectives para P_slack
        "slack_branch": next(k for k, (i, j, _, _) in enumerate(br) if i == slack and j == first_child),
    }
    _CACHE[id(network)] = (network, prep)
    return prep


def run_batch(prep, P_net, tol=1e-6, max_iter=100):
    """P_net (M, n_nodos) [kW] -> V (M, n_nodos) [kV], I (M, n_ramas) [A], P_loss (M,) [kW],
    n_iter (M,) int, converged (M,) bool."""
    P = np.asarray(P_net, dtype=float)
    M, n = P.shape
    par, R, V0 = prep["parent"], prep["R_node"], prep["V0"]
    V_out = np.full((n, M), V0)
    I_out = np.zeros((n, M))
    n_iter = np.zeros(M, dtype=int)
    conv = np.zeros(M, dtype=bool)

    act = np.arange(M)
    Pw = np.ascontiguousarray(P.T)
    Vw = np.full((n, M), V0)
    Iw = np.zeros((n, M))
    for it in range(max_iter):
        Vold = Vw.copy()
        Iw = -Pw / Vw
        Ich = np.zeros_like(Iw)
        for k in range(n - 1, 0, -1):             # barrido hacia atrás (hojas -> raíz)
            Iw[k] += Ich[k]
            Ich[par[k]] += Iw[k]
        Vw[0] = V0
        for k in range(1, n):                     # barrido hacia adelante (raíz -> hojas)
            Vw[k] = Vw[par[k]] - R[k] * Iw[k] / 1000.0
        done = np.abs(Vw[1:] - Vold[1:]).max(axis=0) < tol
        if done.any():
            idx = act[done]
            V_out[:, idx] = Vw[:, done]
            I_out[:, idx] = Iw[:, done]
            n_iter[idx] = it + 1
            conv[idx] = True
            keep = ~done
            act, Vw, Pw, Iw = act[keep], Vw[:, keep], Pw[:, keep], Iw[:, keep]
            if act.size == 0:
                break
    if act.size:                                  # no convergieron
        V_out[:, act] = Vw
        I_out[:, act] = Iw
        n_iter[act] = max_iter

    I_br = I_out[prep["br_child_pos"]].T
    P_loss = (prep["R_br"][None, :] * I_br ** 2 / 1000.0).sum(axis=1)
    return V_out.T.copy(), np.ascontiguousarray(I_br), P_loss, n_iter, conv
