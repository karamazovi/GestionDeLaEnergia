# Battery degradation model for OF4
# Wang 2011 empirical capacity fade + rainflow cycle counting
# Source: Wang et al. (2011), J. Power Sources, DOI 10.1016/j.jpowsour.2011.01.019

import math

try:
    import rainflow as _rf
    _HAS_RAINFLOW = True
except ImportError:
    _HAS_RAINFLOW = False


# Wang 2011 model parameters (NMC lithium-ion, Table 1 of Wang 2011)
_B  = 31630.0   # pre-exponential factor
_Ea = 31500.0   # activation energy [J/mol]
_R  = 8.314     # gas constant [J/(mol·K)]
_z  = 0.55      # power-law exponent


def wang_capacity_fade(Ah_total, T_celsius=25.0):
    """
    Fraction of initial capacity lost (0–1) given cumulative Ah throughput.

    Parameters
    ----------
    Ah_total : float   total Ah cycled through the battery
    T_celsius : float  average operating temperature [°C]
    """
    T_K = T_celsius + 273.15
    return _B * math.exp(-_Ea / (_R * T_K)) * (Ah_total ** _z) / 100.0  # Wang output is %; /100 → fraction


def rainflow_Ah(soc_profile_24h, cell_Ah_cap=3.0):
    """
    Compute cumulative Ah throughput at CELL level from a 24-h SoC profile.

    The Wang 2011 model was calibrated on individual cells. For a pack, each cell
    experiences the same DoD as the pack SoC (series strings share current).
    So Ah_cell = DoD_fraction * cell_Ah_cap.

    Parameters
    ----------
    soc_profile_24h : list of 24 floats, SoC in [0, 1]
    cell_Ah_cap     : float, individual cell Ah capacity (default 3 Ah, NMC)

    Returns
    -------
    Ah_total : float  [Ah at cell level]
    """
    # ponytail: assumes standard NMC cell (3 Ah); ceiling = calibrate with actual cell spec
    # rainflow 3.x returns (range, count) 2-tuples; older versions return 5-tuples
    if _HAS_RAINFLOW:
        cycles = list(_rf.count_cycles(soc_profile_24h))
        if cycles and len(cycles[0]) == 5:
            Ah_total = sum(rng * cnt * cell_Ah_cap for rng, _, cnt, _, _ in cycles)
        else:
            Ah_total = sum(rng * cnt * cell_Ah_cap for rng, cnt in cycles)
    else:
        total_dod = sum(abs(soc_profile_24h[t+1] - soc_profile_24h[t]) for t in range(23))
        Ah_total = (total_dod / 2.0) * cell_Ah_cap

    return Ah_total


def degradation_cost(soc_profile_24h, replacement_usd, n_life_cycles=2000, dod_ref=0.8):
    """
    OF4: daily battery degradation cost [USD] using rainflow + Miner's linear damage rule.

    Wang 2011 is accurate for CUMULATIVE capacity fade over months; it is not suited
    for per-day cost (the power law diverges at low Ah). Miner's rule is the correct
    per-cycle tool: each cycle at DoD_i consumes DoD_i/dod_ref / n_life_cycles of life.

    Parameters
    ----------
    soc_profile_24h : list of 24 floats, SoC ∈ [0.1, 0.9]
    replacement_usd : float  battery replacement cost in USD
    n_life_cycles   : int    expected full-cycle life at dod_ref (default 2000 for NMC)
    dod_ref         : float  DoD for which n_life_cycles is specified (default 0.8)

    Returns
    -------
    cost_usd : float
    """
    # ponytail: linear DoD scaling (Miner's rule); real batteries show non-linear
    # N_cycles(DoD) curve — upgrade path: replace with Wöhler exponent fit
    # rainflow 3.x returns (range, count) 2-tuples; older versions return 5-tuples
    if _HAS_RAINFLOW:
        cycles = list(_rf.count_cycles(soc_profile_24h))
        if cycles and len(cycles[0]) == 5:
            life_fraction = sum(
                (rng / dod_ref) * cnt / n_life_cycles
                for rng, _, cnt, _, _ in cycles
            )
        else:
            life_fraction = sum(
                (rng / dod_ref) * cnt / n_life_cycles
                for rng, cnt in cycles
            )
    else:
        total_dod = sum(abs(soc_profile_24h[t+1] - soc_profile_24h[t]) for t in range(23))
        equiv_full = (total_dod / 2.0) / dod_ref
        life_fraction = equiv_full / n_life_cycles

    return life_fraction * replacement_usd


def simulate_soc(P_bat_kw_24h, capacity_kWh, eta=0.95, soc_init=0.5):
    """
    Simulate SoC profile over 24 h given battery power dispatch.

    Parameters
    ----------
    P_bat_kw_24h : list of 24 floats [kW], positive = discharge, negative = charge
    capacity_kWh : float
    eta          : round-trip efficiency (applied as sqrt on each direction)
    soc_init     : initial SoC [0, 1]

    Returns
    -------
    soc : list of 25 floats (soc[0] = initial, soc[24] = final)
    """
    eta_ch = math.sqrt(eta)
    eta_dis = math.sqrt(eta)
    soc = [soc_init]
    for P in P_bat_kw_24h:
        if P >= 0:  # discharge
            delta = -P / (eta_dis * capacity_kWh)
        else:       # charge
            delta = -P * eta_ch / capacity_kWh
        soc.append(soc[-1] + delta)  # Δt = 1 h is already implicit: P[kW] / capacity[kWh] = ΔSoC/h
    return soc


# ponytail: simulate_soc uses Δt=1h implicitly; if time step changes, pass dt_h param
