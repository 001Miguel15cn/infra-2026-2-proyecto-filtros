#!/usr/bin/env python3
"""Lee mediciones/motor.csv y escribe en Markdown todas las tablas de las
secciones de Otsu y de la cadena, la gráfica de speedup (Mermaid) y la
estimación de Amdahl. Solo imprime; el texto del informe se escribe a mano a
partir de estas cifras.

    python3 bench/informe.py [../mediciones/motor.csv]
"""
import csv
import statistics
import sys
from collections import defaultdict

ruta = sys.argv[1] if len(sys.argv) > 1 else "../mediciones/motor.csv"
tiempos = defaultdict(list)
with open(ruta, newline="") as f:
    for fila in csv.DictReader(f):
        if int(fila["repeticion"]) > 1:  # se descarta la primera
            tiempos[(fila["filtro"], int(fila["hilos"]))].append(float(fila["milisegundos"]))
T = {k: statistics.median(v) for k, v in tiempos.items()}
HILOS = (1, 2, 4, 8)


def hay(filtro):
    return all((filtro, p) in T for p in HILOS)


def speedup(filtro, p):
    return T[(filtro, 1)] / T[(filtro, p)]


def karp_flatt(s, p):
    return (1 / s - 1 / p) / (1 - 1 / p)


def tabla(titulo, filtro):
    if not hay(filtro):
        print(f"(faltan mediciones de {filtro})\n")
        return
    print(f"**{titulo}**\n")
    print("| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt e |")
    print("|---|---|---|---|---|")
    for p in HILOS:
        s = speedup(filtro, p)
        kf = "-" if p == 1 else f"{karp_flatt(s, p):.3f}"
        print(f"| {p} | {T[(filtro, p)]:.2f} | {s:.2f} | {s / p:.2f} | {kf} |")
    print()


print("## Tablas T(p), S(p), E(p)\n")
tabla("Gaussiano separable (dos pasadas)", "gaussiano")
tabla("Gaussiano separable por bandas (optimización de localidad)", "gaussiano_bandas")
tabla("Sobel", "sobel")
tabla("Otsu (histograma privado)", "otsu")
tabla("Cadena gris,gaussiano,sobel,otsu", "cadena")

if hay("gaussiano") and hay("gaussiano_bandas"):
    print("## Gaussiano antes y después de la localidad\n")
    print("| hilos | antes (ms) | después (ms) | mejora |")
    print("|---|---|---|---|")
    for p in HILOS:
        a, d = T[("gaussiano", p)], T[("gaussiano_bandas", p)]
        print(f"| {p} | {a:.2f} | {d:.2f} | {a / d:.2f}x |")
    print()

if ("gaussiano_directo", 1) in T and ("gaussiano", 1) in T:
    d, s = T[("gaussiano_directo", 1)], T[("gaussiano", 1)]
    print("## Gaussiano: forma directa 5x5 contra separable, un hilo\n")
    print("| forma | mediana (ms) | multiplicaciones por componente |")
    print("|---|---|---|")
    print(f"| directa 5x5 | {d:.2f} | 25 |")
    print(f"| separable | {s:.2f} | 10 |")
    print(f"\nLa separable es {d / s:.2f}x más rápida con un hilo.\n")

if hay("otsu") and hay("otsu_atomico"):
    print("## Otsu: histograma privado contra histograma compartido con atomic\n")
    print("| hilos | privado (ms) | atómico (ms) | el privado es más rápido |")
    print("|---|---|---|---|")
    for p in HILOS:
        a, v = T[("otsu", p)], T[("otsu_atomico", p)]
        print(f"| {p} | {a:.2f} | {v:.2f} | {v / a:.2f}x |")
    print()

if hay("otsu") and hay("otsu_sin_relleno"):
    print("## Otsu: histogramas privados con relleno (alignas 64) contra sin relleno\n")
    print("| hilos | sin relleno (ms) | con relleno (ms) | mejora |")
    print("|---|---|---|---|")
    for p in HILOS:
        a, d = T[("otsu_sin_relleno", p)], T[("otsu", p)]
        print(f"| {p} | {a:.2f} | {d:.2f} | {a / d:.2f}x |")
    print()

if ("barrido_otsu", 1) in T and ("otsu", 1) in T:
    b = T[("barrido_otsu", 1)]
    t1 = T[("otsu", 1)]
    print("## Fracción secuencial de Otsu (Ley de Amdahl)\n")
    print(f"Barrido de 255 umbrales: {b * 1000:.2f} µs, el {100 * b / t1:.5f} % de T(1) = {t1:.2f} ms.\n")
    print("| hilos | f = Karp-Flatt (todo lo no repartido) |")
    print("|---|---|")
    for p in HILOS[1:]:
        print(f"| {p} | {karp_flatt(speedup('otsu', p), p):.3f} |")
    print()

curvas = [("gaussiano", "gaussiano"), ("sobel", "sobel"), ("otsu", "otsu"), ("cadena", "cadena")]
curvas = [c for c in curvas if hay(c[0])]
if curvas:
    print("## Gráfica de speedup (Mermaid)\n")
    print("```mermaid")
    print("xychart-beta")
    print('    title "Speedup contra número de hilos"')
    print('    x-axis "hilos" ["1", "2", "4", "8"]')
    print('    y-axis "speedup" 0 --> 8')
    for nombre, f in curvas:
        print(f"    line [{', '.join(f'{speedup(f, p):.2f}' for p in HILOS)}]  %% {nombre}")
    print("    line [1, 2, 4, 8]  %% ideal")
    print("```\n")
    print("Orden de las líneas: " + ", ".join(n for n, _ in curvas) + ", ideal.")
