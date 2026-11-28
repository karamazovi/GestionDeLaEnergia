function [F, soc_profiles] = ems_objectives(X_flat, net)
% EMS_OBJECTIVES  Calcula las 4 funciones objetivo para el EMS multiobjetivo.
%
% Usa los módulos existentes de ems_phd_matlab/:
%   build_pnet_dc, power_flow_dc, simulate_soc_dc, degradation_cost_dc
%
% Convención de signo (igual que Python):
%   X_flat(b*24 + t) > 0  →  batería b DESCARGANDO en hora t
%   X_flat(b*24 + t) < 0  →  batería b CARGANDO en hora t
%
% El struct 'net' viene de medellin_data() o capurgana_data():
%   net.bat_nodes     (n_bat × 1)  nodos de batería
%   net.bat_Prated_kw (n_bat × 1)  potencia máxima [kW]
%   net.bat_cap_kWh   (n_bat × 1)  capacidad [kWh]
%   net.pv_nodes      (n_pv × 1)   nodos PV
%   net.pv_Pmax_kw    (n_pv × 1)   potencia PV máxima [kW]
%   net.pv_profile    (1 × 24)     fracción horaria PV
%   net.demand_profile (1 × 24)    fracción horaria demanda
%   net.cost_profile  (1 × 24)     fracción horaria costo energía
%   net.C_energy_usd_kwh, C_maint_pv_usd_kwh, C_maint_bat_usd_kwh
%   net.co2_factor_kg_kwh, net.type ('grid_connected' | 'autonomous')
%
% SALIDA
%   F             (4×1)  [OF1[USD], OF2[kWh], OF3[kgCO2], OF4[USD]]
%   soc_profiles  {n_bat}  perfiles SoC de 25 puntos por batería

% ── Constantes ────────────────────────────────────────────────────────────────
SOC_INIT  = 0.50;
SOC_MIN   = 0.10;
SOC_MAX   = 0.90;
ETA       = 0.95;
eta_half  = sqrt(ETA);
C_REP     = 500000;    % USD/pack
DT        = 1.0;       % h

n_bat = length(net.bat_nodes);

% Reshape X: (n_bat × 24)
P_B = reshape(X_flat(:), 24, n_bat)';    % columnas = horas

% ── Reparación SoC (clipping) ─────────────────────────────────────────────────
P_B_rep = zeros(n_bat, 24);
soc_profiles = cell(n_bat, 1);

for b = 1:n_bat
    cap   = net.bat_cap_kWh(b);
    Prat  = net.bat_Prated_kw(b);
    soc   = zeros(1, 25);
    soc(1) = SOC_INIT;

    for t = 1:24
        P_c = max(-Prat, min(Prat, P_B(b, t)));
        s = soc(t);
        if P_c >= 0    % descarga
            max_dis = (s - SOC_MIN) * cap * eta_half;
            P_c = min(P_c, max_dis);
            s_new = s - P_c / (eta_half * cap) * DT;
        else           % carga
            max_ch = (SOC_MAX - s) * cap / eta_half;
            P_c = max(P_c, -max_ch);
            s_new = s - P_c * eta_half / cap * DT;
        end
        P_B_rep(b, t) = P_c;
        soc(t+1) = max(SOC_MIN, min(SOC_MAX, s_new));
    end
    soc_profiles{b} = soc;
end
P_B = P_B_rep;

% ── Bucle 24 horas ────────────────────────────────────────────────────────────
OF1 = 0;  OF2 = 0;  OF3 = 0;

is_grid = strcmp(net.type, 'grid_connected');
slack   = net.slack_node;

% Primer nodo hijo del slack (para leer P_slack de I_br)
first_child = net.branches(1, 2);   % rama (1,2): de nodo 1 al 2

for t = 1:24
    P_bat_t = P_B(:, t);   % (n_bat × 1) despacho hora t

    % P_net usando la función existente
    P_net = build_pnet_dc(net, t, P_bat_t);

    % Flujo de potencia DC
    [V_kv, I_br, P_loss_kw, ~, ~] = power_flow_dc(net, P_net);

    % Potencia del slack (red / diésel)
    P_slack = V_kv(slack) * I_br(slack, first_child);

    if is_grid
        P_cg = P_slack;
    else
        P_cg = max(0, P_slack);    % Capurganá: diésel ≥ 0
    end

    % OF2: pérdidas [kWh]
    OF2 = OF2 + P_loss_kw * DT;

    % OF3: emisiones [kg CO2]
    OF3 = OF3 + net.co2_factor_kg_kwh * max(0, P_cg) * DT;

    % OF1: costo
    pv_kwh_t  = sum(net.pv_Pmax_kw * net.pv_profile(t)) * DT;
    bat_kwh_t = sum(abs(P_bat_t)) * DT;
    OF1 = OF1 + net.C_energy_usd_kwh * net.cost_profile(t) * max(0, P_cg) * DT ...
               + net.C_maint_pv_usd_kwh  * pv_kwh_t ...
               + net.C_maint_bat_usd_kwh * bat_kwh_t;
end

% ── OF4: degradación (suma baterías) ─────────────────────────────────────────
OF4 = 0;
for b = 1:n_bat
    soc_24 = soc_profiles{b}(1:24)';   % columna
    OF4 = OF4 + degradation_cost_dc(soc_24, C_REP);
end

F = [OF1; OF2; OF3; OF4];
end
