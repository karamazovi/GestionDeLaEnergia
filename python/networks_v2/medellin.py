# Urban 33-node DC microgrid — Medellín (EPM), grid-connected
# Source: Table 1, 2, 3, 4 of DOI 10.1016/j.est.2024.112708
# Topology: IEEE 33-bus structure with Medellín load/resistance data
# V_base = 12.66 kV, V_slack = 1.0 PU = 12.66 kV, P_base = 100 kW

NETWORK = {
    "name": "medellin_33",
    "type": "grid_connected",
    "slack_node": 1,
    "V_slack_kv": 12.66,
    "V_base_kv": 12.66,
    "V_min_pu": 0.9,
    "V_max_pu": 1.1,

    # (node_i, node_j, R_ij [Ω], I_max [A])
    # IEEE 33-bus topology with Medellín parameters
    "branches": [
        (1,  2,  0.0922, 320),
        (2,  3,  0.4930, 280),
        (3,  4,  0.3660, 195),
        (4,  5,  0.3811, 195),
        (5,  6,  0.8190, 195),
        (6,  7,  0.1872,  95),
        (7,  8,  1.7114,  85),
        (8,  9,  1.0300,  70),
        (9,  10, 1.0400,  70),
        (10, 11, 0.1966,  55),
        (11, 12, 0.3744,  55),
        (12, 13, 1.4680,  40),
        (13, 14, 0.5416,  40),
        (14, 15, 0.5910,  25),
        (15, 16, 0.7463,  20),
        (16, 17, 1.2890,  20),
        (17, 18, 0.7320,  20),
        # Branch from node 2
        (2,  19, 0.1640,  40),
        (19, 20, 1.5042,  25),
        (20, 21, 0.4095,  20),
        (21, 22, 0.7089,  20),
        # Branch from node 3
        (3,  23, 0.4512,  85),
        (23, 24, 0.8980,  85),
        (24, 25, 0.8960,  70),
        # Branch from node 6
        (6,  26, 0.2030, 125),
        (26, 27, 0.2842,  85),
        (27, 28, 1.0590,  70),
        (28, 29, 0.8042, 110),
        (29, 30, 0.5075,  95),
        (30, 31, 0.9744,  55),
        (31, 32, 0.3105,  30),
        (32, 33, 0.3410,  20),
    ],

    # Peak load at each node [kW] — from Table 1, column P_j
    # Index = node number (1-based); node 1 (slack) has no load
    "P_load_peak_kw": {
        1:  0,    2: 100,   3:  90,   4: 120,   5:  60,
        6:  60,   7: 200,   8: 200,   9:  60,   10:  60,
        11: 45,   12: 60,   13:  60,  14: 120,  15:  60,
        16: 60,   17: 60,   18:  90,  19:  90,  20:  90,
        21: 90,   22: 90,   23:  90,  24: 420,  25: 420,
        26: 60,   27: 60,   28:  60,  29: 120,  30: 200,
        31: 150,  32: 210,  33:  60,
    },

    # PV generators — Table 2 (grid-connected)
    # (node, P_max_kw)
    "pv_generators": [
        (12, 1125),
        (25, 1320),
        (30,  999),
    ],

    # Batteries — Table 3 (grid-connected)
    # (node, type, P_rated_kw, t_charge_h, t_discharge_h)
    "batteries": [
        (6,  "C", 2000, 5, 5),
        (14, "A", 1000, 4, 4),
        (31, "B", 1500, 4, 4),
    ],

    # Economic & environmental parameters — Table 4
    "C_energy_usd_kwh":  0.1302,   # fixed energy purchase cost
    "C_maint_pv_usd_kwh": 0.0019,  # PV maintenance
    "C_maint_bat_usd_kwh": 0.2913, # battery maintenance
    "co2_factor_kg_kwh":  0.1644,  # CO2 emission factor (grid)
}

# Perfil PV horario (fracción de P_max). Extraído del contenido vectorial de Montano 2024 (doi:10.1016/j.est.2024.112708), p. 10, Fig. 2 (arriba);
# T01, 25-nov-2026: results_v2/E0/perfiles_montano2024_fig2_fig3.csv (python/t01_extraer_perfiles.py).
# Índice 0 = h1 de la figura.
PV_PROFILE_PU = [
    0.0000, 0.0000, 0.0000, 0.0000, 0.0000, 0.0000,   # h1-6
    0.0455, 0.1843, 0.3411, 0.4816, 0.5738, 0.6257,   # h7-12
    0.6181, 0.5571, 0.4523, 0.3205, 0.1769, 0.0507,   # h13-18
    0.0005, 0.0000, 0.0000, 0.0000, 0.0000, 0.0000,   # h19-24
]

# Perfil de demanda horario (fracción del pico). Extraído del contenido vectorial de Montano 2024 (doi:10.1016/j.est.2024.112708), p. 10, Fig. 2 (abajo);
# T01, 25-nov-2026: results_v2/E0/perfiles_montano2024_fig2_fig3.csv (python/t01_extraer_perfiles.py).
# Índice 0 = h1 de la figura.
DEMAND_PROFILE_PU = [
    0.6551, 0.6302, 0.6156, 0.6158, 0.6446, 0.6989,   # h1-6
    0.7342, 0.7935, 0.8433, 0.8762, 0.9170, 0.9459,   # h7-12
    0.9439, 0.9313, 0.9254, 0.9226, 0.9080, 0.8886,   # h13-18
    0.9462, 0.9561, 0.9155, 0.8477, 0.7682, 0.7030,   # h19-24
]

# Costo variable de la energía (fracción de C_energy). Extraído del contenido vectorial de Montano 2024 (doi:10.1016/j.est.2024.112708), p. 10, Fig. 3;
# T01, 25-nov-2026: results_v2/E0/perfiles_montano2024_fig2_fig3.csv (python/t01_extraer_perfiles.py).
# Índice 0 = h1 de la figura.
COST_PROFILE_PU = [
    0.8011, 0.7611, 0.7480, 0.7348, 0.7480, 0.7851,   # h1-6
    0.8674, 0.9337, 0.9575, 0.9416, 0.9655, 0.9628,   # h7-12
    0.9549, 0.9469, 0.9522, 0.9549, 0.9947, 1.0000,   # h13-18
    0.9735, 0.9576, 0.9151, 0.8621, 0.7772, 0.7135,   # h19-24
]

# T01 (25-nov-2026): sobrecorrientes estructurales con despacho cero (exportación del PV del nodo 25;
# no hay batería aguas abajo de la rama, así que ningún despacho las alivia). Rama -> horas (índice 0..23).
# Fuente: results_v2/E0/factibilidad_base_medellin.csv. Tratamiento: ModelConfig(current_limit="base_case").
# T01, actualizado el 25-nov-2026 tras corregir los perfiles (Fig. 2/3 de Montano 2024): con despacho cero
# NO hay sobrecorrientes; las que aparecían con los perfiles heredados de ems_phd (PV con pico 1.0) eran un
# artefacto. Fuente: results_v2/E0/factibilidad_base_<red>.csv. current_limit='base_case' equivale a 'strict'.
STRUCTURAL_OVERCURRENT = {}
