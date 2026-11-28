# Rural 27-node DC microgrid — Capurganá (Chocó), standalone with diesel
# Source: Table 1, 2, 3, 4 of DOI 10.1016/j.est.2024.112708
# Regulated by IPSE (Instituto de Planificación y Promoción de Soluciones Energéticas)
# V_base = 23 kV, V_slack = 1.0 PU = 23 kV, P_base = 100 kW
# Note: P_j for branch (13,14) read as 191.25 kW (possible OCR artifact in paper)

NETWORK = {
    "name": "capurgana_27",
    "type": "standalone",
    "slack_node": 1,
    "V_slack_kv": 23.0,
    "V_base_kv": 23.0,
    "V_min_pu": 0.9,
    "V_max_pu": 1.1,

    # (node_i, node_j, R_ij [Ω], I_max [A])
    "branches": [
        # Main trunk: 1→2→3→4→5→6→7→8→9→10→11→12→13→14→15→16
        (1,  2,  0.0140, 195),
        (2,  3,  0.7463, 145),
        (3,  4,  0.4052,  85),
        (4,  5,  1.1524,  70),
        (5,  6,  0.5261,  70),
        (6,  7,  0.7127,  55),
        (7,  8,  1.6628,  55),
        (8,  9,  5.3434,  20),
        (9,  10, 2.1522,  20),
        (10, 11, 0.4052,  70),
        (11, 12, 1.1524,  55),
        (12, 13, 0.5261,  40),
        (13, 14, 1.2358,  25),
        (14, 15, 2.8835,  20),
        (15, 16, 5.3434,  20),
        # Branch from node 3: 3→17→18→19→20→21
        (3,  17, 1.2942,  55),
        (17, 18, 0.7027,  40),
        (18, 19, 3.3234,  40),
        (19, 20, 1.5172,  20),
        (20, 21, 0.7127,  20),
        # Laterals
        (4,  22, 8.2528,  20),
        (5,  23, 9.1961,  20),
        (6,  24, 0.7463,  20),
        (8,  25, 2.0112,  20),
        (8,  26, 0.5261,  20),
        (26, 27, 3.3234,  20),
    ],

    # Peak load at each node [kW] — from Table 1, column P_j
    "P_load_peak_kw": {
        1:  0,       2:  0,       3:   0,      4:  297.5,
        5:  0,       6:  255,     7:   0,      8:  212.5,
        9:  0,       10: 266.05,  11:  85,     12: 340,
        13: 297.5,   14: 191.25,  15:  106.25, 16:  55,
        17: 255,     18: 127.5,   19:  297.5,  20: 340,
        21: 85,      22: 106.25,  23:   55.25, 24:  69.7,
        25: 255,     26: 170,     27:   63.75,
    },

    # PV generators — Table 2 (standalone)
    # (node, P_max_kw)
    "pv_generators": [
        (5,  1012.5),
        (9,  1188.0),
        (19,  899.1),
    ],

    # Batteries — Table 3 (standalone)
    # (node, type, P_rated_kw, t_charge_h, t_discharge_h)
    "batteries": [
        (3,  "C", 2000, 5, 5),
        (8,  "A", 1000, 4, 4),
        (19, "B", 1500, 4, 4),
    ],

    # Economic & environmental parameters — Table 4
    "C_energy_usd_kwh":   0.2913,  # diesel generation cost (fixed)
    "C_maint_pv_usd_kwh": 0.0019,  # PV maintenance
    "C_maint_bat_usd_kwh": 0.2913, # battery maintenance
    "co2_factor_kg_kwh":   0.2671, # CO2 from diesel generator
}

# Hourly PV generation profile (fraction of P_max)
# Approximated from Fig. 2, NASA POWER data for Capurganá
PV_PROFILE_PU = [
    0.00, 0.00, 0.00, 0.00, 0.00, 0.03,   # h1-6
    0.10, 0.32, 0.58, 0.78, 0.90, 0.97,   # h7-12
    1.00, 0.96, 0.85, 0.66, 0.40, 0.14,   # h13-18
    0.03, 0.00, 0.00, 0.00, 0.00, 0.00,   # h19-24
]

# Hourly demand profile (fraction of peak load)
# Capurganá shows pronounced midday dip (hot climate, siesta pattern)
DEMAND_PROFILE_PU = [
    0.82, 0.80, 0.78, 0.77, 0.78, 0.82,   # h1-6
    0.88, 0.92, 0.90, 0.80, 0.70, 0.62,   # h7-12
    0.58, 0.55, 0.58, 0.64, 0.72, 0.82,   # h13-18
    0.90, 0.92, 0.90, 0.88, 0.86, 0.84,   # h19-24
]

# Standalone: fixed diesel cost (no variable tariff)
# COST_PROFILE_PU is flat 1.0 (no time-of-use pricing)
COST_PROFILE_PU = [1.0] * 24
