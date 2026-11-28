# Rural 27-node DC microgrid — Capurganá (Chocó), standalone with diesel
# Source: Table 1, 2, 3, 4 of DOI 10.1016/j.est.2024.112708
# Regulated by IPSE (Instituto de Planificación y Promoción de Soluciones Energéticas)
# V_base = 23 kV, V_slack = 1.0 PU = 23 kV, P_base = 100 kW
# Note: P_j for branch (13,14) read as 191.25 kW (possible OCR artifact in paper)
# v2 (T01, 25-nov-2026): corregido contra Montano 2024 p. 9 (Tabla 1 y Fig. 1b) y Grisales 2023:
#   rama (10,11) -> (2,11): la Fig. 1b y Grisales cuelgan el ramal 11-16 del nodo 2; la columna
#   'Node i' de la Tabla 1 está numerada en secuencia (mismo defecto que las filas 18/22/25 de Medellín).
#   R(8,26)=3.3234 y R(26,27)=0.5261; P(26)=63.75 y P(27)=170; P(16)=255 (Tabla 1).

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
        # Main trunk: 1→2→…→10; lateral 2→11→12→13→14→15→16
        (1,  2,  0.0140, 195),
        (2,  3,  0.7463, 145),
        (3,  4,  0.4052,  85),
        (4,  5,  1.1524,  70),
        (5,  6,  0.5261,  70),
        (6,  7,  0.7127,  55),
        (7,  8,  1.6628,  55),
        (8,  9,  5.3434,  20),
        (9,  10, 2.1522,  20),
        (2,  11, 0.4052,  70),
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
        (8,  26, 3.3234,  20),
        (26, 27, 0.5261,  20),
    ],

    # Peak load at each node [kW] — from Table 1, column P_j
    "P_load_peak_kw": {
        1:  0,       2:  0,       3:   0,      4:  297.5,
        5:  0,       6:  255,     7:   0,      8:  212.5,
        9:  0,       10: 266.05,  11:  85,     12: 340,
        13: 297.5,   14: 191.25,  15:  106.25, 16: 255,
        17: 255,     18: 127.5,   19:  297.5,  20: 340,
        21: 85,      22: 106.25,  23:   55.25, 24:  69.7,
        25: 255,     26:  63.75,  27:  170,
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

# Perfil PV horario (fracción de P_max). Extraído del contenido vectorial de Montano 2024 (doi:10.1016/j.est.2024.112708), p. 10, Fig. 2 (arriba);
# T01, 25-nov-2026: results_v2/E0/perfiles_montano2024_fig2_fig3.csv (python/t01_extraer_perfiles.py).
# Índice 0 = h1 de la figura.
PV_PROFILE_PU = [
    0.0000, 0.0000, 0.0000, 0.0000, 0.0000, 0.0000,   # h1-6
    0.0278, 0.1328, 0.2663, 0.3855, 0.4737, 0.5240,   # h7-12
    0.5244, 0.5052, 0.4306, 0.3214, 0.1872, 0.0603,   # h13-18
    0.0030, 0.0000, 0.0000, 0.0000, 0.0000, 0.0000,   # h19-24
]

# Perfil de demanda horario (fracción del pico). Extraído del contenido vectorial de Montano 2024 (doi:10.1016/j.est.2024.112708), p. 10, Fig. 2 (abajo);
# T01, 25-nov-2026: results_v2/E0/perfiles_montano2024_fig2_fig3.csv (python/t01_extraer_perfiles.py).
# Índice 0 = h1 de la figura.
DEMAND_PROFILE_PU = [
    0.8457, 0.8096, 0.6279, 0.5072, 0.1022, 0.0219,   # h1-6
    0.0642, 0.1241, 0.2356, 0.5558, 0.6581, 0.7081,   # h7-12
    0.7271, 0.7305, 0.7508, 0.7679, 0.7642, 0.7809,   # h13-18
    0.8514, 0.9180, 0.9413, 0.9359, 0.9232, 0.8934,   # h19-24
]

# Standalone: fixed diesel cost (no variable tariff)
# COST_PROFILE_PU is flat 1.0 (no time-of-use pricing)
COST_PROFILE_PU = [1.0] * 24

# T01 (25-nov-2026): sobrecorrientes estructurales con despacho cero (exportación del PV del nodo 9;
# no hay batería aguas abajo de la rama, así que ningún despacho las alivia). Rama -> horas (índice 0..23).
# Fuente: results_v2/E0/factibilidad_base_capurgana.csv. Tratamiento: ModelConfig(current_limit="base_case").
# T01, actualizado el 25-nov-2026 tras corregir los perfiles (Fig. 2/3 de Montano 2024): con despacho cero
# NO hay sobrecorrientes; las que aparecían con los perfiles heredados de ems_phd (PV con pico 1.0) eran un
# artefacto. Fuente: results_v2/E0/factibilidad_base_<red>.csv. current_limit='base_case' equivale a 'strict'.
STRUCTURAL_OVERCURRENT = {}
