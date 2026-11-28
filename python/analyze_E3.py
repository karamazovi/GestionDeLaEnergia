"""analyze_E3.py: analisis estadistico del factorial algoritmo x operador (E3).
Uso: python python\\analyze_E3.py --exp E3 --network all
Lee results_v2/<exp>/<red>/*_meta.json (+ _F/_G) y escribe en results_v2/<exp>/:
  units_<red>.csv    una fila por unidad (hv, hv_rel, igd_plus, n_factibles, frac_factible, tiempo)
  summary_<red>.csv  por configuracion (algo, op): media, desv, mediana, IQR + n_semillas
  stats_<red>.csv    Friedman (bloques = semilla), rangos medios, Wilcoxon+Holm y A12 contra la mejor
  anova_<red>.csv    ANOVA 2 vias algo x op sobre hv con Aligned Rank Transform
HV: factibles (G<=1e-9), normalizados con results_v2/norm/<red>_final.csv, filtrados a <1.1, ref 1.1.
Procesa lo que haya (E3 puede estar en curso); cada CSV lleva n_semillas."""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
R2 = os.path.join(ROOT, "results_v2")
OF = ["OF1", "OF2", "OF3", "OF4"]
HV_REF = 1.1
NETS = ["medellin", "capurgana"]


def hv_of(F, G, ideal, nadir):
    """HV (ref 1.1) de las soluciones factibles normalizadas y filtradas a < 1.1."""
    from pymoo.indicators.hv import HV
    F = np.asarray(F, float)
    ok = (np.asarray(G, float) <= 1e-9).all(axis=1) if G is not None else np.ones(len(F), bool)
    Fn = (F[ok] - ideal) / (nadir - ideal)
    Fn = Fn[(Fn < HV_REF).all(axis=1)]
    return float(HV(ref_point=np.full(F.shape[1], HV_REF))(Fn)) if len(Fn) else 0.0


def a12(x, y):
    """Vargha-Delaney: P(x > y) + 0.5 P(x = y)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    d = x[:, None] - y[None, :]
    return float(((d > 0).sum() + 0.5 * (d == 0).sum()) / d.size)


def holm(p):
    """Ajuste de Holm: monotono, conserva el orden y nunca baja de p."""
    p = np.asarray(p, float)
    m = len(p)
    o = np.argsort(p, kind="stable")
    adj = np.maximum.accumulate((m - np.arange(m)) * p[o])
    out = np.empty(m)
    out[o] = np.minimum(adj, 1.0)
    return out


def art_anova(df, y="y", a="a", b="b"):
    """ANOVA 2 vias con Aligned Rank Transform (Wobbrock 2011), diseno balanceado con replicas.
    Devuelve DataFrame efecto, F, gl, gl_res, p, eta2p."""
    import statsmodels.api as sm
    from statsmodels.formula.api import ols
    d = df[[y, a, b]].copy()
    g = d[y].mean()
    cell = d.groupby([a, b])[y].transform("mean")
    ma = d.groupby(a)[y].transform("mean")
    mb = d.groupby(b)[y].transform("mean")
    res = d[y] - cell
    eff = {a: ma - g, b: mb - g, f"{a}:{b}": cell - ma - mb + g}
    rows = []
    for name, e in eff.items():
        d["r"] = stats.rankdata(res + e)
        mod = ols(f"r ~ C({a}, Sum) * C({b}, Sum)", d).fit()
        tab = sm.stats.anova_lm(mod, typ=3)
        key = {a: f"C({a}, Sum)", b: f"C({b}, Sum)", f"{a}:{b}": f"C({a}, Sum):C({b}, Sum)"}[name]
        ss, dfn, F, p = tab.loc[key, ["sum_sq", "df", "F", "PR(>F)"]]
        ssr, dfr = tab.loc["Residual", ["sum_sq", "df"]]
        rows.append(dict(efecto=name, F=F, gl=dfn, gl_res=dfr, p=p, eta2_parcial=ss / (ss + ssr)))
    return pd.DataFrame(rows)


def load_units(red, exp):
    d = os.path.join(R2, exp, red)
    nz = pd.read_csv(os.path.join(R2, "norm", f"{red}_final.csv")).set_index("tipo")
    ideal, nadir = nz.loc["ideal", OF].to_numpy(float), nz.loc["nadir", OF].to_numpy(float)
    ex = pd.read_csv(os.path.join(R2, "E2", red, "exact_front.csv"))[OF].to_numpy(float)
    hv_ex = float(pd.read_csv(os.path.join(R2, "E2", red, "metricas.csv")).loc[0, "hv_exacto"])
    pf = (ex - ideal) / (nadir - ideal)
    from pymoo.indicators.igd_plus import IGDPlus
    igd = IGDPlus(pf)
    rows = []
    for fm in sorted(glob.glob(os.path.join(d, "*_meta.json"))):
        b = fm[:-len("_meta.json")]
        try:
            meta = json.load(open(fm, encoding="utf-8"))
            F = pd.read_csv(b + "_F.csv").to_numpy(float)
            G = pd.read_csv(b + "_G.csv").to_numpy(float)
        except Exception:
            continue  # unidad a medio escribir
        ok = (G <= 1e-9).all(axis=1)
        Fn = (F[ok] - ideal) / (nadir - ideal)
        hv = hv_of(F, G, ideal, nadir)
        rows.append(dict(red=red, algo=meta["algo"], op=meta["op"], seed=int(meta["seed"]), hv=hv,
                         hv_rel=hv / hv_ex, igd_plus=float(igd(Fn)) if len(Fn) else np.nan,
                         n_factibles=int(ok.sum()), frac_factible=float(ok.mean()) if len(ok) else 0.0,
                         tiempo=meta.get("tiempo_s", np.nan)))
    return pd.DataFrame(rows)


def summary(u):
    def iqr(x):
        return x.quantile(.75) - x.quantile(.25)
    out = u.groupby(["algo", "op"]).agg(n_semillas=("seed", "nunique"))
    for c in ["hv", "hv_rel", "igd_plus", "tiempo"]:
        g = u.groupby(["algo", "op"])[c]
        out[f"{c}_media"], out[f"{c}_std"] = g.mean(), g.std()
        out[f"{c}_mediana"], out[f"{c}_iqr"] = g.median(), g.apply(iqr)
    return out.reset_index()


def stats_table(u):
    """Friedman sobre configuraciones con las semillas comunes; Wilcoxon+Holm y A12 contra la mejor."""
    u = u.assign(cfg=u.algo + "_" + u.op)
    W = u.pivot_table(index="seed", columns="cfg", values="hv").dropna()
    n_all = u.seed.nunique()
    if W.shape[1] < 2 or len(W) < 2:
        return pd.DataFrame([dict(nota="datos insuficientes", n_semillas_comunes=len(W), n_config=W.shape[1])])
    k = W.shape[1]
    fr = stats.friedmanchisquare(*[W[c] for c in W]) if k >= 3 else (np.nan, np.nan)
    rk = W.rank(axis=1, ascending=False).mean()
    best = W.mean().idxmax()
    rows = []
    for c in W:
        if c == best:
            w = np.nan
        else:
            dd = W[c] - W[best]
            w = np.nan if (dd == 0).all() else stats.wilcoxon(W[c], W[best]).pvalue
        rows.append(dict(cfg=c, rango_medio=rk[c], hv_media=W[c].mean(), es_mejor=c == best,
                         wilcoxon_p=w, a12_vs_mejor=0.5 if c == best else a12(W[c], W[best])))
    t = pd.DataFrame(rows)
    m = t.wilcoxon_p.notna()
    t["wilcoxon_p_holm"] = np.nan
    t.loc[m, "wilcoxon_p_holm"] = holm(t.loc[m, "wilcoxon_p"].to_numpy())
    t["friedman_chi2"], t["friedman_p"] = fr[0], fr[1]
    t["n_semillas_comunes"], t["n_semillas_total"], t["n_config"] = len(W), n_all, k
    return t.sort_values("rango_medio").reset_index(drop=True)


def anova_table(u):
    both = u.groupby("algo").op.nunique()
    algos = both[both >= 2].index
    d = u[u.algo.isin(algos)]
    if len(algos) < 2 or d.op.nunique() < 2:
        return pd.DataFrame([dict(nota="datos insuficientes", n_semillas=0)])
    W = d.assign(cfg=d.algo + "|" + d.op).pivot_table(index="seed", columns="cfg", values="hv").dropna()
    L = W.reset_index().melt(id_vars="seed", var_name="cfg", value_name="y")
    L[["a", "b"]] = L.cfg.str.split("|", expand=True)
    if len(W) < 2:
        return pd.DataFrame([dict(nota="datos insuficientes", n_semillas=len(W))])
    t = art_anova(L)
    t["n_semillas"], t["algos"] = len(W), ",".join(algos)
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="E3")
    ap.add_argument("--network", default="all")
    a = ap.parse_args()
    for red in (NETS if a.network == "all" else [a.network]):
        u = load_units(red, a.exp)
        out = os.path.join(R2, a.exp)
        if u.empty:
            print(f"[{red}] sin unidades")
            continue
        u.to_csv(os.path.join(out, f"units_{red}.csv"), index=False)
        s = summary(u)
        s.to_csv(os.path.join(out, f"summary_{red}.csv"), index=False)
        st = stats_table(u)
        st.to_csv(os.path.join(out, f"stats_{red}.csv"), index=False)
        an = anova_table(u)
        an.to_csv(os.path.join(out, f"anova_{red}.csv"), index=False)
        print(f"== {red}: {len(u)} unidades, {u.seed.nunique()} semillas distintas")
        print(s[["algo", "op", "n_semillas", "hv_media", "hv_rel_media", "igd_plus_media"]].round(4).to_string(index=False))
        if "friedman_p" in st:
            print(f"Friedman chi2={st.friedman_chi2[0]:.3f} p={st.friedman_p[0]:.3g} "
                  f"(semillas comunes {st.n_semillas_comunes[0]}, configs {st.n_config[0]})")
        print(an.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
