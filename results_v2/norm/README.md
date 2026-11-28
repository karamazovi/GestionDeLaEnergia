# Normalización (25-nov-2026, perfiles corregidos)
<red>.csv: tabla de pagos del NLP exacto (results_v2/E2/<red>/payoff_nlp.csv, reevaluada con objectives_v2), en el mismo formato que la de DE.
<red>_final.csv: ideal = mín. por columna, nadir = máx. por columna de esa tabla. Se rehace con python/t03_normalizacion_final.py cuando haya resultados de E3, por si algún MOEA cae por debajo del ideal.
La normalización por DE y el piloto con los perfiles viejos están en results_v2/_obsoleto_perfiles_ems_phd/.
