# Backward-forward sweep for radial DC power flow
# Implements successive approximations as in DOI 10.1016/j.est.2024.112708, Eq. 21
# Units: V [kV], P [kW], I [A], R [Ω]

from collections import defaultdict


def _build_tree(branches, slack):
    children = defaultdict(list)
    parent = {}
    R = {}
    I_max = {}
    for (i, j, r, imax) in branches:
        children[i].append(j)
        parent[j] = i
        R[(i, j)] = r
        I_max[(i, j)] = imax
    return dict(children), parent, R, I_max


def _dfs(node, children):
    order = [node]
    for ch in sorted(children.get(node, [])):
        order.extend(_dfs(ch, children))
    return order


def run(network, P_net_kw, tol=1e-6, max_iter=100):
    """
    Backward-forward sweep for radial DC power flow.

    Parameters
    ----------
    network : dict  (from networks/medellin.py or capurgana.py)
    P_net_kw : dict {node: float}
        Net power injection per node [kW]. Positive = generation, negative = load.
        Node 1 (slack) is omitted — voltage there is fixed.

    Returns
    -------
    V_kv : dict {node: float}   bus voltages [kV]
    I_br : dict {(i,j): float}  branch currents [A], positive = i→j
    P_loss_kw : float           total ohmic losses [kW]
    n_iter : int                iterations to convergence
    converged : bool
    """
    slack = network["slack_node"]
    V0 = network["V_slack_kv"]

    children, parent, R_br, I_max_br = _build_tree(network["branches"], slack)
    traversal = _dfs(slack, children)

    all_nodes = set(traversal)
    V = {n: V0 for n in all_nodes}
    I_br = {}
    converged = False

    for it in range(max_iter):
        V_old = V.copy()

        # Backward sweep (leaves → root): compute branch currents
        I_br = {}
        for node in reversed(traversal):
            if node == slack:
                continue
            p = parent[node]
            # Current from parent to this node: positive = net load
            I_net = -P_net_kw.get(node, 0.0) / V[node]  # [kW] / [kV] = [A]
            I_children = sum(I_br.get((node, ch), 0.0) for ch in children.get(node, []))
            I_br[(p, node)] = I_net + I_children

        # Forward sweep (root → leaves): update voltages
        V[slack] = V0
        for node in traversal[1:]:
            p = parent[node]
            dV = R_br[(p, node)] * I_br[(p, node)] / 1000.0  # Ω·A = V → /1000 = kV
            V[node] = V[p] - dV

        max_dV = max(abs(V[n] - V_old[n]) for n in all_nodes if n != slack)
        if max_dV < tol:
            converged = True
            break

    P_loss_kw = sum(
        R_br[(i, j)] * I_br.get((i, j), 0.0) ** 2 / 1000.0
        for (i, j, _, __) in network["branches"]
    )

    return V, I_br, P_loss_kw, it + 1, converged


def check_constraints(network, V_kv, I_br):
    """
    Returns list of constraint violations as strings. Empty list = feasible.
    """
    V_base = network["V_base_kv"]
    V_min = network["V_min_pu"] * V_base
    V_max = network["V_max_pu"] * V_base
    violations = []

    for node, v in V_kv.items():
        if node == network["slack_node"]:
            continue
        if v < V_min or v > V_max:
            pu = v / V_base
            violations.append(f"Voltage node {node}: {pu:.4f} PU (limit [{network['V_min_pu']}, {network['V_max_pu']}])")

    I_max_dict = {(i, j): imax for (i, j, _, imax) in network["branches"]}
    for (i, j), I in I_br.items():
        if abs(I) > I_max_dict.get((i, j), float("inf")):
            violations.append(f"Current branch ({i},{j}): {abs(I):.1f} A > {I_max_dict[(i,j)]} A")

    return violations
