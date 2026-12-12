 El motor

## Filtro implementado: desenfoque gaussiano separable

Núcleo binomial `[1 4 6 4 1]/16` en una pasada horizontal y otra vertical. Se
respetan las convenciones del README: bordes por repetición del píxel más
cercano, acumulación en `double` y redondeo solo al final. La intermedia no se
redondea. Como los pesos son enteros y se divide entre 16, las sumas en
`double` son exactas, y por eso las tres versiones dan la misma salida byte a
byte.

Las versiones, en `motor/src/filtros.cpp`:

| Versión | Qué hace |
|---|---|
| `gaussiano_secuencial` | las dos pasadas con un hilo |
| `gaussiano_paralelo` | las dos pasadas con `omp parallel for` por filas, con la intermedia completa en memoria |
| `gaussiano_paralelo_bandas` | pedida como `gaussiano_bandas`; ver la optimización de localidad |

## Paralelización

Cada fila de la intermedia sale de una sola fila de la entrada, y cada fila de
salida lee cinco filas de la intermedia y escribe solo la suya. No hay datos
compartidos que se escriban, así que basta repartir filas con
`schedule(static)`. Entre las dos pasadas hay una barrera, que es la del final
del primer `for`.

## Corrección

`make pruebas` compara:

- la salida contra `tests/esperado_gaussiano.py`, una implementación aparte
  que aplica el núcleo 2D de 5x5 directo (no separable), sobre la imagen de
  4x3, sobre un canal y sobre una de 37x41 (no es múltiplo de la banda);
- paralelo, dos pasadas y bandas contra la secuencial en 512x512;
- tamaños de 1x1, 2x3, 5x1, 1x7, 16x16 y 17x33, donde todo o casi todo es borde.

## Metodología de medición

- Imagen de 4096x4096 a color, escrita por `generar`.
- Se cronometra solo la llamada al filtro, con la imagen ya en memoria
  (`omp_get_wtime`).
- 5 repeticiones por filtro e hilos; se descarta la primera y se toma la
  mediana de las otras cuatro.
- Hilos: 1, 2, 4 y 8, con `OMP_NUM_THREADS`.
- Speedup = T(1 hilo) / T(p hilos) del mismo filtro; eficiencia = speedup / p.
- `bash bench/todo.sh` corre todas las mediciones de este archivo (gaussiano,
  gaussiano por bandas, Sobel, Otsu privado, atómico y sin relleno, cadena completa, forma
  directa 5x5 y barrido de Otsu) en una sola pasada y deja
  `mediciones/motor.csv`. `python3 bench/informe.py` imprime de ahí las tablas,
  la gráfica de speedup y la estimación de Amdahl. Gaussiano, por bandas y
  cadena reciben el PPM de color; Sobel y Otsu, el PGM en grises.

Máquina (todas las tablas de este archivo salen de ella, de una sola corrida de
`bench/todo.sh`, en una sesión *live* de Debian 13 arrancada desde USB):

- Procesador: 12th Gen Intel(R) Core(TM) i5-12450HX, 1 socket, 8 núcleos
  físicos con 2 hilos por núcleo según `lscpu` (12 CPU totales). Es un CPU
  híbrido: 4 núcleos de rendimiento (con 2 hilos cada uno) y 4 núcleos
  eficientes (con 1 hilo), que es la única forma de llegar a 12 CPU; `perf`
  lo confirma al separar los eventos en `cpu_core/` y `cpu_atom/`.
- Memoria: `free -h` informa 15Gi de total (4,0Gi usados, 8,5Gi libres, 1,2Gi
  compartidos, 4,1Gi en búfer/caché y 11Gi disponibles) y 0B de swap. Al ser
  una sesión *live*, `/tmp` vive en RAM.
- Software: Debian GNU/Linux 13 (trixie); `g++ (Debian 14.2.0-19) 14.2.0` con
  `-std=c++17 -O2 -fopenmp`.
- `lscpu` marca `CPU(s) scaling MHz: 30%` al momento de consultarlo, así que la
  frecuencia varía durante la medición (en una captura de `perf` de Otsu con 1
  hilo se vieron 4.27 GHz en núcleos de rendimiento y 2.48 GHz en eficientes).

Consecuencia para leer las tablas: con 1, 2 y 4 hilos el sistema operativo puede
ubicar los hilos en núcleos de rendimiento, pero con 8 hilos parte de ellos cae
en núcleos eficientes o comparte núcleo con otro hilo (SMT). Por eso el techo de
speedup de esta máquina no es 8, y la forma de las curvas a 8 hilos se lee con
esa salvedad. El reparto de hilos entre tipos de núcleo no se fijó con
`taskset` ni `OMP_PLACES`; lo que se sabe de él viene de los contadores de
`perf` ("ciclos en núcleos eficientes").

## Resultados

Dos pasadas (antes de optimizar):

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt $e$ |
|---|---|---|---|---|
| 1 | 312.28 | 1.00 | 1.00 | - |
| 2 | 183.51 | 1.70 | 0.85 | 0.175 |
| 4 | 122.56 | 2.55 | 0.64 | 0.190 |
| 8 | 124.12 | 2.52 | 0.31 | 0.311 |

Por bandas (después):

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt $e$ |
|---|---|---|---|---|
| 1 | 290.95 | 1.00 | 1.00 | - |
| 2 | 148.59 | 1.96 | 0.98 | 0.021 |
| 4 | 87.65 | 3.32 | 0.83 | 0.068 |
| 8 | 78.10 | 3.73 | 0.47 | 0.164 |

Antes y después a igual número de hilos:

| hilos | antes (ms) | después (ms) | mejora |
|---|---|---|---|
| 1 | 312.28 | 290.95 | 1.07x |
| 2 | 183.51 | 148.59 | 1.24x |
| 4 | 122.56 | 87.65 | 1.40x |
| 8 | 124.12 | 78.10 | 1.59x |

La versión de dos pasadas no mejora de 4 a 8 hilos (122.56 y 124.12 ms). La de
bandas baja de 148.59 ms con 2 hilos a 87.65 con 4 (eficiencia 0.83) y a 78.10
con 8. La mejora de las bandas crece con los hilos, de 1.07x con uno a 1.59x
con ocho.

## Gaussiano separable contra la forma directa 5x5

La máscara de 5x5 del gaussiano es el producto externo del núcleo binomial
consigo mismo, $K_{ij}=k_i k_j$, y por eso se puede aplicar de dos maneras:

- **Directa:** cada componente de salida suma 25 productos de la vecindad de
  5x5, con pesos enteros $k_ik_j$ y una división final entre 256.
- **Separable:** una pasada horizontal y otra vertical de 5 productos cada una,
  es decir, 10 por componente.

La forma directa está en `gaussiano_directo` (`motor/src/filtros.cpp`), solo
secuencial, y existe para esta comparación. Da la misma salida que la
separable byte a byte: los pesos son enteros, las sumas en `double` son
exactas (valores menores que $255\cdot 256$) y dividir entre 256 o dos veces
entre 16 es exacto, de modo que el redondeo final recibe el mismo número. La
prueba `gaussiano_directo` de `make pruebas` lo comprueba contra las salidas
esperadas de la imagen de 4x3 y de la de 37x41.

Medición con **un solo hilo** (`OMP_NUM_THREADS=1`), imagen de 4096x4096 a
color, mismo arnés:

| forma | mediana (ms) | multiplicaciones por componente |
|---|---|---|
| directa 5x5 | 1157.70 | 25 |
| separable | 312.28 | 10 |

**Lectura.** La separable es 3.71x más rápida con un hilo (1157.70 contra
312.28 ms). Esa mejora es algorítmica y no depende de los núcleos. Es mayor que
lo que aportan los hilos a la versión de dos pasadas (speedup de 2.55 con 4
hilos y de 2.52 con 8, tabla de Resultados) y parecida a la de bandas con 4
hilos (3.32) o con 8 (3.73): en este filtro, elegir el algoritmo correcto pesa
tanto como usar muchos hilos. La razón de multiplicaciones (25 contra 10, es
decir 2.5x) explica solo una parte de los 3.71x; el resto no se midió por
separado y no se le atribuye una causa.

## Optimización de localidad: fusión por bandas

**Problema.** Con dos pasadas completas, la intermedia en `double` ocupa
4096 x 4096 x 3 x 8 bytes, unos 400 MB. Se escribe entera en la primera pasada
y se vuelve a leer entera en la segunda. El filtro hace pocas cuentas por byte
que mueve, así que lo limita el ancho de banda de memoria, y ese es un recurso
que los hilos comparten: con 2 hilos el speedup es 1.70x, con 4 llega a
2.55x y con 8 queda en 2.52x.

**Cambio.** La imagen se parte en bandas de 32 filas. Cada hilo filtra en
horizontal las 36 filas que necesita (32 más 2 de borde arriba y 2 abajo) hacia
un búfer propio, y con eso hace la pasada vertical de su banda. El búfer tiene
36 x 4096 x 3 x 8 = 3.5 MB y se reutiliza, así que la intermedia casi nunca
sale de caché. A cambio, las 4 filas de borde de cada banda se filtran dos
veces (cerca de 12 % más de cuentas horizontales).

**Efecto.** Con un hilo baja de 312.28 a 290.95 ms (1.07x). Con 4 hilos baja de
122.56 a 87.65 ms (1.40x) y el speedup pasa de 2.55 a 3.32. Con 8 hilos baja de
124.12 a 78.10 ms (1.59x) y el speedup de 2.52 a 3.73, aunque la eficiencia
sigue siendo 0.47: a 8 hilos el límite ya no es solo la memoria (ver la tabla de
Sobel y el CPU híbrido).

**Evidencia con `perf stat`** (misma máquina, `bench/tabla_perf.py`; las
columnas son las de la sección de perfilado de Sobel):

| versión | hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | CPUs utilizadas |
|---|---|---|---|---|---|---|---|
| dos pasadas | 1 | 6.922 | 33.938 | 4.903 | 70.785 | 55.20 | 1.00 |
| dos pasadas | 4 | 7.670 | 34.274 | 4.469 | 82.537 | 61.83 | 2.45 |
| dos pasadas | 8 | 8.853 | 34.450 | 3.891 | 96.893 | 63.42 | 3.76 |
| bandas | 1 | 6.359 | 37.132 | 5.839 | 14.652 | 16.41 | 1.00 |
| bandas | 4 | 6.651 | 37.388 | 5.621 | 26.083 | 28.32 | 3.46 |
| bandas | 8 | 8.710 | 37.839 | 4.344 | 51.523 | 43.63 | 5.71 |

- Los fallos de caché son la señal directa de lo que corrige el cambio: con un
  hilo bajan de 70.8 a 14.7 millones (4.8 veces menos) y el porcentaje de
  fallos de 55.2 % a 16.4 %.
- Las instrucciones suben de 33.9 a 37.1 mil millones (+9 %), coherente con las
  filas de borde que se filtran dos veces en cada banda. Aun así los ciclos
  bajan 8 % (6.922 a 6.359), cerca del 7 % que baja el tiempo con un hilo
  (312.28 a 290.95 ms).
- Con 4 hilos las CPUs utilizadas son 2.45 en la versión de dos pasadas y 3.46
  en la de bandas. En el código, la intermedia de unos 400 MB es un
  `std::vector<double>` que se pone en cero en un solo hilo antes de la región
  paralela; eso es compatible con esa ocupación baja y con el $e$ de 0.18 a
  0.31 de la tabla, pero no se cronometró aparte y queda como hipótesis. Las
  bandas usan un búfer de 3.5 MB por hilo y no tienen esa inicialización.
- Con 8 hilos los fallos de la versión por bandas suben a 51.5 millones y el IPC
  baja de 5.84 a 4.34: la ventaja de caché se reduce cuando 8 hilos compiten.
  El 31.0 % de los ciclos corre en núcleos eficientes; no se probó que eso
  limite la eficiencia de 0.47.

**Tamaño de banda.** El valor de 32 filas se escogió probando 4, 8, 16, 32, 64
y 128 en otra máquina (de 2 CPU): 4 y 8 fueron peores y de 32 en adelante casi
no cambió. No se repitió el barrido en la máquina descrita arriba, y el valor
óptimo depende del tamaño de la caché por núcleo (`BANDA_FILAS` en
`filtros.hpp`).

## Sobel y magnitud del gradiente

> La metodología de medición es la de la sección anterior (imagen de
> 4096x4096, 5 repeticiones, se descarta la primera y se toma la mediana de las
> cuatro restantes). La máquina es la declarada al comienzo del archivo:
> Intel(R) Core(TM) i5-12450HX (8 núcleos físicos, 12 CPU, híbrido), 15Gi de
> memoria y Debian GNU/Linux 13 (trixie), con `g++ (Debian 14.2.0-19)`.

### Qué calcula

Estima la derivada de la intensidad en las dos direcciones con dos máscaras de
$3\times 3$ sobre una imagen de un canal:

$$
G_x=\begin{pmatrix}-1&0&1\\-2&0&2\\-1&0&1\end{pmatrix}\qquad
G_y=\begin{pmatrix}-1&-2&-1\\0&0&0\\1&2&1\end{pmatrix}
$$

$$
O(x,y)=\min\!\Big(255,\ \operatorname{redondeo}\big(\sqrt{g_x^2+g_y^2}\big)\Big)
$$

Es un *stencil* con dos máscaras sobre la misma vecindad. Si recibe una imagen
de tres canales, el motor la rechaza con `sobel necesita una imagen de un
canal` antes de aplicar nada.

### Implementación

Las versiones, en `motor/src/filtros.cpp`:

| Versión | Qué hace |
|---|---|
| `sobel_secuencial` | recorre filas y columnas con un hilo |
| `sobel_paralelo` | igual, con `omp parallel for schedule(static)` sobre las filas |

Las dos llaman a la misma función `sobel_pixel`, así que solo difieren en el
reparto del ciclo de filas. Se respetan las convenciones del README:

- **Bordes por repetición del píxel más cercano**, con `recortar`.
- **La vecindad se lee una sola vez**: los nueve vecinos van a un arreglo local
  y de ahí salen $g_x$ y $g_y$. Aplicar las máscaras en dos pasadas leería la
  vecindad dos veces.
- **$g_x$ y $g_y$ son enteros exactos** ($|g|\le 1020$). La única operación en
  coma flotante es `std::sqrt` sobre `double`, que IEEE 754 exige correctamente
  redondeada; el redondeo y la saturación los hace `redondear`.

Como no hay dependencias entre píxeles, la aritmética es determinista y cada
hilo escribe solo sus filas, la salida paralela es idéntica a la secuencial
para cualquier número de hilos.

### Paralelización

```cpp
#pragma omp parallel for schedule(static)
for (int y = 0; y < e.alto; ++y)
    for (int x = 0; x < e.ancho; ++x)
        s.poner(x, y, 0, sobel_pixel(e, x, y));
```

**Por qué el reparto va sobre las filas.** La imagen está en memoria por filas
y cada píxel de un canal es un byte, así que una línea de caché de 64 bytes
trae 64 píxeles consecutivos de la misma fila. Repartir filas deja a cada hilo
una banda contigua y el ciclo interno avanza por $x$ aprovechando cada línea
traída; las filas $y-1$, $y$, $y+1$ de la vecindad ya están en caché por la
fila anterior. Recorrer por columnas avanzaría $W=4096$ bytes por paso y cada
acceso caería en una línea distinta.

```mermaid
flowchart TB
    subgraph IMG["Imagen 4096 x 4096 en memoria (filas contiguas)"]
        direction TB
        B0["Hilo 0: filas 0 a 1023"]
        B1["Hilo 1: filas 1024 a 2047"]
        B2["Hilo 2: filas 2048 a 3071"]
        B3["Hilo 3: filas 3072 a 4095"]
    end
    B0 -. "lee la fila 1024 (solo lectura)" .-> B1
    B1 -. "lee las filas 1023 y 2048" .-> B2
    B2 -. "lee las filas 2047 y 3072" .-> B3
```

*Ejemplo con 4 hilos. Las flechas son las únicas lecturas que cruzan de una
banda a otra; son lecturas, no escrituras, así que no hay carreras.*

**Planificación.** `schedule(static)`: el costo por píxel es uniforme, así que
el reparto previo no deja hilos ociosos y `dynamic` o `guided` solo agregarían
el costo de pedir trozos. **False sharing:** dos hilos vecinos solo comparten,
como mucho, la línea de caché de la frontera entre sus bandas, una por
frontera; es despreciable.

**Fracción secuencial.** El ciclo de filas es paralelo entero. Queda secuencial
lo que ocurre dentro de la llamada cronometrada pero fuera del `parallel for`:
la inicialización a cero de los $W\cdot H=16\,777\,216$ bytes de la salida
(`resize`) y el *fork-join*. Con la métrica de Karp-Flatt,

$$
e(p)=\frac{1/S(p)-1/p}{1-1/p},
$$

se estima la fracción secuencial efectiva con los datos medidos (tabla de
abajo).

### Corrección

`make pruebas` compara:

- la salida contra `tests/datos/sobel_gris.pgm` (imagen de prueba de 4x3) y
  `tests/datos/sobel_medio.pgm` (37x41, que no es múltiplo del reparto), que
  calculó `tests/esperado_sobel.py`, una implementación aparte hecha con NumPy
  (sumas de arreglos desplazados, bordes con `np.pad` en modo `edge`);
- que una imagen constante dé cero en todos los píxeles, que es lo que debe dar
  un filtro de bordes donde no hay cambios;
- `sobel` paralelo contra el secuencial en 512x512, con `OMP_NUM_THREADS=1` y
  `8`, y lo mismo para la cadena `gris,gaussiano,sobel` (se completará con
  `otsu` cuando esté implementado);
- tamaños de 1x1, 2x3, 5x1, 1x7, 16x16 y 17x33, donde todo o casi todo es
  borde, paralelo contra secuencial.

Los archivos esperados se generan una vez y se versionan, así que `make
pruebas` no necesita NumPy; solo hace falta para regenerarlos:

```bash
./motor gris tests/datos/medio.ppm /tmp/medio_gris.pgm
python3 tests/esperado_sobel.py /tmp/medio_gris.pgm tests/datos/sobel_medio.pgm
python3 tests/esperado_sobel.py tests/datos/gris.pgm tests/datos/sobel_gris.pgm
```

Salida de `make pruebas` (`bash tests/pruebas.sh`), en la máquina de las
mediciones:

```console
Salida esperada, calculada aparte:
  ok    gris sobre la imagen de prueba
  ok    caja sobre la imagen de prueba
  ok    gaussiano sobre la imagen de prueba
  ok    gaussiano sobre un canal
  ok    gaussiano sobre 37x41, contra la implementación aparte
  ok    gaussiano_bandas sobre 37x41, contra la implementación aparte
Lectura y escritura:
  ok    gris rechaza una imagen de un canal
  ok    caja sobre un canal escribe P5
Paralelo contra secuencial, imagen de 512x512:
  ok    gris idéntico con uno y con varios hilos
  ok    caja idéntico con uno y con varios hilos
  ok    gaussiano idéntico con uno y con varios hilos
  ok    gaussiano_bandas idéntico con uno y con varios hilos
Tamaños pequeños y bordes, gaussiano:
  ok    gaussiano 1x1: dos pasadas y bandas iguales a la secuencial
  ok    gaussiano 2x3: dos pasadas y bandas iguales a la secuencial
  ok    gaussiano 5x1: dos pasadas y bandas iguales a la secuencial
  ok    gaussiano 1x7: dos pasadas y bandas iguales a la secuencial
  ok    gaussiano 16x16: dos pasadas y bandas iguales a la secuencial
  ok    gaussiano 17x33: dos pasadas y bandas iguales a la secuencial
Sobel:
  ok    sobel sobre la imagen de prueba de 4x3
  ok    sobel sobre 37x41, contra la implementación aparte
  ok    sobel de una imagen constante da cero en todos los píxeles
Sobel, paralelo contra secuencial, imagen de 512x512:
  ok    sobel idéntico a la secuencial con 1 hilos
  ok    gris,gaussiano,sobel idéntica a la secuencial con 1 hilos
  ok    sobel idéntico a la secuencial con 8 hilos
  ok    gris,gaussiano,sobel idéntica a la secuencial con 8 hilos
Tamaños pequeños y bordes, sobel:
  ok    sobel 1x1: paralelo igual a la secuencial
  ok    sobel 2x3: paralelo igual a la secuencial
  ok    sobel 5x1: paralelo igual a la secuencial
  ok    sobel 1x7: paralelo igual a la secuencial
  ok    sobel 16x16: paralelo igual a la secuencial
  ok    sobel 17x33: paralelo igual a la secuencial
Filtro desconocido:
  ok    la cadena con un filtro inexistente se rechaza
Cadenas que no se pueden aplicar:
  ok    sobel se rechaza antes de aplicar nada
  ok    gris,gris se rechaza antes de aplicar nada
  ok    otsu se rechaza antes de aplicar nada

todas las pruebas pasaron
```

### Resultados

Medianas de las cuatro repeticiones útiles del filtro `sobel` (5 repeticiones
por configuración, se descarta la primera) sobre una imagen de 4096x4096 en
grises, de la corrida de `bench/todo.sh`.

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt $e$ |
|---|---|---|---|---|
| 1 | 165.89 | 1.00 | 1.00 | - |
| 2 | 84.17 | 1.97 | 0.99 | 0.015 |
| 4 | 44.71 | 3.71 | 0.93 | 0.026 |
| 8 | 44.22 | 3.75 | 0.47 | 0.162 |

$$
S(p)=\frac{T(1)}{T(p)}\qquad E(p)=\frac{S(p)}{p}
$$

**Lectura.**

- Sobel escala casi linealmente hasta 4 hilos: 1.97x con 2 y 3.71x con 4, con
  eficiencia de 0.99 y 0.93.
- De 4 a 8 hilos el tiempo no cambia (44.71 y 44.22 ms): el speedup se queda en
  3.75x y la eficiencia cae a 0.47. Con 8 núcleos físicos se esperaba que 8 hilos
  siguieran mejorando, así que la hipótesis de "faltan núcleos" no explica este
  resultado. Lo que sí se midió (perfilado, abajo) es que con 8 hilos el 41.9 %
  de los ciclos corre en núcleos eficientes (2.8 % con 4 hilos), los ciclos
  totales suben 16 % y el IPC baja de 5.22 a 4.37. Eso es compatible con que,
  con `schedule(static)`, cada hilo recibe la misma cantidad de filas y los
  hilos que caen en núcleos más lentos terminan después y retrasan al resto. No
  se probó: habría que repetir con `schedule(dynamic)` o fijando los hilos a
  núcleos de rendimiento.
- $e(p)$ es 0.015 con 2 hilos y 0.026 con 4: la fracción que no se reparte es
  de unos pocos por ciento (inicialización a cero de la salida y *fork-join*,
  sin medir por separado). A 8 hilos sube a 0.162. Cuando $e$ crece con $p$ no
  es una fracción secuencial fija sino un costo que aparece con más hilos.
- Comparado con los otros filtros de esta misma corrida, Sobel es el que mejor
  escala hasta 4 hilos (3.71x contra 2.55x del gaussiano de dos pasadas, 3.32x
  del de bandas y 1.90x de Otsu).

### Perfilado

Herramienta: `perf stat`, sobre el binario `arnes` (no sobre el código fuente:
el perfilador mide el programa ya compilado mientras corre el filtro). Es la
misma máquina y la misma imagen, en la corrida de `bench/todo.sh`:

```bash
for h in 1 2 4 8; do
  OMP_NUM_THREADS=$h LC_ALL=C perf stat -r 3 -e task-clock,cycles,instructions,cache-references,cache-misses \
      ./arnes sobel /tmp/medicion_gris.pgm 5 > /dev/null 2> /tmp/perf_sobel_$h.txt
done
python3 bench/tabla_perf.py /tmp/perf_sobel_[0-9].txt
```

`perf stat` repite el proceso 3 veces (`-r 3`); cada proceso lee la imagen y
ejecuta el filtro 5 veces, y los contadores y el tiempo transcurrido son el
promedio por proceso. El IPC se calcula como instrucciones / ciclos y el
porcentaje de fallos como cache-misses / cache-references. Los tiempos
transcurridos incluyen las cinco repeticiones y la lectura de la imagen, por eso
no son comparables con las medianas de la tabla de Resultados.

En un CPU híbrido `perf` reparte cada evento en `cpu_core/` (núcleos de
rendimiento) y `cpu_atom/` (eficientes), y cada contador solo corre parte del
tiempo. `bench/tabla_perf.py` deshace ese escalado, suma los dos tipos y agrega
la columna "ciclos en núcleos eficientes".

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 4.078 | 21.247 | 5.210 | 2.172 | 46.69 | 0.3 | 1.00 | 0.9316 |
| 2 | 4.085 | 21.372 | 5.231 | 2.073 | 44.76 | 1.1 | 1.94 | 0.4829 |
| 4 | 4.095 | 21.376 | 5.220 | 2.190 | 44.60 | 2.8 | 3.66 | 0.2691 |
| 8 | 4.769 | 20.856 | 4.373 | 2.984 | 51.96 | 41.9 | 5.92 | 0.2449 |

Con 1, 2 y 4 hilos las instrucciones totales (21.2 a 21.4 mil millones), los
ciclos (4.08 a 4.10 mil millones) y el IPC (5.21 a 5.23) casi no cambian: la
paralelización no agrega trabajo, y el filtro pasa su tiempo calculando. Los
fallos de caché son pocos (unos 0.1 por cada mil instrucciones) y no crecen con
los hilos hasta 4.

Con 8 hilos cambia el perfil: las instrucciones siguen iguales (20.9 mil
millones), pero los ciclos suben 16 % (4.095 a 4.769), el IPC baja a 4.37, los
fallos de caché pasan de 2.2 a 3.0 millones y el 41.9 % de los ciclos corre en
núcleos eficientes. Las CPUs utilizadas son 5.92 de 8 posibles. El mismo
trabajo cuesta más ciclos y ocupa menos los núcleos, algo compatible con hilos
repartidos en núcleos de distinto rendimiento y con la carga repartida por
igual; el contador no prueba la causa. En el tiempo transcurrido de `perf`
(0.2691 s con 4 hilos y 0.2449 s con 8, 3.46x y 3.80x contra 1 hilo) la
diferencia entre 4 y 8 hilos es de 9 %, mientras que en la mediana del arnés es
casi nula; la tendencia, poca ganancia de 4 a 8, es la misma.

### Optimización de localidad

No se aplicó una optimización de localidad a Sobel. Con 1, 2 y 4 hilos el IPC es
cercano a 5.2 y los fallos de caché no crecen, de modo que el perfilado no
muestra un límite de memoria que una optimización de localidad pueda corregir;
el aumento de fallos con 8 hilos (de 2.2 a 3.0 millones) viene junto con la
caída del IPC y la ocupación de núcleos eficientes, y esos contadores no
separan una causa de la otra. Además, calcular $g_x$ y $g_y$ en un solo
recorrido ya forma parte de la implementación base. La optimización del equipo
se aplicó al gaussiano (ver su sección).


## Histograma, ecualización y umbral de Otsu

> Metodología y máquina: las declaradas al comienzo de este archivo (imagen de
> 4096x4096, 5 repeticiones, se descarta la primera y se toma la mediana de las
> cuatro restantes, hilos 1, 2, 4 y 8). Otsu recibe una imagen de un canal, así
> que se mide sobre la imagen ya convertida a grises.

### Qué calcula

El histograma cuenta cuántos píxeles hay con cada intensidad, $h(v)$ para
$v\in[0,255]$. Otsu escoge el umbral $t^*$ que mejor separa la imagen en dos
clases, fondo y objeto, maximizando la varianza entre clases:

$$
\sigma_B^2(t)=\omega_0(t)\,\omega_1(t)\,\big(\mu_0(t)-\mu_1(t)\big)^2
\qquad
t^*=\arg\max_{0\le t<255}\sigma_B^2(t)
$$

con $\omega_0(t)=\sum_{v\le t}h(v)/N$, $\omega_1=1-\omega_0$, y $\mu_0$, $\mu_1$
las medias de intensidad de cada clase. La salida es binaria:

$$
O(x,y)=\begin{cases}0 & I(x,y)\le t^*\\ 255 & \text{en otro caso}\end{cases}
$$

El patrón es una **reducción** (el histograma) seguida de un **barrido** de 255
umbrales y de un **map** (la binarización).

```mermaid
flowchart LR
    A["Imagen de un canal"] --> B["Histograma h(v)<br/>reducción: paralela"]
    B --> C["Barrido de 255 umbrales<br/>secuencial"]
    C --> D["Binarización<br/>map por filas: paralela"]
    D --> E["Imagen binaria 0 / 255"]
```

### Decisiones de implementación

- **Pesos en píxeles, no en fracciones.** El código maximiza
  $w_0\,w_1\,(\mu_0-\mu_1)^2$ con $w_0=N\omega_0$ y $w_1=N\omega_1$. Difiere de
  la fórmula del enunciado en el factor constante $1/N^2$, que no cambia el
  $\arg\max$, y evita dividir entre $N$ en cada umbral.
- **Contadores enteros** (`uint64_t`). El histograma y las sumas del barrido son
  enteras, así que el resultado no depende del orden en que los hilos acumulen
  (convención 3 del enunciado). Las únicas operaciones en coma flotante son las
  de la varianza, y son idénticas en todas las versiones porque todas llaman a
  la misma función `umbral_otsu` sobre el mismo histograma.
- **Empates.** Gana el primer umbral con varianza máxima (comparación estricta
  `>`). El enunciado no fija este caso, así que es una decisión propia.
- **Imagen de un solo nivel.** No hay división posible (una de las dos clases
  queda vacía), y la función devuelve $t^*=0$. Una imagen uniforme de valor $v>0$
  sale toda en 255, y una toda en 0 sale toda en 0.
- **Entrada de un canal.** Si recibe una imagen de color, `otsu` se rechaza con
  `otsu espera una imagen de un canal`.

Las versiones, en `motor/src/filtros.cpp`:

| Versión | Qué hace |
|---|---|
| `otsu_secuencial` | histograma con un hilo, barrido y binarización |
| `otsu_paralelo` | histograma con **un arreglo privado por hilo** y suma al final; barrido secuencial; binarización con `omp parallel for` por filas |
| `otsu_atomico` | histograma **compartido** protegido con `omp atomic`; se usa solo para la comparación de más abajo |

### Paralelización

**Histograma (reducción).** Todos los píxeles escriben sobre los mismos 256
contadores. La versión ingenua los protege con `#pragma omp atomic`: es
correcta, pero cada incremento es una instrucción atómica y los hilos compiten
por las mismas líneas de caché, de modo que el recorrido se serializa en la
práctica. La versión pedida por el enunciado da a cada hilo su propio histograma
y los suma al final:

```cpp
std::vector<Contadores> privados(hilos);            // uno por hilo, en cero
#pragma omp parallel num_threads(hilos)
{
    std::uint64_t* mio = privados[omp_get_thread_num()].h;
    #pragma omp for schedule(static)
    for (int y = 0; y < e.alto; ++y)
        for (int x = 0; x < e.ancho; ++x) ++mio[fila[x]];
}
// suma de los histogramas privados, 256 valores por hilo
```

El reparto va sobre las **filas**, por la misma razón que en Sobel: la imagen
está por filas, un píxel es un byte, y una línea de caché de 64 bytes trae 64
píxeles consecutivos. Cada hilo recibe una banda contigua y recorre la imagen en
el orden en que está en memoria. `schedule(static)` basta porque el costo por
píxel es uniforme.

**False sharing entre los histogramas privados.** Cada histograma privado ocupa
$256\times 8=2048$ bytes, es decir, 32 líneas de caché de 64 bytes. La
estructura `Contadores` se declara con `alignas(64)`, así que cada histograma
empieza en una frontera de línea de caché y ninguna línea queda compartida entre
dos hilos, aunque los histogramas estén contiguos dentro del `std::vector`. Sin
esa alineación, el final de un histograma y el comienzo del siguiente podrían
caer en la misma línea, y dos hilos que escriben en ella se invalidarían la
caché mutuamente sin compartir ningún dato. El costo de la solución es solo
memoria: 2 KB por hilo.

**Binarización (map).** Cada píxel de salida depende solo del de entrada en la
misma posición. Se reparte por filas con `omp parallel for schedule(static)`.

**Barrido de umbrales.** Se deja **secuencial**: son 255 iteraciones de unas
pocas operaciones, despreciables frente a los $16\,777\,216$ píxeles de la
imagen, y repartirlas costaría más en sincronización de lo que ahorraría. Es el
argumento de la Ley de Amdahl que pide el enunciado; la estimación medida está
más abajo.

### Corrección

`make pruebas` (`tests/pruebas.sh`) compara:

- `otsu` y `otsu_atomico` contra la salida de `tests/esperado_otsu.py`, una
  implementación aparte, sobre la imagen de 4x3 y sobre la de 37x41;
- una imagen constante de valor 200, que debe salir toda en 255, y una imagen
  bimodal (10 píxeles en 20 y 10 en 220), que debe salir mitad 0 y mitad 255;
- `otsu`, `otsu_atomico` y la cadena completa `gris,gaussiano,sobel,otsu`,
  paralelos contra la secuencial en 512x512, con `OMP_NUM_THREADS=1` y `8`;
- tamaños de 1x1, 2x3, 5x1, 1x7, 16x16 y 17x33: `otsu` paralelo y atómico
  contra la secuencial;
- que `otsu` sobre una imagen de color se rechace antes de aplicar nada.

### Resultados

Medianas de las cuatro repeticiones útiles, imagen de 4096x4096 en grises.
Las tablas de esta sección salen de `python3 bench/informe.py` sobre
`mediciones/motor.csv`, en la misma corrida que las del gaussiano y Sobel.

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt $e$ |
|---|---|---|---|---|
| 1 | 11.36 | 1.00 | 1.00 | - |
| 2 | 6.17 | 1.84 | 0.92 | 0.086 |
| 4 | 5.99 | 1.90 | 0.47 | 0.370 |
| 8 | 8.00 | 1.42 | 0.18 | 0.662 |

**Histograma privado contra histograma compartido con `atomic`**, a igual
número de hilos:

| hilos | privado (ms) | atómico (ms) | el privado es más rápido |
|---|---|---|---|
| 1 | 11.36 | 76.04 | 6.70x |
| 2 | 6.17 | 48.24 | 7.82x |
| 4 | 5.99 | 49.38 | 8.24x |
| 8 | 8.00 | 53.74 | 6.72x |

**Cadena completa** `gris,gaussiano,sobel,otsu`:

| hilos | mediana (ms) | speedup | eficiencia | Karp-Flatt $e$ |
|---|---|---|---|---|
| 1 | 328.37 | 1.00 | 1.00 | - |
| 2 | 175.85 | 1.87 | 0.93 | 0.071 |
| 4 | 106.52 | 3.08 | 0.77 | 0.099 |
| 8 | 108.32 | 3.03 | 0.38 | 0.234 |

### Gráfica de speedup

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

**Lectura.**

- Con **un solo hilo** la versión atómica ya es 6.70 veces más lenta (76.04
  contra 11.36 ms): ahí no hay competencia entre hilos, así que esa diferencia
  es el costo de cada instrucción atómica sobre $16\,777\,216$ incrementos.
- Al subir los hilos el privado mejora de 11.36 a 5.99 ms con 4 hilos y
  empeora a 8.00 ms con 8. El atómico baja de 76.04 a 48.24 ms con 2 hilos y
  queda entre 49.38 y 53.74 ms con 4 y 8. La brecha entre los dos sube de 6.70x
  a 8.24x con 4 hilos y baja a 6.72x con 8, porque el privado también empeora
  ahí; la divergencia hasta 4 hilos es la contención sobre los mismos 256
  contadores.
- La comparación de speedups no favorece al atómico aunque su base de un hilo
  sea mala: su speedup es 1.58 con 2 hilos, 1.54 con 4 y 1.41 con 8, peor que el
  del privado hasta 4 hilos (1.84 y 1.90) y similar con 8 (1.42). Aun así la
  comparación se hace sobre tiempos absolutos.
- Otsu es el filtro que peor escala en esta máquina: con 8 hilos su eficiencia
  es 0.18, contra 0.31 del gaussiano de dos pasadas, 0.38 de la cadena, 0.47 del
  gaussiano por bandas y 0.47 de Sobel. Con 6 ms de duración total, cualquier
  costo fijo (inicialización de la salida, creación del equipo de hilos) pesa
  mucho más que en los filtros de 40 a 300 ms.
- La cadena completa tarda 328.37 ms con un hilo, menos que la suma de las
  tablas individuales (312 + 166 + 11 ms), porque en la cadena el gaussiano se
  aplica sobre la imagen ya convertida a grises (un canal) y no sobre la de
  color. Su speedup con 4 hilos (3.08) queda entre el del gaussiano (2.55) y el
  de Sobel (3.71).

### Fracción secuencial (Ley de Amdahl)

Dentro de la llamada cronometrada hay tres partes que no se reparten: la
inicialización a cero de la imagen de salida (`resize`), la suma de los
histogramas privados y el barrido de 255 umbrales. Con $f$ la fracción
secuencial y $S(p)$ el speedup medido,

$$
S(p)=\frac{1}{f+\frac{1-f}{p}}
\qquad\Rightarrow\qquad
f=\frac{1/S(p)-1/p}{1-1/p}
$$

Cronometrando solo el barrido (`barrido_otsu` del arnés, promedio de 20 000
llamadas sobre el histograma de la imagen de medición) se obtuvo 0.55 µs, que
son el 0.00486 % del tiempo total con 1 hilo (11.36 ms). Con los speedups
medidos, $f$ vale 0.086 con 2 hilos, 0.370 con 4 y 0.662 con 8.

El barrido de umbrales no explica esas fracciones: es cinco órdenes de magnitud
menor. Además $f$ no es constante, crece con los hilos (0.086, 0.370, 0.662),
y una fracción secuencial fija daría el mismo valor para todo $p$. Lo que crece
con los hilos es un costo que se suma a la parte repartida: coordinación del
equipo de hilos, ancho de banda o los núcleos eficientes (con 4 y 8 hilos el
43.0 % y el 54.1 % de los ciclos corre en ellos, según el perfilado). La
inicialización de la salida sí es secuencial, pero no se cronometró aparte, así
que no se puede decir cuánto de $f$ le corresponde.

### Perfilado

Herramienta: `perf stat` sobre `arnes`, con los mismos eventos y el mismo
formato que en Sobel. `bash bench/todo.sh` corre esto mismo si `perf` está
instalado y deja `/tmp/perf_otsu_<hilos>.txt`,
`/tmp/perf_otsu_atomico_<hilos>.txt` y `/tmp/perf_otsu_sin_relleno_<hilos>.txt`;
`python3 bench/tabla_perf.py /tmp/perf_otsu_[0-9].txt` arma la tabla (y lo mismo
con `perf_otsu_atomico_` y `perf_otsu_sin_relleno_`). A mano:

```bash
./motor gris /tmp/medicion.ppm /tmp/medicion_gris.pgm
for f in otsu otsu_atomico otsu_sin_relleno; do
  for h in 1 2 4 8; do
    OMP_NUM_THREADS=$h LC_ALL=C perf stat -r 3 \
      -e task-clock,cycles,instructions,cache-references,cache-misses \
      ./arnes $f /tmp/medicion_gris.pgm 5 > /dev/null 2> /tmp/perf_${f}_$h.txt
  done
done
```

Histograma privado (`otsu`):

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.287 | 1.280 | 4.454 | 2.759 | 47.54 | 0.9 | 0.99 | 0.0691 |
| 2 | 0.295 | 1.298 | 4.398 | 2.866 | 47.56 | 4.9 | 1.58 | 0.0467 |
| 4 | 0.308 | 1.217 | 3.954 | 3.735 | 52.42 | 43.0 | 2.13 | 0.0408 |
| 8 | 0.333 | 1.262 | 3.783 | 4.047 | 52.62 | 54.1 | 3.93 | 0.0438 |

Histograma compartido con `atomic` (`otsu_atomico`):

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 1.816 | 1.478 | 0.814 | 2.548 | 45.71 | 0.6 | 1.00 | 0.4173 |
| 2 | 2.208 | 1.447 | 0.655 | 2.797 | 28.75 | 0.5 | 1.93 | 0.2639 |
| 4 | 3.814 | 1.445 | 0.379 | 3.274 | 14.26 | 4.1 | 3.42 | 0.2692 |
| 8 | 6.939 | 1.446 | 0.208 | 4.450 | 10.49 | 40.0 | 6.56 | 0.2969 |

**Conclusión.**

- **Mismo trabajo, distinto costo.** Las instrucciones son casi iguales (1.28
  contra 1.48 mil millones con un hilo, 1.26 contra 1.45 con ocho), pero los
  ciclos con un hilo son 1.816 contra 0.287 mil millones y el IPC 0.814 contra
  4.454. El número que explica la diferencia es el IPC: cada incremento atómico
  detiene al procesador.
- **El atómico empeora con los hilos.** Sus ciclos suben de 1.816 a 6.939 mil
  millones de 1 a 8 hilos con las instrucciones casi constantes (1.478 a 1.446),
  y el IPC cae de 0.81 a 0.21: los hilos esperan por las mismas líneas de caché.
  Las CPUs utilizadas son altas (6.56 con 8 hilos), es decir, esa espera cuenta
  como tiempo ocupado y no como inactividad.
- **El privado casi no cambia en ciclos** (0.287 a 0.333 mil millones, +16 %),
  pero el IPC baja de 4.45 a 3.78 y las CPUs utilizadas solo llegan a 3.93 con 8
  hilos (2.13 con 4): en un proceso de unos 57 ms de medición más la lectura de
  la imagen, buena parte del tiempo es secuencial o de arranque.
- **Con 4 y 8 hilos el 43.0 % y el 54.1 % de los ciclos del privado corre en
  núcleos eficientes.** Es compatible con que el privado no mejore de 4 a 8
  hilos (y empeore en tiempo), pero no lo prueba.
- Los fallos de caché del privado suben de 2.76 a 3.74 millones al pasar de 1 a
  4 hilos, y el porcentaje de fallos se mantiene entre 47 % y 53 %. No se ve un
  aumento que explique por sí solo que el privado no escale: se reportan como
  dato, sin atribuirles la causa.

### Optimización de localidad

Con la tabla de eficiencia de todos los filtros de la corrida final, el que peor
escala a 8 hilos es Otsu (0.18; gaussiano de dos pasadas 0.31, cadena 0.38,
bandas 0.47, Sobel 0.47), así que se aplica la **opción A**: los histogramas
privados con relleno a 64 bytes (`alignas(64)` en `Contadores`) son la
optimización de localidad, porque separan los contadores de cada hilo para que
no compartan línea de caché.

Para medir el antes y el después existe `otsu_sin_relleno`, que hace lo mismo que
`otsu_paralelo` pero con los histogramas de los hilos uno tras otro en un solo
arreglo, sin alinear. Cada histograma mide 2048 bytes, múltiplo de 64, así que
solo comparte línea de caché con el siguiente en el borde, y solo si el arreglo
no arranca en una frontera de 64 bytes. Por eso lo esperable es una diferencia
pequeña.

| hilos | sin relleno (ms) | con relleno (ms) | mejora |
|---|---|---|---|
| 1 | 12.29 | 11.36 | 1.08x |
| 2 | 6.79 | 6.17 | 1.10x |
| 4 | 5.88 | 5.99 | 0.98x |
| 8 | 6.36 | 8.00 | 0.79x |

Perfilado de la versión sin relleno (`otsu_sin_relleno`):

| hilos | ciclos (mil millones) | instrucciones (mil millones) | IPC | fallos de caché (millones) | fallos (%) | ciclos en núcleos eficientes (%) | CPUs utilizadas | tiempo transcurrido (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.314 | 1.390 | 4.432 | 2.765 | 47.71 | 0.0 | 0.99 | 0.0727 |
| 2 | 0.320 | 1.389 | 4.348 | 2.896 | 47.95 | 6.4 | 1.59 | 0.0484 |
| 4 | 0.333 | 1.357 | 4.079 | 3.908 | 54.21 | 30.6 | 2.20 | 0.0402 |
| 8 | 0.383 | 1.350 | 3.523 | 4.136 | 52.87 | 48.5 | 3.97 | 0.0457 |

**Lectura.** El relleno no produce una mejora medible en Otsu:

- Con **un hilo** no puede haber *false sharing*, y aun así la versión sin
  relleno es 8 % más lenta (12.29 contra 11.36 ms). El perfilado muestra por qué:
  tiene 8.6 % más instrucciones (1.390 contra 1.280 mil millones) y los mismos
  fallos de caché (2.765 contra 2.759 millones). La diferencia viene del código
  generado y no de la caché, y marca un piso de ruido de 8 a 10 %.
- Con **4 hilos** la diferencia es nula (0.98x) y con **8 hilos** la versión
  sin relleno es más rápida (6.36 contra 8.00 ms), al revés de lo que predice la
  hipótesis. En `perf`, con 8 hilos la versión sin relleno gasta más ciclos
  (0.383 contra 0.333 mil millones), así que la tabla de tiempos y la de
  contadores no coinciden. Eso, junto con la variación entre corridas descrita
  en los límites (Otsu con 8 hilos dio 6.85 ms en una corrida anterior y 8.00 ms
  en esta), indica que a 8 hilos las diferencias de tiempo están dentro del
  ruido.
- Los fallos de caché con 4 y 8 hilos son casi iguales en las dos versiones
  (3.908 contra 3.735 y 4.136 contra 4.047 millones, de 2 % a 5 % de
  diferencia): no hay una señal de líneas de caché compartidas.

La conclusión es que, con histogramas de 2048 bytes, el relleno de 64 bytes no
mejora Otsu de forma distinguible del ruido en esta máquina. Se conserva en el
código porque es correcto, barato (2 KB por hilo) y elimina el riesgo por
construcción, no porque se haya medido una ganancia.

**Optimización de localidad del gaussiano.** La que sí produjo mejora medida es
la del gaussiano (bandas, sección anterior): 1.40x con 4 hilos y 1.59x con 8, y
4.8 veces menos fallos de caché con 1 hilo (70.8 a 14.7 millones).
