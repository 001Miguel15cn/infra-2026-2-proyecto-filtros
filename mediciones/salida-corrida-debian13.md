# Salida de la corrida de `bench/todo.sh` en Debian 13 (i5-12450HX)

Salida de `python3 bench/informe.py` y de `python3 bench/tabla_perf.py` sobre
`/tmp/perf_<filtro>_<hilos>.txt`, copiada de la terminal tal como se imprimió.
Corrida de 150 filas (`escrito ../mediciones/motor.csv con 150 filas`), una sola
pasada, misma máquina. El CSV crudo no se conservó; estas son las tablas que de él
se calcularon y las que usa `docs/02-motor.md`.

Máquina: 12th Gen Intel(R) Core(TM) i5-12450HX, 12 CPU, 15Gi de memoria,
Debian GNU/Linux 13 (trixie) en sesión live, `g++ (Debian 14.2.0-19) 14.2.0`.

# Tablas de `informe.py`


**Gaussiano separable (dos pasadas)**

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt e |
|---|---|---|---|---|
| 1 | 312.28 | 1.00 | 1.00 | - |
| 2 | 183.51 | 1.70 | 0.85 | 0.175 |
| 4 | 122.56 | 2.55 | 0.64 | 0.190 |
| 8 | 124.12 | 2.52 | 0.31 | 0.311 |

**Gaussiano separable por bandas (optimización de localidad)**

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt e |
|---|---|---|---|---|
| 1 | 290.95 | 1.00 | 1.00 | - |
| 2 | 148.59 | 1.96 | 0.98 | 0.021 |
| 4 | 87.65 | 3.32 | 0.83 | 0.068 |
| 8 | 78.10 | 3.73 | 0.47 | 0.164 |

**Sobel**

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt e |
|---|---|---|---|---|
| 1 | 165.89 | 1.00 | 1.00 | - |
| 2 | 84.17 | 1.97 | 0.99 | 0.015 |
| 4 | 44.71 | 3.71 | 0.93 | 0.026 |
| 8 | 44.22 | 3.75 | 0.47 | 0.162 |

**Otsu (histograma privado)**

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt e |
|---|---|---|---|---|
| 1 | 11.36 | 1.00 | 1.00 | - |
| 2 | 6.17 | 1.84 | 0.92 | 0.086 |
| 4 | 5.99 | 1.90 | 0.47 | 0.370 |
| 8 | 8.00 | 1.42 | 0.18 | 0.662 |

**Cadena gris,gaussiano,sobel,otsu**

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt e |
|---|---|---|---|---|
| 1 | 328.37 | 1.00 | 1.00 | - |
| 2 | 175.85 | 1.87 | 0.93 | 0.071 |
| 4 | 106.52 | 3.08 | 0.77 | 0.099 |
| 8 | 108.32 | 3.03 | 0.38 | 0.234 |

## Gaussiano antes y después de la localidad

| hilos | antes (ms) | después (ms) | mejora |
|---|---|---|---|
| 1 | 312.28 | 290.95 | 1.07x |
| 2 | 183.51 | 148.59 | 1.24x |
| 4 | 122.56 | 87.65 | 1.40x |
| 8 | 124.12 | 78.10 | 1.59x |

## Gaussiano: forma directa 5x5 contra separable, un hilo

| forma | mediana (ms) | multiplicaciones por componente |
|---|---|---|
| directa 5x5 | 1157.70 | 25 |
| separable | 312.28 | 10 |

La separable es 3.71x más rápida con un hilo.

## Otsu: histograma privado contra histograma compartido con atomic

| hilos | privado (ms) | atómico (ms) | el privado es más rápido |
|---|---|---|---|
| 1 | 11.36 | 76.04 | 6.70x |
| 2 | 6.17 | 48.24 | 7.82x |
| 4 | 5.99 | 49.38 | 8.24x |
| 8 | 8.00 | 53.74 | 6.72x |

## Otsu: histogramas privados con relleno (alignas 64) contra sin relleno

| hilos | sin relleno (ms) | con relleno (ms) | mejora |
|---|---|---|---|
| 1 | 12.29 | 11.36 | 1.08x |
| 2 | 6.79 | 6.17 | 1.10x |
| 4 | 5.88 | 5.99 | 0.98x |
| 8 | 6.36 | 8.00 | 0.79x |

## Fracción secuencial de Otsu (Ley de Amdahl)

Barrido de 255 umbrales: 0.55 µs, el 0.00486 % de T(1) = 11.36 ms.

| hilos | f = Karp-Flatt (todo lo no repartido) |
|---|---|
| 2 | 0.086 |
| 4 | 0.370 |
| 8 | 0.662 |

## Gráfica de speedup (Mermaid)

```mermaid
xychart-beta
    title "Speedup contra número de hilos"
    x-axis "hilos" ["1", "2", "4", "8"]
    y-axis "speedup" 0 --> 8
    line [1.00, 1.70, 2.55, 2.52]  %% gaussiano
    line [1.00, 1.97, 3.71, 3.75]  %% sobel
    line [1.00, 1.84, 1.90, 1.42]  %% otsu
    line [1.00, 1.87, 3.08, 3.03]  %% cadena
    line [1, 2, 4, 8]  %% ideal
```

Orden de las líneas: gaussiano, sobel, otsu, cadena, ideal.

# Perfilado con `perf stat` (`tabla_perf.py`)

## gaussiano_bandas

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 6.359 | 37.132 | 5.839 | 14.652 | 16.41 | 0.0 | 1.00 | 1.4533 |
| 2 | 6.458 | 37.095 | 5.744 | 16.736 | 18.46 | 0.4 | 1.93 | 0.7906 |
| 4 | 6.651 | 37.388 | 5.621 | 26.083 | 28.32 | 2.3 | 3.46 | 0.4634 |
| 8 | 8.710 | 37.839 | 4.344 | 51.523 | 43.63 | 31.0 | 5.71 | 0.4298 |

## gaussiano

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 6.922 | 33.938 | 4.903 | 70.785 | 55.20 | 0.0 | 1.00 | 1.5791 |
| 2 | 7.105 | 33.466 | 4.710 | 73.428 | 57.15 | 2.6 | 1.67 | 1.0035 |
| 4 | 7.670 | 34.274 | 4.469 | 82.537 | 61.83 | 6.0 | 2.45 | 0.7577 |
| 8 | 8.853 | 34.450 | 3.891 | 96.893 | 63.42 | 28.0 | 3.76 | 0.6305 |

## otsu_atomico

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 1.816 | 1.478 | 0.814 | 2.548 | 45.71 | 0.6 | 1.00 | 0.4173 |
| 2 | 2.208 | 1.447 | 0.655 | 2.797 | 28.75 | 0.5 | 1.93 | 0.2639 |
| 4 | 3.814 | 1.445 | 0.379 | 3.274 | 14.26 | 4.1 | 3.42 | 0.2692 |
| 8 | 6.939 | 1.446 | 0.208 | 4.450 | 10.49 | 40.0 | 6.56 | 0.2969 |

## otsu

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.287 | 1.280 | 4.454 | 2.759 | 47.54 | 0.9 | 0.99 | 0.0691 |
| 2 | 0.295 | 1.298 | 4.398 | 2.866 | 47.56 | 4.9 | 1.58 | 0.0467 |
| 4 | 0.308 | 1.217 | 3.954 | 3.735 | 52.42 | 43.0 | 2.13 | 0.0408 |
| 8 | 0.333 | 1.262 | 3.783 | 4.047 | 52.62 | 54.1 | 3.93 | 0.0438 |

## otsu_sin_relleno

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.314 | 1.390 | 4.432 | 2.765 | 47.71 | 0.0 | 0.99 | 0.0727 |
| 2 | 0.320 | 1.389 | 4.348 | 2.896 | 47.95 | 6.4 | 1.59 | 0.0484 |
| 4 | 0.333 | 1.357 | 4.079 | 3.908 | 54.21 | 30.6 | 2.20 | 0.0402 |
| 8 | 0.383 | 1.350 | 3.523 | 4.136 | 52.87 | 48.5 | 3.97 | 0.0457 |

## sobel

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 4.078 | 21.247 | 5.210 | 2.172 | 46.69 | 0.3 | 1.00 | 0.9316 |
| 2 | 4.085 | 21.372 | 5.231 | 2.073 | 44.76 | 1.1 | 1.94 | 0.4829 |
| 4 | 4.095 | 21.376 | 5.220 | 2.190 | 44.60 | 2.8 | 3.66 | 0.2691 |
| 8 | 4.769 | 20.856 | 4.373 | 2.984 | 51.96 | 41.9 | 5.92 | 0.2449 |

