"""t01: extrae los perfiles horarios de las Figs. 2 y 3 de Montano et al. 2024
(J. Energy Storage 96, 112708), pagina 10 del PDF, directamente de las polilineas
vectoriales (formularios Im4 = Fig. 2, Im5 = Fig. 3). Requiere pypdf; ejecutar con -I.

Calibracion (ticks de los ejes, trazos grises del propio dibujo):
  X: primer y ultimo tick del eje inferior = hora 1 y 24.
  Fig. 2: marco inferior = 0, marco superior = 100 (11 ticks cada 10).
  Fig. 3: primer tick = 0.7; tick 7 (y=100.58, donde toca la curva en su pico) = 1.0.
Salida: results_v2/E0/perfiles_montano2024_fig2_fig3.csv (PV y demanda en fraccion 0-1).
"""
import csv
import pathlib
import numpy as np
import pypdf

RAIZ = pathlib.Path(__file__).resolve().parents[1]
PDF = RAIZ / "refs" / "Montano2024_JES_112708.pdf"
OUT = RAIZ / "results_v2" / "E0" / "perfiles_montano2024_fig2_fig3.csv"


def parse(d):
    """Devuelve [(op, rg, RG, lw, [(x,y),...])] con la CTM aplicada."""
    toks = d.split()
    ctm = (1, 0, 0, 1, 0, 0)
    stack, args, paths, cur, RG = [], [], [], [], None

    def ap(m, x, y):
        return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])

    def mul(a, b):
        return (a[0]*b[0]+a[1]*b[2], a[0]*b[1]+a[1]*b[3], a[2]*b[0]+a[3]*b[2],
                a[2]*b[1]+a[3]*b[3], a[4]*b[0]+a[5]*b[2]+b[4], a[4]*b[1]+a[5]*b[3]+b[5])
    for t in toks:
        if t == 'q':
            stack.append((ctm, RG))
        elif t == 'Q':
            ctm, RG = stack.pop()
        elif t == 'cm':
            ctm = mul(tuple(map(float, args[-6:])), ctm)
        elif t == 'RG':
            RG = tuple(args[-3:])
        elif t in ('m', 'l'):
            cur.append(ap(ctm, *map(float, args[-2:])))
        elif t == 're':
            x, y, w, h = map(float, args[-4:])
            cur += [ap(ctm, x, y), ap(ctm, x + w, y + h)]
        elif t == 'c':
            cur.append(ap(ctm, *map(float, args[-2:])))
        elif t in ('S', 'f', 'B', 'f*', 's', 'n'):
            if t == 'S':
                paths.append((RG, cur))
            cur = []
        if t in ('m', 'l', 're', 'c', 'cm', 'rg', 'RG', 'w', 'q', 'Q', 'S', 'f', 'n', 'h',
                 'W', 'i', 'gs', 'd', 'J', 'j', 'M', 'BDC', 'EMC', 'f*', 'B', 's'):
            args = []
        else:
            args.append(t)
    return paths


GRIS = ('.149', '.149', '.149')
AZUL, ROJO, VERDE = ('0', '0', '1'), ('1', '0', '0'), ('.46667', '.67451', '.18823')


def figura(page, nombre):
    d = page['/Resources']['/XObject'][nombre].get_object().get_data().decode('latin1')
    P = parse(d)
    gris = [c for rg, c in P if rg == GRIS and len(c) == 2]
    # ticks x: segmentos verticales cortos; hora 1 y 24 = x min y max
    xs = sorted({round(c[0][0], 2) for c in gris if abs(c[0][0] - c[1][0]) < 0.01})
    x0, x1 = xs[0], xs[-1]
    curvas = [(rg, c) for rg, c in P if rg != GRIS and len(c) > 2]
    return gris, (x0, x1), curvas


def a_horas(c, x0, x1, ycal):
    x = np.array([p[0] for p in c])
    y = np.array([ycal(p[1]) for p in c])
    h = 1 + 23 * (x - x0) / (x1 - x0)
    return np.interp(np.arange(1, 25), h, y), h


def main():
    page = pypdf.PdfReader(str(PDF)).pages[9]
    cols = {}
    # Fig. 2: dos paneles; el marco (lineas horizontales grises largas) da 0 y 100
    gris, (x0, x1), curvas = figura(page, '/Im4')
    horiz = sorted({round(c[0][1], 2) for c in gris
                    if abs(c[0][1] - c[1][1]) < 0.01 and abs(c[0][0] - c[1][0]) > 100})
    panel = {'pv': (horiz[2], horiz[3]), 'dem': (horiz[0], horiz[1])}  # (y0, y100)
    for rg, c in curvas:
        ymed = np.mean([p[1] for p in c])
        nom = 'pv' if ymed > horiz[1] else 'dem'
        y0, y100 = panel[nom]
        suf = 'medellin' if rg == AZUL else 'capurgana'
        v, h = a_horas(c, x0, x1, lambda y: 100 * (y - y0) / (y100 - y0))
        cols[f'{nom}_{suf}'] = v
        print(nom, suf, 'vertices:', len(c), 'horas de vertice:', np.round(h, 2).tolist())
    # Fig. 3
    gris, (x0, x1), curvas = figura(page, '/Im5')
    ticks_y = sorted({round(c[0][1], 2) for c in gris
                      if abs(c[0][1] - c[1][1]) < 0.01 and abs(c[0][0] - c[1][0]) < 5
                      and c[0][0] < 30})
    ty0, ty1 = ticks_y[0], ticks_y[-1]  # 0.7 y 1.0 (ver docstring)
    rg, c = [(rg, c) for rg, c in curvas if rg == VERDE][0]
    v, h = a_horas(c, x0, x1, lambda y: 0.7 + 0.3 * (y - ty0) / (ty1 - ty0))
    cols['costo_var'] = v
    print('costo vertices:', len(c), 'horas:', np.round(h, 2).tolist())

    OUT.parent.mkdir(parents=True, exist_ok=True)
    nombres = ['pv_medellin', 'pv_capurgana', 'dem_medellin', 'dem_capurgana']
    with open(OUT, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['hora'] + nombres + ['costo_var', 'metodo'])
        for i in range(24):
            w.writerow([i + 1] + [f'{cols[n][i] / 100:.4f}' for n in nombres]
                       + [f'{cols["costo_var"][i]:.4f}', 'vectorial'])
    for n in nombres + ['costo_var']:
        s = cols[n] / (1 if n == 'costo_var' else 100)
        print(f'{n}: max {s.max():.4f} en h={s.argmax() + 1}, suma {s.sum():.4f}')


if __name__ == '__main__':
    main()
