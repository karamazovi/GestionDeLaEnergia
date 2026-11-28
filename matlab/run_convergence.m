%% run_convergence.m — Validación cruzada MATLAB vs Python (NSGA-II / gamultiobj)
%
% Ejecuta gamultiobj (≡ NSGA-II) sobre los mismos casos y semillas que Python,
% compara los frentes de Pareto finales y las curvas de HV.
%
% Prerequisitos:
%   - Global Optimization Toolbox (gamultiobj)
%   - ems_phd_matlab/ en el path: power_flow_dc, build_pnet_dc,
%     simulate_soc_dc, degradation_cost_dc, medellin_data, capurgana_data
%
% Uso desde consola MATLAB:
%   cd('ruta_a/H1_comparacion_multiobjetivo/matlab')
%   run_convergence                          % medellin, 10 runs, 100 gen
%   run_convergence('capurgana', 5, 50)      % capurgana, 5 runs, 50 gen

function run_convergence(net_name, n_runs, n_gen)

if nargin < 1, net_name = 'medellin'; end
if nargin < 2, n_runs   = 10;         end
if nargin < 3, n_gen    = 100;        end

% ── Rutas ─────────────────────────────────────────────────────────────────────
script_dir  = fileparts(mfilename('fullpath'));
ems_dir     = fullfile(script_dir, '..', '..', 'ems_phd_matlab');
results_dir = fullfile(script_dir, '..', 'results', 'matlab_validation');

addpath(ems_dir);
addpath(fullfile(ems_dir, 'networks'));
if ~exist(results_dir, 'dir'), mkdir(results_dir); end

% ── Cargar red ────────────────────────────────────────────────────────────────
switch net_name
    case 'medellin'
        net = medellin_data();
    case 'capurgana'
        net = capurgana_data();
    otherwise
        error('Red desconocida: %s  (usar "medellin" o "capurgana")', net_name);
end

fprintf('\n=== Validación MATLAB — %s | %d runs | %d gen ===\n\n', ...
        net_name, n_runs, n_gen);

% ── Parámetros del problema ───────────────────────────────────────────────────
n_bat = length(net.bat_nodes);
n_var = n_bat * 24;    % 72

lb = repelem(-net.bat_Prated_kw, 24)';   % (1 × n_var) lower bound
ub = repelem( net.bat_Prated_kw, 24)';   % (1 × n_var) upper bound

% Wrapper: gamultiobj pasa X como (1, n_var), espera F como (1, 4)
obj_fn = @(X) ems_obj_row(X, net);

% ── Opciones gamultiobj ───────────────────────────────────────────────────────
opts = optimoptions('gamultiobj', ...
    'PopulationSize',    100, ...
    'MaxGenerations',    n_gen, ...
    'CrossoverFraction', 0.9, ...
    'MutationFcn',       {@mutationuniform, 1/n_var}, ...
    'ParetoFraction',    0.35, ...
    'Display',           'off', ...
    'UseParallel',       false);

% ── Loop de runs ─────────────────────────────────────────────────────────────
all_fronts  = {};
hv_raw_runs = zeros(n_runs, 1);

% Punto ref para HV (espacio original, estimado conservador)
if strcmp(net_name, 'medellin')
    ref_raw = [15000, 700, 2000, 700];
else
    ref_raw = [35000, 500, 20000, 700];
end

for run_i = 1:n_runs
    seed_val = (run_i - 1) * 42 + 7;
    rng(seed_val, 'twister');

    fprintf('  run %02d/%02d ... ', run_i, n_runs);
    t0 = tic;

    [~, F_pareto] = gamultiobj(obj_fn, n_var, [], [], [], [], lb, ub, opts);

    wall_s = toc(t0);
    n_sol  = size(F_pareto, 1);
    fprintf('%3d sol | %5.1f s\n', n_sol, wall_s);

    % Guardar frente individual
    tag = sprintf('%s_run%02d', net_name, run_i);
    writematrix(F_pareto, fullfile(results_dir, [tag '_pareto.csv']));

    all_fronts{end+1} = F_pareto;
    hv_raw_runs(run_i) = hv_montecarlo(F_pareto, ref_raw, 30000);
end

% ── Frente de referencia acumulado ───────────────────────────────────────────
PF_ref = non_dominated(vertcat(all_fronts{:}));
writematrix(PF_ref, fullfile(results_dir, [net_name '_PF_ref.csv']));

% ── HV normalizado ────────────────────────────────────────────────────────────
ideal = min(PF_ref);
nadir = max(PF_ref);
ref_n = 1.1 * ones(1, 4);

hv_norm_runs = zeros(n_runs, 1);
for run_i = 1:n_runs
    F_n = (all_fronts{run_i} - ideal) ./ max(nadir - ideal, eps);
    hv_norm_runs(run_i) = hv_montecarlo(F_n, ref_n, 30000);
end

% ── Resumen estadístico ───────────────────────────────────────────────────────
fprintf('\n--- HV normalizado (NSGA-II MATLAB, %s, %d runs) ---\n', net_name, n_runs);
fprintf('  Media:  %.6f\n', mean(hv_norm_runs));
fprintf('  Std:    %.6f\n', std(hv_norm_runs, 1));
fprintf('  CV%%:    %.2f\n', std(hv_norm_runs,1) / mean(hv_norm_runs) * 100);
fprintf('  Min:    %.6f\n', min(hv_norm_runs));
fprintf('  Max:    %.6f\n', max(hv_norm_runs));

% Exportar resumen
T = array2table([(1:n_runs)', hv_raw_runs, hv_norm_runs], ...
    'VariableNames', {'run','hv_raw','hv_norm'});
writetable(T, fullfile(results_dir, [net_name '_hv_summary.csv']));

fprintf('\n[DONE] Resultados en: %s\n\n', results_dir);
end


% ─── Wrapper fila individual para gamultiobj ──────────────────────────────────
function F_row = ems_obj_row(X_row, net)
% gamultiobj llama esta función con X_row de (1, n_var)
% ems_objectives espera X_flat como columna y retorna F como (4,1)
[F_col, ~] = ems_objectives(X_row(:), net);
F_row = F_col';    % (1,4) para gamultiobj
end


% ─── Filtro de no dominadas ───────────────────────────────────────────────────
function PF = non_dominated(F)
n = size(F, 1);
dom = false(n, 1);
for i = 1:n
    if dom(i), continue; end
    for j = 1:n
        if i == j || dom(j), continue; end
        if all(F(j,:) <= F(i,:)) && any(F(j,:) < F(i,:))
            dom(i) = true;
            break;
        end
    end
end
PF = F(~dom, :);
end


% ─── Hipervolumen Monte Carlo ────────────────────────────────────────────────
function hv = hv_montecarlo(F, ref_point, n_samples)
% Estimación Monte Carlo del hipervolumen.
% ponytail: MC con 30k muestras — error relativo ~1%. Para el artículo
%           usar implementación WFG exacta o el HV de pymoo (Python primario).
mask = all(F < ref_point, 2);
if ~any(mask)
    hv = 0;
    return;
end
F_v  = F(mask, :);
lo   = min(F_v);
hi   = ref_point;
pts  = lo + rand(n_samples, size(F,2)) .* (hi - lo);

dominated = false(n_samples, 1);
for s = 1:n_samples
    for k = 1:size(F_v, 1)
        if all(F_v(k,:) <= pts(s,:))
            dominated(s) = true;
            break;
        end
    end
end
hv = prod(hi - lo) * sum(dominated) / n_samples;
end
