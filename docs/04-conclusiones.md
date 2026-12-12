# Conclusiones

## Lectura de las cifras medidas

**Motor.** Con las cifras de `02-motor.md`, los filtros no escalan por el mismo
motivo:

- **Sobel** está limitado por los núcleos. Pasa de 403.3 ms con 1 hilo a 128.1
  ms con 4 (speedup 3.15, eficiencia 0.79). Con 8 hilos sube a 142.9 ms
  (speedup 2.82, eficiencia 0.35). En el perfilado las instrucciones (21.2 a
  21.3 mil millones), los ciclos y el IPC (3.02 a 3.07) casi no cambian con los
  hilos, y los fallos de caché tampoco (1.33 a 1.35 millones). El filtro gasta
  su tiempo calculando, y la máquina solo tiene 4 núcleos físicos: pasar de 4 a
  8 hilos no agrega capacidad (las CPUs activas bajan de 3.89 a 3.66).
- **Gaussiano de dos pasadas** deja de mejorar a partir de 4 hilos (189 ms con
  4 y 190 con 8, speedup 2.44). La intermedia en `double` ocupa unos 400 MB y
  se escribe y se lee entera, así que lo compatible con los datos es un límite
  de memoria. Fusionar las pasadas por bandas lo confirma de forma indirecta:
  con el mismo código de cálculo, el speedup con 8 hilos sube de 2.43 a 3.88 y
  el tiempo de 190 a 82 ms (2.32x). No se midió el ancho de banda por separado,
  de modo que "limitado por memoria" es la explicación más probable y no una
  medida.
- Los dos casos se midieron en máquinas distintas, así que no se comparan entre
  sí; solo se comparan sus tendencias.

**Karp-Flatt.** Sobel da $e\approx 0.09$ con 2 y 4 hilos: cerca del 9 % del
tiempo no se reparte (inicialización a cero de la salida y *fork-join*, sin
medir por separado). A 8 hilos sube a 0.262 por la sobresuscripción.

**Otsu.** El histograma privado por hilo y el compartido con `atomic` dan la
misma salida; lo que cambia es el tiempo. TODO: con las cifras de `02-motor.md`
(tabla privado contra atómico y `perf stat`), decir cuántas veces más lento es
el atómico con 1 y con 8 hilos y qué contador lo explica. El barrido de los 255
umbrales se deja secuencial; TODO: poner la fracción medida (µs y % de $T(1)$).

**Gaussiano separable contra directo.** TODO: con la tabla de un hilo, cuántas
veces más rápida es la separable (10 multiplicaciones por componente contra 25)
y si esa mejora supera lo que aportan los hilos.

**Servicio.** TODO: throughput de los cuatro escenarios (Compose con 1 y 4
trabajadores, GKE con 1 y 3 réplicas), con los hilos por trabajador y la
comparación con el motor. En local, 4 trabajadores de 2 hilos son 8 hilos de
OpenMP en una máquina que, según la declarada, tiene 4 núcleos físicos: el
reparto no crea capacidad nueva, y la lectura tiene que partir de eso.

## Qué se intentó y no funcionó

Solo se anotan los intentos que quedaron registrados en las mediciones:

- **Más hilos que núcleos.** Con 8 hilos en la máquina de 4 núcleos, Sobel
  empeora respecto de 4 (de 128.1 a 142.9 ms) y el gaussiano de dos pasadas no
  mejora (189 contra 190 ms).
- **Bandas de 4 y 8 filas** en el gaussiano: salieron peores que las de 32, y
  de 32 en adelante casi no hubo cambio. Esa prueba se hizo en otra máquina, de
  2 CPU, y no se repitió en la declarada.
- **Optimización de localidad en Sobel:** no se aplicó, porque el perfilado no
  mostró presión de memoria (IPC cerca de 3 y fallos de caché estables con los
  hilos). No se probó y falló: se descartó por la evidencia.
- **Histograma compartido con `atomic`** (Otsu): se implementó como línea base
  de comparación, no como solución. TODO: resultado medido.
- TODO: intentos del despliegue (Compose, imágenes, GKE, Actions, Sonar) con el
  comando, lo observado y la causa comprobada. No inventar ninguno: si algo no
  falló, no va aquí.

## Límites encontrados

- **Cuatro núcleos físicos** y un hilo por núcleo en la máquina de medición: el
  techo de speedup real es 4, y 8 hilos solo sirven para ver la sobresuscripción.
- **Mediciones del gaussiano en otra PC**, distinta de la declarada. Sus
  tablas no se pueden poner al lado de las de Sobel. TODO: se resuelve al
  volver a correr `bench/todo.sh` en la máquina declarada.
- **La causa de la caída a 8 hilos no está aislada.** Los contadores de `perf`
  son compatibles con la sobresuscripción pero no la prueban, y la fracción
  secuencial de Sobel (9 %) es la efectiva de Karp-Flatt, no una medida directa.
- **Un trabajador procesa una imagen a la vez** por defecto
  (`MAX_CONCURRENTES=1`; las sondas del Deployment están holgadas por eso), así que la concurrencia útil del servicio es el número de
  réplicas, no el límite del despachador.
- **Requests y limits sin respaldo medido**: `cpu: 1` de reserva y `2` de
  límite con `OMP_NUM_THREADS=2`, y los valores de memoria, no salieron de
  mediciones del repositorio. TODO: adjuntar la medición o decirlo aquí.
- **SonarQube Community no analiza C++**, así que el código del motor queda sin
  análisis estático con esa edición.
- TODO: límites del crédito de Google Cloud (gasto real) y de la cuota de GKE
  que se hayan encontrado.

## Qué se haría distinto

- **Medir todo en una sola máquina y en una sola corrida desde el principio**
  (`bench/todo.sh` ya existe para eso): el gaussiano, Sobel y Otsu tendrían
  tablas comparables y se podría decir cuál filtro escala peor sin reservas.
- **Cronometrar aparte la parte secuencial** (inicialización de la salida,
  suma de los histogramas, barrido) en lugar de inferirla con Karp-Flatt.
- **Correr `perf stat` también sobre el gaussiano**, antes y después de las
  bandas, para convertir la hipótesis del ancho de banda en una medida (fallos
  de caché y CPUs utilizadas).
- **Repetir el barrido del tamaño de banda** en la máquina declarada, porque el
  valor de 32 filas depende de la caché por núcleo.
- **Fijar requests y limits después de medir** el trabajador con `kubectl top`
  y no antes, y ajustar los hilos de OpenMP al límite de CPU del contenedor.
- **Conectar SonarQube desde el primer commit** para corregir los hallazgos al
  ritmo del código y no al final.
- TODO: lecciones del despliegue con la evidencia que las motiva.
