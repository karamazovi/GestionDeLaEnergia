# How far are multi-objective metaheuristics from an exact Pareto front? Degradation-aware battery scheduling in DC microgrids

Code, data and results for a manuscript submitted to the *Journal of Energy Storage* by J. Mena Palomeque (IU Digital de Antioquia), J. E. Zabala Daza (ITM) and J. Gomez Pemberty (IU Digital de Antioquia).

The study schedules three batteries over 24 h in two Colombian DC microgrids: Medellín (33 nodes, grid-connected) and Capurganá (27 nodes, isolated, with diesel). It uses four objectives: cost, losses, CO₂ emissions and rainflow–Wöhler ageing. An exact reference front, obtained with the ε-constraint method in IPOPT and certified by an SOCP DistFlow relaxation, is used to measure the gap of 13 configurations of seven multi-objective metaheuristics.

## Layout

| Path | Content |
|---|---|
| `python/objectives_v2.py`, `ems_problem_v2.py` | The model: DC power flow, SoC with terminal condition, rainflow–Wöhler and calendar ageing, explicit constraints |
| `python/networks_v2/` | Network data used in the paper (audited in T01) |
| `ems_phd/` | Shared power-flow, battery and original network modules (copy of the thesis code; a test keeps it identical) |
| `python/exact_front.py` | ε-constraint exact front and SOCP certificate (E2) |
| `python/run_v2.py`, `tune_v2.py` | Metaheuristic runs (E3 factorial, E4 tuned) and Optuna tuning |
| `python/t0*_*.py`, `t1*_*.py` | One script per task/experiment (see below) |
| `python/t12_figuras.py`, `t12_tablas.py`, `t15_resumen_grafico_v2.py` | Every figure and table of the paper, built only from `results_v2/` |
| `python/check_numbers.py` | Traces every number in the manuscript to a result file (needs the manuscript, which is not in this repository) |
| `results_v2/` | All results used in the paper (Pareto sets, metrics, statistics) |
| `tests/` | Acceptance tests (pytest) |
| `results/` | Earlier version of the study. **Superseded**: the v1 model had no terminal SoC and no constraint penalties (see `python/diagnostico_modelo.py`); nothing in it is used in the paper |

## Experiments

| Exp. | Paper section | Script | Results |
|---|---|---|---|
| E0 | Test systems | `t01_auditoria.py` | `results_v2/E0` |
| E1b | Storage-model effect | `t17_modelo_v2.py` | `results_v2/E1b` |
| E2 | Exact front | `exact_front.py`, `t04_*.py` | `results_v2/E2` |
| E3 | Factorial algorithm × operator, 30 seeds | `run_v2.py --exp E3`, `analyze_E3.py` | `results_v2/E3` |
| E4 | Tuned configurations | `tune_v2.py`, `t06_*.py` | `results_v2/E4` |
| E5 | Objective redundancy | `t07_redundancia.py` | `results_v2/E5` |
| E6 | Year of typical days (NASA POWER) | `t08_dias_tipo.py`, `t08_anual_v2.py` | `results_v2/E6` |
| E8 | Comparison with published bi-objective results | `t09_sota.py`, `t14_sota_extremos_v2.py` | `results_v2/E8` |
| E9 | Scaling to 6 and 9 batteries | `t11_escala_v2.py` | `results_v2/E9` |
| E10 | Convergence up to 300 000 evaluations | `t16_convergencia_v2.py`, `t16_cobertura_v2.py` | `results_v2/E10` |
| E11 | Sensitivity to battery parameters | `t18_sensibilidad_v2.py` | `results_v2/E11` |

Seeds are `42*run + 7`; the standard budget is 60 000 evaluations (population 200 × 300 generations).

## Reproducing

```bash
conda env create -f environment_ems-jes.yml
conda activate ems-jes
python -m pytest tests -q                      # acceptance tests
python python/run_v2.py --exp E3 --network all --runs 30 --workers 8   # long: hours
python python/t12_figuras.py && python python/t12_tablas.py            # figures and tables from results_v2 (written to JES_submission/)
```

Runs save one file per (algorithm, operator, network, seed) and skip existing files, so an interrupted run resumes where it stopped. The figure scripts only read `results_v2/`, so they reproduce the figures without re-running the experiments. The manuscript itself is not included while it is under review.

Network data come from Montano et al., *J. Energy Storage* 96 (2024) 112708, doi:10.1016/j.est.2024.112708. Irradiance profiles: NASA POWER (`data/nasa_power/`).

## License

Code: MIT (see `LICENSE`). Data and results (`results_v2/`, `data/`): CC BY 4.0.
