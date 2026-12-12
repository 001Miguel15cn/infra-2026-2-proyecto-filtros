#!/usr/bin/env python3
"""Arma la tabla del perfilado a partir de las salidas de perf stat.

    python3 tabla_perf.py /tmp/perf_sobel_1.txt /tmp/perf_sobel_2.txt ...

Los archivos tienen que haberse generado con LC_ALL=C (punto decimal y sin
separador de miles). El número de hilos se toma del nombre: perf_sobel_<N>.txt.

En un CPU híbrido perf reparte cada evento en cpu_core/ y cpu_atom/. Se deshace
el escalado de cada uno, se suman, y se agrega el porcentaje de ciclos que
corrieron en núcleos eficientes.
"""
import re
import sys


def numero(texto):
    return float(texto.replace(",", ""))


def evento(texto, nombre):
    """Suma el evento en cpu_core/, cpu_atom/ o sin prefijo. Devuelve (total, atom).

    En un CPU híbrido cada contador solo corre parte del tiempo y perf imprime el
    valor ya escalado (dividido entre el porcentaje del final de la línea). Se
    deshace ese escalado para que cpu_core y cpu_atom se puedan sumar."""
    patron = (r"^\s*([\d.,]+)\s+(?:msec\s+)?(cpu_(?:core|atom)/)?" + re.escape(nombre) +
              r"/?(?:\s|$)(.*)$")
    total = atom = 0.0
    visto = False
    for m in re.finditer(patron, texto, re.M):
        visto = True
        v = numero(m.group(1))
        if m.group(2):
            fin = re.search(r"\(([\d.]+)%\)\s*$", m.group(3))
            if fin:
                v *= numero(fin.group(1)) / 100.0
        total += v
        if m.group(2) == "cpu_atom/":
            atom += v
    return (total, atom) if visto else None


def leer(ruta):
    t = open(ruta, encoding="utf-8", errors="replace").read()
    d = {}
    for ev in ("task-clock", "cycles", "instructions", "cache-references", "cache-misses"):
        r = evento(t, ev)
        if r is None:
            sys.exit(f"{ruta}: no aparece '{ev}' (¿perf con -e task-clock,...? ¿con LC_ALL=C?)")
        d[ev], d[ev + "_atom"] = r
    m = re.search(r"([\d.]+)\s+CPUs utilized", t)
    d["cpus"] = numero(m.group(1)) if m else None
    m = re.search(r"([\d.]+)\s+\+-\s+[\d.]+\s+seconds time elapsed", t) or \
        re.search(r"([\d.]+)\s+seconds time elapsed", t)
    if not m:
        sys.exit(f"{ruta}: no aparece el tiempo transcurrido")
    d["s"] = numero(m.group(1))
    return d


def main():
    if len(sys.argv) < 2:
        sys.exit("uso: tabla_perf.py perf_sobel_1.txt perf_sobel_2.txt ...")
    filas = []
    for ruta in sys.argv[1:]:
        h = re.search(r"_(\d+)\.txt$", ruta)
        if not h:
            sys.exit(f"{ruta}: el nombre debe terminar en _<hilos>.txt")
        filas.append((int(h.group(1)), leer(ruta)))
    filas.sort(key=lambda f: f[0])
    print("| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | "
          "fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | "
          "CPUs utilizadas | tiempo transcurrido (s) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for h, d in filas:
        ipc = d["instructions"] / d["cycles"]
        pct = 100.0 * d["cache-misses"] / d["cache-references"]
        atom = 100.0 * d["cycles_atom"] / d["cycles"]
        cpus = "-" if d["cpus"] is None else f'{d["cpus"]:.2f}'
        print(f'| {h} | {d["cycles"]/1e9:.3f} | {d["instructions"]/1e9:.3f} | {ipc:.3f} | '
              f'{d["cache-misses"]/1e6:.3f} | {pct:.2f} | {atom:.1f} | {cpus} | {d["s"]:.4f} |')


if __name__ == "__main__":
    main()
