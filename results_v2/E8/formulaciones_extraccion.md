# T09 / E8 — Formulaciones de Cortés-Caicedo 2024 y 2025 (extracción del 25-nov-2026)

Extraída de `refs/CortesCaicedo2024_JES_112550.pdf` y `refs/CortesCaicedo2025_JES_115430.pdf` por un agente lector, sobre las imágenes de las páginas. **Pendiente de verificar contra el PDF** antes de usar cualquier número en el manuscrito (T14). Las fórmulas con subíndices poco legibles van marcadas como «lectura».

## Comunes a ambos
- **Red:** DC de 33 nodos (Medellín), conectada a la red, 12.66 kV, base de 100 kVA. Datos de **Grisales-Noreña 2023** (doi 10.1016/j.est.2023.107240), **no** de Montano 2024 (doi 10.1016/j.est.2024.112708, que no aparece en ninguno de los dos). Sin red aislada (Capurganá).
- **Objetivos (2):**
  - OF1 = costo = compra en la subestación + mantenimiento de PV y **de baterías** (C_MB·P_B; Ec. 4 en ambos).
  - OF2 = pérdidas.
  - Horizonte de 24 h, Δt = 1 h.
  - Sin CO₂ (lo dejan como trabajo futuro) y sin degradación.
- **Batería:**
  - SoC entre 10 % y 90 %; **SoC inicial = final = 50 % fijo**.
  - Modelo lineal SOC(t) = SOC(t−1) − φ·P_B·Δt, con φ = 1/C (lectura); sin eficiencia reportada.
  - Codifican 24 valores de SoC por batería; 72 variables.
- **Restricciones de red:** V ±10 % e I ≤ I_max **por penalización**, FF = OF + β·PF con β = 1000 (2024 Ecs. 20–21; 2025 Ecs. 18–19).
- **Perfiles:** PV, demanda y precio solo como figuras. El precio en 2025 solo aparece en el texto, como % del máximo. Los valores de C_CG, C_MDG y C_MB **no se reportan**: remiten a Grisales 2023.
- **Corridas:** 100 independientes. Hardware: MATLAB R2022a, i9-11900, 64 GB.

## Datos de red (2024 Tabla 2 p.7; 2025 Tabla 1 p.8), 32 líneas en orden
- **R (Ω):** 0.0922, 0.4930, 0.3660, 0.3811, 0.8190, 0.1872, 1.7114, 1.0300, 1.0400, 0.1966, 0.3744, 1.4680, 0.5416, 0.5910, 0.7463, 1.2890, 0.7320, 0.1640, 1.5042, 0.4095, 0.7089, 0.4512, 0.8980, 0.8960, 0.2030, 0.2842, 1.0590, 0.8042, 0.5075, 0.9744, 0.3105, 0.3410
- **P_i (kW), idéntica en 2024 y 2025** (verificado contra las imágenes de 2024 p.7 y 2025 p.8): 100, 90, 120, 60, 60, 200, 200, 60, 60, 45, 60, 60, 120, 60, 60, 60, 90, 90, 90, 90, 90, 90, 420, 420, 60, 60, 60, 120, 200, 150, 210, 60.
- **I_max (A), idéntica en 2024 y 2025** (verificado): 385, 355, 240, 240, 240, 110, 85, 70, 70, 55, 55, 55, 40, 25, 20, 20, 20, 40, 25, 20, 20, 85, 85, 40, 125, 110, 110, 110, 95, 55, 30, 20. La lectura automática había cruzado los valores de la línea 13 (P = 60 e I = 120 en 2024); en las dos tablas es P = 120 kW e I_max = 40 A.
- **PV:** 1125, 1320 y 999 kW en los nodos **13** (2024) o **12** (2025), 25 y 30.
- **Baterías:**
  - 2024 (Tabla 1): nodo 6, tipo C, 2000 kWh, 5 h/5 h; nodo 14, tipo A, 1000 kWh, 4 h/4 h; nodo 31, tipo B, 1500 kWh, 4 h/4 h.
  - 2025 (p.8): «rated power» de 2000, 1500 y 1000 kW en los nodos 6, 14 y 31. Inconsistente con 2024.

## Algoritmos y presupuesto
| Trabajo | Algoritmo | Parámetros (literal) | Evaluaciones nominales N·t_max |
|---|---|---|---|
| 2024 | MOPSO | N=93, t_max=981, C1=1.0507, C2=1.5382, W 0.6875/0.0889, N_grid=45, N_rep=100 | 91 233 |
| 2024 | MOALO | N=100, t_max=1000, N_rep=100 | 100 000 |
| 2025 | NSGA-II | N=99, t_max=1000, P_c=0.6058, P_m=0.0456, M_i=0.0829, N_rep=99 | 99 000 |

## Resultados reportados (literal)
**2024, Tabla 5 (p.10), y 2025, Tabla 4 (p.11):** mejor, media, desviación estándar % y tiempo.

| Método | Costo mín (USD) | Costo medio | DE % | Pérdidas mín (kWh) | Pérdidas medias | DE % | Tiempo (s) |
|---|---|---|---|---|---|---|---|
| MOALO | 6793.0884 | 6806.9781 | 0.0784 | 1296.3247 | 1314.2221 | 0.6706 | 201.4363 |
| MOPSO | 6776.2520 | 6797.9576 | 0.1401 | 1293.1732 | 1326.6055 | 1.1765 | 33.6964 |
| NSGA-II (2025) | 6773.9027 | 6793.2702 | 0.0677 | 1282.8240 | 1304.0030 | 0.5705 | 89.6648 |

**Caso base** (sin baterías): costo 6865.0130 USD; pérdidas 1357.8724 kWh.

**2025, Tabla 3:** puntos A, B y C del frente.
- NSGA-II: A = 6851.2594 / 1258.7924; B = 6803.5274 / 1295.2462; C = 6773.1551 / 1378.2148.
- MOPSO: A = 6831.3586 / 1282.1532; B = 6808.4824 / 1305.5722; C = 6801.5734 / 1330.3520.
- MOALO: A = 6831.3875 / 1287.6348; B = 6820.1180 / 1298.1673; C = 6811.6183 / 1324.5104.

No reportan HV ni ninguna otra métrica de frente.

## Inconsistencias detectadas en las fuentes (para T09, con tacto)
- 2025 reutiliza las cifras de MOPSO y MOALO de 2024.
- 2025, p.11: dice que NSGA-II mejora a MOALO en 19.1053 USD y a MOPSO en 2.9212 USD. Con su Tabla 4, las diferencias son 19.1857 y 2.3493 USD.
- 2025, Tabla 3: el punto C (6773.1551) queda por debajo del «mejor» costo de su Tabla 4 (6773.9027).
- El PV está en el nodo 13 en 2024 y en el 12 en 2025. Las baterías van en kWh en 2024 y en kW en 2025, con tamaños cruzados en los nodos 14 y 31. (La línea 13 NO difiere: era un error de lectura).
- 2024: la Ec. 20 dice «∀ i ∈ 1,2,3» aunque solo hay 2 objetivos; la p.10 menciona «+5 % y −10 %» de tensión, cuando el texto da ±10 %.

## Diferencias frente a nuestro modelo v2
| Aspecto | Cortés-Caicedo 2024/2025 | Este trabajo (v2) |
|---|---|---|
| Objetivos | costo, pérdidas | costo, pérdidas, CO₂, degradación (Wöhler + calendario) |
| SoC | 0.1–0.9, inicio y fin fijos en 0.5 | 0.2–0.9, terminal cíclico SoC₂₄ ≥ SoC₀ |
| Eficiencia | no reportada (modelo lineal φ) | η_rt = 0.95 |
| Restricciones | penalización β = 1000 | restricciones explícitas (dominancia restringida); estructurales excluidas |
| Mantenimiento de batería | incluido | excluido (el desgaste va en OF4) |
| Datos de red | Grisales 2023 (I_max mayores) | Montano 2024, con topología auditada (T01) |
| Red aislada | no | Capurganá |

## Verificación manual (25-nov-2026)
- Las tablas de red se comprobaron contra las imágenes de página (2024 p.7 y 2025 p.8).
- La topología de la Fig. 2 (2024) y la Fig. 7 (2025) muestra 19 colgando de 2, 23 de 3 y 26 de 6, igual que nuestra Medellín.
- El perfil PV de 2025 (Fig. 8) tiene un pico de ~62 % de la potencia instalada, y en 2024 el texto (p.7) dice «does not exceed 65 % during its peak hour». El `PV_PROFILE_PU` heredado de `ems_phd` tenía pico 1.0; desde el 25-nov-2026 (noche) `networks_v2` usa la extracción vectorial de Montano 2024 (pico 0.626, ver T01).
