"""
exact_front.py — T04 etapa A: modelo exacto (NLP) del despacho de baterías en Pyomo + IPOPT.

Física exacta del flujo radial DC (la misma del BFS de power_flow.py) escrita como ecuaciones:
  V[n,t]*(I[(p,n),t] - sum_k I[(n,k),t]) = -P_net[n,t]      (balance de corriente)
  V[n,t] = V[p,t] - R_pn*I[(p,n),t]/1000                    (caída de tensión)
Unidades: V kV, I A, P kW, R ohm, dt = 1 h. P_B > 0 descarga (Pdis), P_B < 0 carga (Pch).

Objetivos: f1 (costo), f2 (pérdidas), f3 (CO2) son EXACTOS. f4s es un SUSTITUTO CONVEXO de la
degradación: Miner lineal sobre la energía procesada (el modelo lineal de k_p = 1 aproximado por
la variación total de SoC) más el término de calendario, que es constante. Por eso el frente
obtenido con f4s se REEVALÚA después con objectives_v2.evaluate (rainflow + Wöhler, k_p = 1.5),
que es el que vive en el espacio de objetivos oficial (OF1..OF4).

ponytail: la complementariedad Pch*Pdis = 0 no se impone; se verifica a posteriori (max Pch*Pdis).
Es un NLP no convexo: IPOPT da un óptimo local. Mitigación (T04 etapa B): varios arranques.
"""
import argparse
import math
import os
import sys
import time

import numpy as np
import pandas as pd
import pyomo.environ as pyo

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import objectives_v2 as ov2          # noqa: E402  (ajusta sys.path hacia ems_phd)
import objectives as _v1             # noqa: E402
import power_flow as _pf             # noqa: E402

import logging
logging.getLogger('pyomo.core').setLevel(logging.ERROR)  # warm start fuera de cotas por ~1e-7: ruido

BIG = 1e12  # "infinito" de las epsilon


def _load_net(name):
    """'medellin' -> networks_v2.medellin; 'medellin@k' -> la misma red con el PV del dia tipo k de T08
    (results_v2/E6/dias_tipo_<red>.csv); demanda y costo, los base (supuesto de T08)."""
    import importlib
    if "#" in name:
        return scaled_net(*name.split("#"))
    if "@" not in name:
        return importlib.import_module(f"networks_v2.{name}")
    import types
    red, k = name.split("@")
    base = importlib.import_module(f"networks_v2.{red}")
    df = pd.read_csv(os.path.join(_ROOT, "results_v2", "E6", f"dias_tipo_{red}.csv"))
    m = types.ModuleType(f"networks_v2.{name}")
    m.NETWORK = base.NETWORK
    m.PV_PROFILE_PU = [float(df.loc[int(k), f"pv_h{h:02d}"]) for h in range(24)]
    m.DEMAND_PROFILE_PU = list(base.DEMAND_PROFILE_PU)
    m.COST_PROFILE_PU = list(base.COST_PROFILE_PU)
    m.STRUCTURAL_OVERCURRENT = getattr(base, "STRUCTURAL_OVERCURRENT", {})
    m.FECHA = df.loc[int(k), "fecha_medoide"]
    m.PESO = float(df.loc[int(k), "peso"])
    return m


def scaled_net(red, n_bat):
    """T11: 'red#n' -> la red con n baterias. Las nuevas van en los nodos de mayor carga pico sin bateria (empate:
    menor numero de nodo) y copian en orden los tipos de las originales (P, t_c, t_d). Perfiles, los base."""
    import copy
    import importlib
    import types
    base = importlib.import_module(f"networks_v2.{red}")
    net = copy.deepcopy(base.NETWORK)
    bats = net["batteries"]
    used = {b[0] for b in bats} | {net["slack_node"]}
    cand = sorted((n for n in net["P_load_peak_kw"] if n not in used), key=lambda n: (-net["P_load_peak_kw"][n], n))
    orig = list(bats)
    for i, node in enumerate(cand[:int(n_bat) - len(orig)]):
        b = orig[i % len(orig)]
        bats.append((node,) + tuple(b[1:]))
    m = types.ModuleType(f"networks_v2.{red}#{n_bat}")
    m.NETWORK = net
    m.PV_PROFILE_PU, m.DEMAND_PROFILE_PU = list(base.PV_PROFILE_PU), list(base.DEMAND_PROFILE_PU)
    m.COST_PROFILE_PU = list(base.COST_PROFILE_PU)
    m.STRUCTURAL_OVERCURRENT = getattr(base, "STRUCTURAL_OVERCURRENT", {})
    return m


def _data(nm):
    return nm.NETWORK, nm.PV_PROFILE_PU, nm.DEMAND_PROFILE_PU, nm.COST_PROFILE_PU


def build_model(network_module, cfg, terminal_equal=False):
    """terminal_equal=True (T09): SoC_24 = SoC_0 en vez de >= (formulación de Cortés-Caicedo)."""
    net, pv, dem, cost = _data(network_module)
    slack = net["slack_node"]
    br = net["branches"]
    bats = net["batteries"]
    nB = len(bats)
    eta = math.sqrt(cfg.eta_rt)
    T = range(24)
    nodes = sorted({slack} | {i for (i, _, _, _) in br} | {j for (_, j, _, _) in br})
    free = [n for n in nodes if n != slack]
    parent = {j: i for (i, j, _, _) in br}
    R = {(i, j): r for (i, j, r, _) in br}
    children = {n: [] for n in nodes}
    for (i, j, _, _) in br:
        children[i].append(j)
    first_child = next(j for (i, j, _, _) in br if i == slack)
    V_base = net["V_base_kv"]
    V_lo, V_hi = net["V_min_pu"] * V_base, net["V_max_pu"] * V_base
    lims = ov2.base_case_limits(net, pv, dem) if cfg.current_limit == "base_case" else \
        [{(i, j): imax for (i, j, _, imax) in br}] * 24
    E = [p * tch for (_, _, p, tch, _) in bats]
    bats_at = {n: [b for b, bb in enumerate(bats) if bb[0] == n] for n in nodes}

    m = pyo.ConcreteModel()
    m.net, m.pv, m.dem, m.cost, m.cfg = net, pv, dem, cost, cfg
    m.nodes, m.free, m.br_list = nodes, free, [(i, j) for (i, j, _, _) in br]
    m.nB, m.E, m.eta = nB, E, eta
    m.T = pyo.RangeSet(0, 23)
    m.T25 = pyo.RangeSet(0, 24)
    m.B = pyo.RangeSet(0, nB - 1)
    m.N = pyo.Set(initialize=free)
    m.BR = pyo.Set(initialize=m.br_list, dimen=2)

    def vb(mm, n, t):
        return (V_lo, V_hi)

    m.V = pyo.Var(m.N, m.T, bounds=vb, initialize=V_base)

    def ib(mm, i, j, t):
        L = lims[t][(i, j)]
        return (None, None) if math.isinf(L) else (-L, L)

    m.I = pyo.Var(m.BR, m.T, bounds=ib, initialize=0.0)
    m.Pch = pyo.Var(m.B, m.T, initialize=0.0, bounds=lambda mm, b, t: (0, bats[b][2]))
    m.Pdis = pyo.Var(m.B, m.T, initialize=0.0, bounds=lambda mm, b, t: (0, bats[b][2]))
    m.SoC = pyo.Var(m.B, m.T25, initialize=cfg.soc_init, bounds=(cfg.soc_min, cfg.soc_max))
    m.pbuy = pyo.Var(m.T, domain=pyo.NonNegativeReals, initialize=0.0)

    def Vn(n, t):
        return net["V_slack_kv"] if n == slack else m.V[n, t]

    # P_net sin baterías (parte constante) por nodo y hora
    def p_const(n, t):
        p = -net["P_load_peak_kw"].get(n, 0.0) * dem[t]
        p += sum(Pm * pv[t] for (nd, Pm) in net["pv_generators"] if nd == n)
        return p

    def p_net(n, t):
        return p_const(n, t) + sum(m.Pdis[b, t] - m.Pch[b, t] for b in bats_at[n])

    def bal(mm, n, t):
        p = parent[n]
        return Vn(n, t) * (m.I[p, n, t] - sum(m.I[n, k, t] for k in children[n])) == -p_net(n, t)
    m.balance = pyo.Constraint(m.N, m.T, rule=bal)

    def drop(mm, n, t):
        p = parent[n]
        return m.V[n, t] == Vn(p, t) - R[(p, n)] * m.I[p, n, t] / 1000.0
    m.drop = pyo.Constraint(m.N, m.T, rule=drop)

    m.pbuy_c = pyo.Constraint(m.T, rule=lambda mm, t: m.pbuy[t] >= net["V_slack_kv"] * m.I[slack, first_child, t])

    for b in range(nB):
        m.SoC[b, 0].fix(cfg.soc_init)
    m.soc_dyn = pyo.Constraint(m.B, m.T, rule=lambda mm, b, t: m.SoC[b, t + 1] == m.SoC[b, t]
                               + (eta * m.Pch[b, t] - m.Pdis[b, t] / eta) / E[b])
    if terminal_equal:
        m.soc_term = pyo.Constraint(m.B, rule=lambda mm, b: m.SoC[b, 24] == m.SoC[b, 0])
    else:
        m.soc_term = pyo.Constraint(m.B, rule=lambda mm, b: m.SoC[b, 24] >= m.SoC[b, 0])

    # ---- objetivos ----
    pv_kwh = [sum(Pm * pv[t] for (_, Pm) in net["pv_generators"]) for t in T]
    # T09: mantenimiento de batería C_MB*(Pch+Pdis) en f1 solo si cfg.bat_maintenance (False por defecto)
    cmb = net["C_maint_bat_usd_kwh"] if cfg.bat_maintenance else 0.0
    m.f1 = pyo.Expression(expr=sum(net["C_energy_usd_kwh"] * cost[t] * m.pbuy[t]
                                   + net["C_maint_pv_usd_kwh"] * pv_kwh[t]
                                   + cmb * sum(m.Pch[b, t] + m.Pdis[b, t] for b in range(nB)) for t in T))
    m.f2 = pyo.Expression(expr=sum(R[(i, j)] * m.I[i, j, t] ** 2 / 1000.0 for (i, j) in m.br_list for t in T))
    m.f3 = pyo.Expression(expr=net["co2_factor_kg_kwh"] * sum(m.pbuy[t] for t in T))
    c_pack = cfg.c_pack_usd_kwh
    if c_pack is None:      # T09 (modo CC): sin degradación; f4s = 0 (no se usa)
        m.f4s = pyo.Expression(expr=0.0)
    else:
        cal = 1.0 / (365.0 * cfg.calendar_years)
        m.f4s = pyo.Expression(expr=sum(
            c_pack * E[b] * ((1.0 / (cfg.n_ref * cfg.dod_ref)) * 0.5
                             * sum(eta * m.Pch[b, t] + m.Pdis[b, t] / eta for t in T) / E[b] + cal)
            for b in range(nB)))

    m.eps2 = pyo.Param(mutable=True, initialize=BIG)
    m.eps3 = pyo.Param(mutable=True, initialize=BIG)
    m.eps4 = pyo.Param(mutable=True, initialize=BIG)
    m.c_eps2 = pyo.Constraint(expr=m.f2 <= m.eps2)
    m.c_eps3 = pyo.Constraint(expr=m.f3 <= m.eps3)
    m.c_eps4 = pyo.Constraint(expr=m.f4s <= m.eps4)
    return m


def set_eps(m, eps2=None, eps3=None, eps4=None):
    """Fija epsilon (None o inf => restricción desactivada)."""
    for k, v in (("2", eps2), ("3", eps3), ("4", eps4)):
        c = getattr(m, "c_eps" + k)
        p = getattr(m, "eps" + k)
        if v is None or not math.isfinite(v):
            p.set_value(BIG)
            c.deactivate()
        else:
            p.set_value(v)
            c.activate()


def set_objective(m, k):
    if hasattr(m, "obj"):
        m.del_component(m.obj)
    expr = {1: m.f1, 2: m.f2, 3: m.f3, 4: m.f4s}[k]
    if k in (2, 4):
        # pbuy es una variable epígrafo que no aparece en f2 ni en f4s: sin esto IPOPT la deja
        # derivar hacia arriba y f1/f3 salen absurdos. Desempate lexicográfico mínimo (1e-7 por kWh).
        expr = expr + 1e-7 * sum(m.pbuy[t] for t in m.T)
        if m.cfg.bat_maintenance:   # T09: con eta=1 Pch y Pdis simultáneas son un no-op; el desempate las evita
            expr = expr + 1e-9 * sum(m.Pch[b, t] + m.Pdis[b, t] for b in m.B for t in m.T)
    m.obj = pyo.Objective(expr=expr, sense=pyo.minimize)


def _bfs_init(m, P_rep):
    """Carga V, I, pbuy desde el BFS con el despacho P_rep (nB,24); devuelve nada."""
    net = m.net
    slack = net["slack_node"]
    first_child = next(j for (i, j, _, _) in net["branches"] if i == slack)
    bats = net["batteries"]
    for t in range(24):
        per_node = {}
        for b, bb in enumerate(bats):
            per_node[bb[0]] = per_node.get(bb[0], 0.0) + P_rep[b, t]
        Pn = _v1._build_P_net(net, m.pv, m.dem, t, per_node)
        V, I, *_ = _pf.run(net, Pn)
        for n in m.free:
            m.V[n, t].set_value(V[n])
        for (i, j) in m.br_list:
            m.I[i, j, t].set_value(I[(i, j)])
        m.pbuy[t].set_value(max(0.0, V[slack] * I[(slack, first_child)]))


def warm_start(m, x=None):
    nB = m.nB
    if x is None:
        P = np.zeros((nB, 24))
        soc = np.full((nB, 25), m.cfg.soc_init)
    else:
        X = np.asarray(x, float).reshape(nB, 24)
        P = np.empty((nB, 24))
        soc = np.empty((nB, 25))
        for b, (_, _, pr, tch, _) in enumerate(m.net["batteries"]):
            P[b], soc[b] = ov2._repair_battery(X[b], pr, m.E[b], m.cfg)
    for b in range(nB):
        for t in range(24):
            m.Pch[b, t].set_value(max(0.0, -P[b, t]))
            m.Pdis[b, t].set_value(max(0.0, P[b, t]))
        for t in range(1, 25):
            m.SoC[b, t].set_value(float(soc[b, t]))
    _bfs_init(m, P)


def solve(m, tee=False):
    s = pyo.SolverFactory("ipopt")
    s.options["tol"] = 1e-8
    s.options["max_iter"] = 3000
    s.options["mu_strategy"] = "adaptive"
    t0 = time.perf_counter()
    r = s.solve(m, tee=tee, load_solutions=False)
    dt = time.perf_counter() - t0
    out = dict(status=str(r.solver.status), termination=str(r.solver.termination_condition), tiempo_s=dt)
    if r.solver.status == pyo.SolverStatus.ok or r.solver.termination_condition in (
            pyo.TerminationCondition.optimal, pyo.TerminationCondition.locallyOptimal):
        m.solutions.load_from(r)
    for k in ("f1", "f2", "f3", "f4s"):
        out[k] = pyo.value(getattr(m, k))
    return out


def extract_x(m):
    x = np.empty(m.nB * 24)
    for b in range(m.nB):
        for t in range(24):
            x[b * 24 + t] = pyo.value(m.Pdis[b, t]) - pyo.value(m.Pch[b, t])
    return x


def reevaluate(x, network_module, cfg):
    net, pv, dem, cost = _data(network_module)
    return ov2.evaluate(x, net, pv, dem, cost, cfg)


def comp_max(m):
    return max(pyo.value(m.Pch[b, t]) * pyo.value(m.Pdis[b, t]) for b in range(m.nB) for t in range(24))


def payoff_table(network_module, cfg):
    m = build_model(network_module, cfg)
    set_eps(m)
    rows = []
    for k in (1, 2, 3, 4):
        set_objective(m, k)
        warm_start(m, None)
        r = solve(m)
        x = extract_x(m)
        ev = reevaluate(x, network_module, cfg)
        row = dict(min_f=f"f{k}" if k < 4 else "f4s", status=r["status"], termination=r["termination"],
                   tiempo_s=r["tiempo_s"], f1=r["f1"], f2=r["f2"], f3=r["f3"], f4s=r["f4s"])
        for i, v in enumerate(ev["F"]):
            row[f"OF{i + 1}"] = v
        row["G0"], row["G1"] = ev["G"]
        row["comp_max_kw2"] = comp_max(m)
        rows.append(row)
    return pd.DataFrame(rows)


# ===================================================================================
# ETAPA B: relajación SOCP (DistFlow con v = V^2, l = I^2) y malla de epsilon-restricción
# ===================================================================================
class Relaxation:
    """Relajación cónica (cotas inferiores). P_ij = potencia de envío [kW], v [kV^2], l [A^2].
    v_j = v_i - 2 R P_ij/1000 + R^2 l_ij/1e6;  P_ij^2 <= l_ij v_i  (cono rotado: ||(2P, l-v)|| <= l+v);
    balance: P_pj - R l_pj/1000 + P_net_j = sum_k P_jk.  Batería, SoC y f1,f3,f4s como en el NLP."""

    def __init__(self, network_module, cfg, with_eps=True, terminal_equal=False):
        import cvxpy as cp
        self.cp = cp
        net, pv, dem, cost = _data(network_module)
        self.net, self.cfg = net, cfg
        slack = net["slack_node"]
        br = net["branches"]
        bats = net["batteries"]
        nB = len(bats)
        eta = math.sqrt(cfg.eta_rt)
        nodes = sorted({slack} | {i for (i, _, _, _) in br} | {j for (_, j, _, _) in br})
        idx = {n: k for k, n in enumerate(nodes)}
        nN, nb = len(nodes), len(br)
        kids = [j for (i, j, _, _) in br if i == slack]
        assert len(kids) == 1, "el slack debe tener un solo hijo (P_slack del objectives = primer hijo)"
        lims = ov2.base_case_limits(net, pv, dem) if cfg.current_limit == "base_case" else \
            [{(i, j): imax for (i, j, _, imax) in br}] * 24
        R = np.array([r for (_, _, r, _) in br])
        Mf = np.zeros((nN, nb)); Mt = np.zeros((nN, nb))
        for k, (i, j, _, _) in enumerate(br):
            Mf[idx[i], k] = 1.0
            Mt[idx[j], k] = 1.0
        Bm = np.zeros((nN, nB))
        for b, bb in enumerate(bats):
            Bm[idx[bb[0]], b] = 1.0
        pconst = np.zeros((nN, 24))
        for n in nodes:
            for t in range(24):
                p = -net["P_load_peak_kw"].get(n, 0.0) * dem[t]
                p += sum(Pm * pv[t] for (nd, Pm) in net["pv_generators"] if nd == n)
                pconst[idx[n], t] = p
        E = np.array([b[2] * b[3] for b in bats], float)
        Pr = np.array([b[2] for b in bats], float)
        V0 = net["V_slack_kv"]
        lo, hi = (net["V_min_pu"] * net["V_base_kv"]) ** 2, (net["V_max_pu"] * net["V_base_kv"]) ** 2
        Lsq = np.array([[lims[t][(i, j)] ** 2 if not math.isinf(lims[t][(i, j)]) else np.inf for t in range(24)]
                        for (i, j, _, _) in br])

        v = cp.Variable((nN, 24)); P = cp.Variable((nb, 24)); L = cp.Variable((nb, 24), nonneg=True)
        Pch = cp.Variable((nB, 24), nonneg=True); Pdis = cp.Variable((nB, 24), nonneg=True)
        S = cp.Variable((nB, 25)); pbuy = cp.Variable(24, nonneg=True)
        Rc = R[:, None]
        vf = Mf.T @ v
        cons = [v[idx[slack], :] == V0 ** 2,
                Mt.T @ v == vf - cp.multiply(2 * Rc / 1000, P) + cp.multiply(Rc ** 2 / 1e6, L),
                cp.SOC(cp.vec(L + vf, order="F"), cp.vstack([2 * cp.vec(P, order="F"), cp.vec(L - vf, order="F")]), axis=0)]
        free = [k for n, k in idx.items() if n != slack]
        cons += [v[free, :] >= lo, v[free, :] <= hi]
        fin = np.isfinite(Lsq)
        if fin.any():
            ii, tt = np.where(fin)
            cons.append(L[ii, tt] <= Lsq[ii, tt])
        Pnet = pconst + Bm @ (Pdis - Pch)
        cons.append((Mt @ (P - cp.multiply(Rc / 1000, L)) + Pnet - Mf @ P)[free, :] == 0)
        cons += [Pch <= Pr[:, None], Pdis <= Pr[:, None], S[:, 0] == cfg.soc_init,
                 S[:, 1:] == S[:, :-1] + cp.multiply(1 / E[:, None], eta * Pch - Pdis / eta),
                 S >= cfg.soc_min, S <= cfg.soc_max,
                 (S[:, 24] == S[:, 0]) if terminal_equal else (S[:, 24] >= S[:, 0])]
        Pslack = cp.sum(cp.multiply(Mf[idx[slack], :][:, None], P), axis=0)
        cons.append(pbuy >= Pslack)

        pv_kwh = np.array([sum(Pm * pv[t] for (_, Pm) in net["pv_generators"]) for t in range(24)])
        cc = net["C_energy_usd_kwh"] * np.array(cost)
        cmb = net["C_maint_bat_usd_kwh"] if cfg.bat_maintenance else 0.0   # T09
        self.f = {
            1: cp.sum(cp.multiply(cc, pbuy)) + net["C_maint_pv_usd_kwh"] * pv_kwh.sum()
               + cmb * cp.sum(Pch + Pdis),
            2: cp.sum(cp.multiply(Rc / 1000, L)),
            3: net["co2_factor_kg_kwh"] * cp.sum(pbuy),
            4: (0.0 * cp.sum(Pch) if cfg.c_pack_usd_kwh is None else
                (cfg.c_pack_usd_kwh / (cfg.n_ref * cfg.dod_ref)) * 0.5 * cp.sum(eta * Pch + Pdis / eta)
                + float((cfg.c_pack_usd_kwh * E).sum() / (365.0 * cfg.calendar_years))),
        }
        self.with_eps = with_eps
        self.eps = {k: cp.Parameter(nonneg=True, value=1e9) for k in (2, 3, 4)}
        if with_eps:
            cons += [self.f[k] <= self.eps[k] for k in (2, 3, 4)]
        self.cons, self.vars = cons, dict(v=v, P=P, L=L, vf=vf, Pch=Pch, Pdis=Pdis)
        self.Mf_v = Mf; self.probs = {}

    def set_eps(self, e2, e3, e4):
        for k, e in zip((2, 3, 4), (e2, e3, e4)):
            self.eps[k].value = float(e)

    def solve(self, k=1):
        cp = self.cp
        if k not in self.probs:
            self.probs[k] = cp.Problem(cp.Minimize(self.f[k]), self.cons)
        t0 = time.perf_counter()
        try:
            self.probs[k].solve(solver="CLARABEL", tol_gap_abs=1e-10, tol_gap_rel=1e-10, tol_feas=1e-10)  # con la tolerancia por defecto la cota sale ~1.5e-5 por encima del NLP
            st = self.probs[k].status
        except Exception as e:  # solver error => lo tratamos como fallo, no como infactible
            st = "error:" + type(e).__name__
        dt = time.perf_counter() - t0
        out = dict(status=st, t=dt, LB=np.nan, exact_gap=np.nan)
        if st in ("optimal", "optimal_inaccurate"):
            out["LB"] = float(self.probs[k].value)
            out.update({f"f{j}": float(self.f[j].value) for j in (1, 2, 3, 4)})
            Pv, Lv, vf = (self.vars[n].value for n in ("P", "L", "vf"))
            out["exact_gap"] = float(np.max((Lv * vf - Pv ** 2) / np.maximum(Pv ** 2, 1.0)))
        return out


def build_relaxation(network_module, cfg, with_eps=True, terminal_equal=False):
    return Relaxation(network_module, cfg, with_eps, terminal_equal)


def f4s_of_x(x, net, cfg):
    """f4s del NLP para un despacho x (tras la reparación de objectives_v2)."""
    eta = math.sqrt(cfg.eta_rt)
    X = np.asarray(x, float).reshape(len(net["batteries"]), 24)
    tot = 0.0
    for b, (_, _, pr, tch, _) in enumerate(net["batteries"]):
        E = pr * tch
        P, _ = ov2._repair_battery(X[b], pr, E, cfg)
        proc = np.sum(eta * np.maximum(-P, 0) + np.maximum(P, 0) / eta)
        tot += cfg.c_pack_usd_kwh * (0.5 * proc / (cfg.n_ref * cfg.dod_ref) + E / (365.0 * cfg.calendar_years))
    return tot


def _red_name(nm):
    return nm.__name__.split(".")[-1]


def load_pilot(name, cfg):
    """Soluciones factibles de los MOEA (piloto y E3, si existen): X (n,72), F (n,4 físicas), f4s (n,).
    Si no hay ninguna, devuelve arreglos vacíos y la malla arranca solo desde cero y desde el vecino."""
    import glob
    nm = _load_net(name)
    Xs, Fs = [np.empty((0, 3 * 24))], [np.empty((0, 4))]
    archivos = []
    for exp in ("pilot", "E3", "E6"):     # E6/<red>@k: MOEA de T08 en el dia tipo k
        archivos += sorted(glob.glob(os.path.join(_ROOT, "results_v2", exp, name, "*_X.csv")))
    for fx in archivos:
        base = fx[:-len("_X.csv")]
        X = pd.read_csv(fx).to_numpy(float)
        F = pd.read_csv(base + "_F.csv").to_numpy(float)
        G = pd.read_csv(base + "_G.csv").to_numpy(float)
        ok = (G <= 1e-9).all(axis=1)
        Xs.append(X[ok]); Fs.append(F[ok])
    X, F = np.vstack(Xs), np.vstack(Fs)
    f4 = np.array([f4s_of_x(x, nm.NETWORK, cfg) for x in X])
    return X, F, f4


_W = {}


def _winit(name, cfgd, pilot):
    cfg = ov2.ModelConfig(**cfgd)
    nm = _load_net(name)
    _W.update(nm=nm, cfg=cfg, name=name, pilot=pilot, m=build_model(nm, cfg), rel=Relaxation(nm, cfg))


def _try_start(m, x, nm, cfg, eps, tag):
    set_objective(m, 1)
    warm_start(m, x)
    r = solve(m)
    if not r["termination"].endswith(("optimal", "Optimal")) and r["termination"] not in ("optimal", "locallyOptimal"):
        return None
    xx = extract_x(m)
    tol = 1e-6
    if not (r["f2"] <= eps[0] * (1 + tol) and r["f3"] <= eps[1] * (1 + tol) and r["f4s"] <= eps[2] * (1 + tol)):
        return None
    ev = reevaluate(xx, nm, cfg)
    if np.any(ev["G"] > 1e-6):
        return None
    return dict(tag=tag, x=xx, r=r, ev=ev, comp=comp_max(m))


def _block(task):
    """Resuelve una lista de puntos [(i2,i3,i4,e2,e3,e4)] en orden, con arranque del vecino."""
    nm, cfg, m, rel, pil = _W["nm"], _W["cfg"], _W["m"], _W["rel"], _W["pilot"]
    rows, xs = [], {}
    prev = None
    for (i2, i3, i4, e2, e3, e4) in task:
        row = dict(i2=i2, i3=i3, i4=i4, eps2=e2, eps3=e3, eps4=e4)
        rel.set_eps(e2, e3, e4)
        rr = rel.solve(1)
        row.update(estado_relax=rr["status"], LB=rr["LB"], t_relax=rr["t"], exact_gap_relax=rr["exact_gap"])
        infe = rr["status"] in ("infeasible", "infeasible_inaccurate")
        if infe or not np.isfinite(rr["LB"]):
            row.update(estado_nlp="omitido" if infe else "sin_cota", UB=np.nan, gap=np.nan, t_nlp=0.0)
            rows.append(row)
            continue
        set_eps(m, e2, e3, e4)
        starts = [("cero", None)]
        if prev is not None:
            starts.append(("vecino", prev))
        Xp, Fp, f4p = pil
        ok = (Fp[:, 1] <= e2) & (Fp[:, 2] <= e3) & (f4p <= e4)
        if ok.any():
            j = np.flatnonzero(ok)[np.argmin(Fp[ok, 0])]
            starts.append(("piloto", Xp[j]))
        best, t_nlp = None, 0.0
        for tag, x0 in starts:
            t0 = time.perf_counter()
            c = _try_start(m, x0, nm, cfg, (e2, e3, e4), tag)
            t_nlp += time.perf_counter() - t0
            if c is not None and (best is None or c["r"]["f1"] < best["r"]["f1"]):
                best = c
        row["t_nlp"] = t_nlp
        if best is None:
            row.update(estado_nlp="sin_factible", UB=np.nan, gap=np.nan)
        else:
            r, ev = best["r"], best["ev"]
            prev = best["x"]
            row.update(estado_nlp="ok", UB=r["f1"], gap=(r["f1"] - rr["LB"]) / abs(r["f1"]),
                       arranque_ganador=best["tag"], f1=r["f1"], f2=r["f2"], f3=r["f3"], f4s=r["f4s"],
                       OF1=ev["F"][0], OF2=ev["F"][1], OF3=ev["F"][2], OF4=ev["F"][3],
                       G0=ev["G"][0], G1=ev["G"][1], comp_max=best["comp"])
            xs[f"{i2}_{i3}_{i4}"] = best["x"]
        rows.append(row)
    return rows, xs


def _nd_mask(F):
    n = len(F)
    keep = np.ones(n, bool)
    for i in range(n):
        d = np.all(F <= F[i], axis=1) & np.any(F < F[i], axis=1)
        if d.any():
            keep[i] = False
    return keep


def run_grid(network_module, cfg, n=10, workers=4, out=None):
    import multiprocessing as mp
    name = _red_name(network_module)
    default_dir = os.path.join(_ROOT, "results_v2", "E2", name)
    out = out or default_dir
    os.makedirs(out, exist_ok=True)
    own = os.path.join(out, "payoff_nlp.csv")       # T08: cada dia tipo trae su tabla de pagos en su carpeta
    pay = pd.read_csv(own if os.path.exists(own) else os.path.join(default_dir, "payoff_nlp.csv"))
    ax = {k: np.linspace(pay[k].min(), pay[k].max(), n) for k in ("f2", "f3", "f4s")}
    raw_p, npz_p = os.path.join(out, "exact_grid_raw.csv"), os.path.join(out, "exact_X.npz")
    done = pd.read_csv(raw_p) if os.path.exists(raw_p) else pd.DataFrame()
    xs_all = dict(np.load(npz_p)) if os.path.exists(npz_p) else {}
    seen = set(zip(done.i2, done.i3, done.i4)) if len(done) else set()
    tasks = []
    for i2 in range(n):
        pts = []
        for i3 in range(n):
            r4 = range(n) if i3 % 2 == 0 else range(n - 1, -1, -1)   # serpentina: vecinos contiguos
            for i4 in r4:
                if (i2, i3, i4) not in seen:
                    pts.append((i2, i3, i4, ax["f2"][i2], ax["f3"][i3], ax["f4s"][i4]))
        if pts:
            tasks.append(pts)
    pilot = load_pilot(name, cfg)
    cfgd = dict(cfg.__dict__)
    rows = done.to_dict("records") if len(done) else []

    def save():
        pd.DataFrame(rows).to_csv(raw_p, index=False)
        np.savez(npz_p, **xs_all)

    t0 = time.perf_counter()
    if tasks:
        if workers <= 1:
            _winit(name, cfgd, pilot)
            results = map(_block, tasks)
            pool = None
        else:
            pool = mp.get_context("spawn").Pool(workers, initializer=_winit, initargs=(name, cfgd, pilot))
            results = pool.imap_unordered(_block, tasks)
        for r, xs in results:
            rows.extend(r); xs_all.update(xs)
            save()
            print(f"[{name}] {len(rows)}/{n ** 3} puntos, {time.perf_counter() - t0:.0f} s", flush=True)
        if pool:
            pool.close(); pool.join()
    df = pd.DataFrame(rows).sort_values(["i2", "i3", "i4"]).reset_index(drop=True)
    df.to_csv(raw_p, index=False)
    ok = df[(df.estado_nlp == "ok") & (df.G0 <= 1e-6) & (df.G1 <= 1e-6)]
    if len(ok):
        F = ok[["OF1", "OF2", "OF3", "OF4"]].to_numpy(float)
        ok[_nd_mask(F)].to_csv(os.path.join(out, "exact_front.csv"), index=False)
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--network", default="all", choices=["medellin", "capurgana", "all"])
    ap.add_argument("--payoff", action="store_true")
    ap.add_argument("--grid", action="store_true")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=None, help="carpeta base; se crea <out>\\<red>")
    a = ap.parse_args()
    cfg = ov2.ModelConfig(current_limit="base_case")
    for name in (["medellin", "capurgana"] if a.network == "all" else [a.network]):
        if a.payoff:
            df = payoff_table(_load_net(name), cfg)
            out = os.path.join(_ROOT, "results_v2", "E2", name)
            os.makedirs(out, exist_ok=True)
            df.to_csv(os.path.join(out, "payoff_nlp.csv"), index=False)
            print(f"== {name} ==")
            with pd.option_context("display.width", 250, "display.max_columns", 30):
                print(df.to_string())
        if a.grid:
            o = os.path.join(a.out, name) if a.out else None
            df = run_grid(_load_net(name), cfg, n=a.n, workers=a.workers, out=o)
            print(f"== {name}: {len(df)} puntos; estado_nlp:\n{df.estado_nlp.value_counts()}")


if __name__ == "__main__":
    main()
