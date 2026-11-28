"""t15_paquete_v2.py - T15: arma el paquete plano para Editorial Manager (JES) y lo comprueba.

Editorial Manager no conserva subcarpetas, así que todo va a una sola carpeta y las rutas
`figures/` y `tables/` del .tex se quitan. Después se compila la copia para probar que está completa.

    python python\\t15_paquete_v2.py
Salida: JES_submission\\envio\\ (archivos sueltos) y JES_submission\\envio_JES.zip
"""
import os
import re
import shutil
import subprocess
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUB = os.path.join(ROOT, "JES_submission")
OUT = os.path.join(SUB, "envio")


def revisar_highlights(path):
    """Guía de JES: 3-5 viñetas de 85 caracteres como máximo (espacios incluidos)."""
    with open(path, encoding="utf-8") as f:
        vin = [ln.strip().lstrip("•").strip() for ln in f if ln.strip().startswith("•")]
    assert 3 <= len(vin) <= 5, f"{len(vin)} viñetas"
    largas = [(len(v), v) for v in vin if len(v) > 85]
    assert not largas, largas
    return [len(v) for v in vin]


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    with open(os.path.join(SUB, "manuscript_JES.tex"), encoding="utf-8") as f:
        tex = f.read()
    figs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{figures/([^}]+)\}", tex)
    tabs = re.findall(r"\\input\{tables/([^}]+)\}", tex)
    tex = tex.replace("{figures/", "{").replace("\\input{tables/", "\\input{")
    with open(os.path.join(OUT, "manuscript_JES.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write(tex)
    for fig in figs:
        shutil.copy2(os.path.join(SUB, "figures", fig), OUT)
    shutil.copy2(os.path.join(SUB, "figures", "graphical_abstract.png"), OUT)   # EM pide el GA aparte como imagen
    for t in tabs:
        shutil.copy2(os.path.join(SUB, "tables", t + ".tex"), OUT)
    for extra in ("references_jes.bib", "highlights.txt"):
        shutil.copy2(os.path.join(SUB, extra), OUT)
    shutil.copy2(os.path.join(SUB, "cover_letter.md"), os.path.join(OUT, "cover_letter.txt"))
    print("highlights:", revisar_highlights(os.path.join(OUT, "highlights.txt")))

    # la copia plana tiene que compilar sola; el .bbl resultante también se entrega
    r = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "manuscript_JES.tex"],
                       cwd=OUT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:]
    with open(os.path.join(OUT, "manuscript_JES.log"), encoding="latin-1") as f:
        log = f.read()
    assert "undefined" not in log.lower().replace("undefined control", ""), "referencias indefinidas"
    assert "Overfull" not in log, "hay cajas overfull"
    for ext in ("aux", "blg", "fdb_latexmk", "fls", "log", "out", "spl"):
        p = os.path.join(OUT, "manuscript_JES." + ext)
        if os.path.exists(p):
            os.remove(p)

    z = os.path.join(SUB, "envio_JES.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for n in sorted(os.listdir(OUT)):
            zf.write(os.path.join(OUT, n), n)
    print(f"{len(os.listdir(OUT))} archivos en {OUT}; {z}")
    return sorted(os.listdir(OUT))


if __name__ == "__main__":
    main()
