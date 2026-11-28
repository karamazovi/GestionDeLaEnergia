"""publicar_repo_publico.py - arma el commit público (rama local `publico`) desde HEAD con una lista blanca.

El manuscrito, la carta, los revisores sugeridos, los informes y las tareas NO van a GitHub mientras el
artículo esté en revisión. El historial local completo sigue en `main`; a GitHub solo va `publico`.

    python python\\publicar_repo_publico.py          # crea el commit en la rama local `publico`
    git push origin publico:main                      # lo sube
"""
import subprocess
import sys

# ponytail: lista blanca de primer nivel; si se crea una carpeta nueva que deba ser pública, añadirla aquí
PUBLICO = {".gitignore", ".zenodo.json", "LICENSE", "README.md", "data", "docs", "ems_phd", "environment_ems-jes.yml",
           "matlab", "python", "requirements_jes.txt", "results", "results_v2", "tests"}


def git(*args, inp=None):
    return subprocess.run(["git", *args], input=inp, capture_output=True, check=True).stdout


def main():
    entradas = [e for e in git("ls-tree", "-z", "HEAD").split(b"\0") if e]
    keep = [e for e in entradas if e.split(b"\t", 1)[1].decode() in PUBLICO]
    faltan = PUBLICO - {e.split(b"\t", 1)[1].decode() for e in keep}
    assert not faltan, f"faltan en HEAD: {faltan}"
    tree = git("mktree", "-z", inp=b"\0".join(keep) + b"\0").decode().strip()
    head = git("rev-parse", "--short", "HEAD").decode().strip()
    padre = subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/heads/publico"],
                           capture_output=True).stdout.decode().strip()
    if padre and git("rev-parse", f"{padre}^{{tree}}").decode().strip() == tree:
        print("sin cambios públicos desde el último commit de `publico`")
        return padre
    args = ["commit-tree", tree, "-m", f"Versión pública (desde {head})"] + (["-p", padre] if padre else [])
    c = git(*args).decode().strip()
    git("update-ref", "refs/heads/publico", c)
    print(f"publico -> {c[:7]} ({len(keep)} entradas de primer nivel)")
    return c


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
