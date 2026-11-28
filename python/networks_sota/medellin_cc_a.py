# Variante A (CC 2024 literal): PV en 13, 25, 30; baterías por energía (kWh) con t = 5, 4, 4 h.
# Perfiles de results_v2/E8/perfiles_cc_digitalizados.csv (variante A, vectorial, CC2024 Fig. 3).
from networks_sota import build_network

NETWORK = build_network(
    "medellin_cc_a",
    pv_generators=[(13, 1125), (25, 1320), (30, 999)],
    # (node, type, P_rated_kw = C/t, t_charge_h, t_discharge_h): 2000/5, 1000/4, 1500/4 kWh
    batteries=[(6, "C", 400, 5, 5), (14, "A", 250, 4, 4), (31, "B", 375, 4, 4)],
)

PV_PROFILE_PU = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0454, 0.1842, 0.341, 0.4816, 0.5737, 0.6257, 0.6181,
                 0.5572, 0.4524, 0.3205, 0.1769, 0.0507, 0.0005, 0.0, 0.0, 0.0, 0.0, 0.0]
DEMAND_PROFILE_PU = [0.6551, 0.6301, 0.6156, 0.6158, 0.6446, 0.6989, 0.7342, 0.7935, 0.8433, 0.8762,
                     0.917, 0.9459, 0.9439, 0.9313, 0.9254, 0.9226, 0.9081, 0.8886, 0.9462, 0.9562,
                     0.9155, 0.8478, 0.7683, 0.703]
COST_PROFILE_PU = [0.8011, 0.748, 0.7348, 0.748, 0.7851, 0.8674, 0.9337, 0.9576, 0.9416, 0.9655, 0.9642,
                   0.9629, 0.9549, 0.947, 0.9523, 0.9549, 0.9947, 1.0, 0.9735, 0.9576, 0.9151, 0.8621,
                   0.7772, 0.7135]
