# Conclusiones

## Lectura de las cifras medidas

**Motor.** Todas las cifras salen de una sola corrida de `bench/todo.sh` en el
mismo equipo (i5-12450HX, CPU híbrido de 4 núcleos de rendimiento con 2 hilos y
4 eficientes; Debian 13 *live*), así que los filtros sí se pueden comparar entre
sí. Con las cifras de `02-motor.md`:

| filtro | T(1) ms | speedup con 4 hilos | speedup con 8 hilos | eficiencia con 8 |
|---|---|---|---|---|
| gaussiano, dos pasadas | 312.28 | 2.55 | 2.52 | 0.31 |
| gaussiano, por bandas | 290.95 | 3.32 | 3.73 | 0.47 |
| Sobel | 165.89 | 3.71 | 3.75 | 0.47 |
| Otsu | 11.36 | 1.90 | 1.42 | 0.18 |
| cadena completa | 328.37 | 3.08 | 3.03 | 0.38 |

- **Cuatro de cinco no mejoran de 4 a 8 hilos** (Sobel 44.71 y 44.22 ms;
  gaussiano de dos pasadas 122.56 y 124.12; cadena 106.52 y 108.32; Otsu empeora
  de 5.99 a 8.00). Solo las bandas mejoran (87.65 a 78.10 ms). La máquina tiene
  8 núcleos físicos, así que no es falta de núcleos: en el perfilado, el
  porcentaje de ciclos en núcleos eficientes pasa de 4 a 8 hilos de 2.8 % a
  41.9 % en Sobel, de 6.0 % a 28.0 % en el gaussiano y de 2.3 % a 31.0 % en las
  bandas (en Otsu, de 43.0 % a 54.1 %). En Sobel, además, el IPC baja de 5.22 a
  4.37 y los ciclos suben 16 % con las mismas instrucciones. Es compatible con
  que el reparto estático de filas (`schedule(static)`) deje esperando a los
  hilos más rápidos, pero **no se probó**: no se repitió con `schedule(dynamic)`
  ni fijando los hilos a núcleos.
- **Sobel** escala mejor hasta 4 hilos (3.71x, eficiencia 0.93) y es
  computación pura: instrucciones, ciclos e IPC (5.2) no cambian con 1, 2 y 4
  hilos, y los fallos de caché son pocos.
- **Gaussiano de dos pasadas** deja de mejorar desde 4 hilos. Con `perf` las
  CPUs utilizadas con 4 hilos son 2.45 (3.46 en la versión por bandas) y los
  fallos de caché 70.8 millones con un hilo contra 14.7 en las bandas. Fusionar
  las pasadas mejora 1.40x con 4 hilos y 1.59x con 8, y baja 4.8 veces los
  fallos de caché con uno: la intermedia de unos 400 MB era el problema, y ahora
  está medido, no solo supuesto. La inicialización secuencial de esa intermedia
  es la causa probable de las CPUs ociosas, pero no se cronometró aparte.
- **Otsu** es el que peor escala (eficiencia 0.18 con 8 hilos) y el más corto
  (11.36 ms con un hilo): los costos fijos pesan más. No es el barrido de
  umbrales ni la ley de Amdahl clásica; ver abajo.

**Karp-Flatt.** Sobel da $e\approx 0.02$ con 2 y 4 hilos (0.015 y 0.026): unos
pocos por ciento del tiempo no se reparten, y sube a 0.162 con 8. El gaussiano
de dos pasadas da 0.175, 0.190 y 0.311, y las bandas 0.021, 0.068 y 0.164. En
Otsu $e$ vale 0.086, 0.370 y 0.662. Que $e$ crezca con los hilos indica un costo
que aparece con más hilos (coordinación, memoria o tipo de núcleo) y no una
fracción secuencial fija, que daría el mismo $e$ para todo $p$.

**Otsu.** El histograma privado por hilo y el compartido con `atomic` dan la
misma salida; lo que cambia es el tiempo. El atómico es 6.70 veces más lento con
1 hilo (76.04 contra 11.36 ms) y 6.72 veces con 8 hilos (53.74 contra 8.00 ms),
con un máximo de 8.24 veces con 4 hilos. Con `perf stat` las instrucciones son
casi las mismas (1.48 contra 1.28 mil millones con un hilo) pero los ciclos son
1.816 contra 0.287 mil millones y el IPC 0.81 contra 4.45: cada incremento
atómico detiene al procesador, y con 8 hilos los ciclos del atómico llegan a
6.939 mil millones con el IPC en 0.21. El barrido de los 255 umbrales se deja
secuencial: toma 0.55 µs, el 0.00486 % de $T(1)$ = 11.36 ms, así que no explica
la fracción $f$ de 0.37 a 0.66 que se infiere con 4 y 8 hilos. Esa fracción no
se aisló.

**Localidad en Otsu.** Los histogramas con relleno de 64 bytes no mostraron
una mejora distinguible del ruido contra la versión sin relleno: 1.08x y 1.10x
con 1 y 2 hilos, 0.98x con 4 y 0.79x con 8 (la versión sin relleno fue más
rápida). Con un hilo, donde no puede haber *false sharing*, la diferencia ya es
de 8 % y viene de 8.6 % más instrucciones, no de la caché. La optimización de
localidad con efecto medido es la del gaussiano.

**Gaussiano separable contra directo.** Con un hilo la separable (10
multiplicaciones por componente) es 3.71 veces más rápida que la directa 5x5
(25 por componente): 312.28 contra 1157.70 ms. Esa ganancia es mayor que la que
aportan 4 hilos a la versión de dos pasadas (2.55x) y parecida a la de las
bandas (3.32x con 4 hilos, 3.73x con 8), de modo que aquí el algoritmo pesa
tanto como los hilos.

**Servicio.** TODO: throughput de los cuatro escenarios (Compose con 1 y 4
trabajadores, GKE con 1 y 3 réplicas), con los hilos por trabajador y la
comparación con el motor. En local, 4 trabajadores de 2 hilos son 8 hilos de
OpenMP en una máquina de 12 CPU donde 4 son núcleos eficientes (si el Compose
corre en la declarada): el reparto no crea capacidad nueva, y la lectura tiene
que partir de que el motor solo escaló hasta 3.7x con 4 hilos.

## Qué se intentó y no funcionó

Solo se anotan los intentos que quedaron registrados en las mediciones:

- **Pasar de 4 a 8 hilos.** No mejoró Sobel (44.71 a 44.22 ms), el gaussiano de
  dos pasadas (122.56 a 124.12) ni la cadena (106.52 a 108.32), y Otsu empeoró
  (5.99 a 8.00). Solo las bandas mejoraron (87.65 a 78.10). Se esperaba lo
  contrario porque hay 8 núcleos físicos; la causa no se aisló (ver Límites).
- **Bandas de 4 y 8 filas** en el gaussiano: salieron peores que las de 32, y
  de 32 en adelante casi no hubo cambio. Esa prueba se hizo en otra máquina, de
  2 CPU, y no se repitió en la declarada; el valor de 32 filas sí se usó y se
  midió en esta (1.40x con 4 hilos).
- **Optimización de localidad en Sobel:** no se aplicó, porque con 1 a 4 hilos
  el perfilado no mostró presión de memoria (IPC de 5.2 y fallos de caché
  estables). No se probó y falló: se descartó por la evidencia.
- **Relleno de 64 bytes en los histogramas de Otsu:** se midió contra la versión
  sin relleno y no dio una mejora distinguible del ruido (1.08x, 1.10x, 0.98x y
  0.79x con 1, 2, 4 y 8 hilos). Se conserva por correctitud y bajo costo, no por
  ganancia medida.
- **Histograma compartido con `atomic`** (Otsu): se implementó como línea base
  de comparación, no como solución. Medido, es de 6.70 a 8.24 veces más lento que
  el privado y su IPC cae a 0.21 con 8 hilos.
- TODO: intentos del despliegue (Compose, imágenes, GKE, Actions, Sonar) con el
  comando, lo observado y la causa comprobada. No inventar ninguno: si algo no
  falló, no va aquí.

## Límites encontrados

- **CPU híbrido.** La máquina de medición tiene 4 núcleos de rendimiento (con 2
  hilos) y 4 eficientes. Con 8 hilos parte del trabajo cae en núcleos más lentos
  o comparte núcleo con otro hilo, y el techo de speedup medido es 3.75x (Sobel).
  No se fijó el reparto de hilos con `taskset` ni `OMP_PLACES`.
- **La causa de que no se mejore de 4 a 8 hilos no está aislada.** Los
  contadores de `perf` (ciclos en núcleos eficientes, IPC) son compatibles con
  un reparto desigual del trabajo, pero no lo prueban, y la fracción $f$ de
  Karp-Flatt es una inferencia, no una medida directa.
- **Variación entre corridas.** Se hicieron dos corridas completas de
  `bench/todo.sh` en la misma máquina, y las medianas cambiaron hasta 17 % en
  los casos más inestables: Otsu con 8 hilos dio 6.85 ms en la primera y 8.00 ms
  en la segunda; las bandas con 4 hilos, 82.15 y 87.65 ms; el gaussiano de dos
  pasadas con 1 hilo, 313.07 y 312.28 ms. Las tablas de este informe son las de
  la segunda corrida; las diferencias de menos de 10 % entre versiones de Otsu
  no se interpretan.
- **La sesión fue un Debian *live* desde USB**: `/tmp` vive en RAM y no se
  fijó la frecuencia del CPU (`lscpu` marcaba `scaling MHz: 30%`), así que hay
  más variación entre corridas que en un equipo instalado.
- **Un trabajador procesa una imagen a la vez** por defecto
  (`MAX_CONCURRENTES=1`; las sondas del Deployment están holgadas por eso), así que la concurrencia útil del servicio es el número de
  réplicas, no el límite del despachador.
- **Requests y limits sin respaldo medido**: `cpu: 1` de reserva y `2` de
  límite con `OMP_NUM_THREADS=2`, y los valores de memoria, no salieron de
  mediciones del repositorio, igual que el `ephemeral-storage` de 512Mi y 256Mi
  que se agregó por Sonar. No se midieron.
- **SonarQube Community no analiza C++**: el análisis avisó de 8 archivos de C++
  sin analizar, así que el motor queda sin análisis estático. Tampoco hay
  reportes de cobertura, y por eso el Quality gate falla (0.0 % contra 80 %). De
  9 hallazgos se corrigieron 4 (dos reglas de Kubernetes, en dos commits) y
  quedaron 5 abiertos.
- TODO: límites del crédito de Google Cloud (gasto real) y de la cuota de GKE
  que se hayan encontrado.

## Qué se haría distinto

- **Medir todo en una sola máquina y en una sola corrida desde el principio.**
  Esta vez se hizo al final con `bench/todo.sh`, pero las primeras tablas (otro
  equipo, otro procesador) hubo que descartarlas; hacerlo desde el principio
  habría ahorrado una repetición completa.
- **Repetir cada medición en varias corridas** y reportar el rango, porque con
  una sola corrida no se distingue una mejora del 10 % del ruido (ver el relleno
  de Otsu).
- **Fijar los hilos y probar el reparto dinámico.** Repetir Sobel y Otsu con
  `OMP_PLACES=cores` / `taskset` a núcleos de rendimiento y con
  `schedule(dynamic)`, para separar el efecto de los núcleos eficientes del
  resto.
- **Cronometrar aparte la parte secuencial** (inicialización de la salida y de
  la intermedia del gaussiano, suma de los histogramas, barrido) en lugar de
  inferirla con Karp-Flatt.
- **Repetir el barrido del tamaño de banda** en la máquina declarada, porque el
  valor de 32 filas depende de la caché por núcleo.
- **Fijar requests y limits después de medir** el trabajador con `kubectl top`
  y no antes, y ajustar los hilos de OpenMP al límite de CPU del contenedor.
- **Conectar SonarQube desde el primer commit** para corregir los hallazgos al
  ritmo del código y no al final.
- TODO: lecciones del despliegue con la evidencia que las motiva.
