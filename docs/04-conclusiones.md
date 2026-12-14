# 04 · Conclusiones

Este documento resume lo que se hizo, lo que se midió y lo que no se pudo concluir. Ya se obtuvo una primera medición por configuración en GKE; faltan repeticiones, el gasto y la evidencia de apagado.

## 1. Motor de filtros

Se midió el motor en Debian 13 (i5-12450HX, CPU híbrido) con 1, 2, 4 y 8 hilos, 5 repeticiones por punto. La corrida final quedó en 150 filas e incluye la variante `otsu_sin_relleno`. Los contadores `perf` se tomaron para seis variantes: Otsu, Otsu atómico, Otsu sin relleno, Sobel, gaussiano y gaussiano por bandas.

| Hallazgo | Resultado | Lectura |
|---|---|---|
| Otsu es el filtro que peor escala | Eficiencia 0.18 con 8 hilos | La fase secuencial y la reducción de histogramas limitan la ganancia. |
| Relleno de 64 bytes en Otsu | 1.08x (1 hilo), 1.10x (2), 0.98x (4), 0.79x (8) | No hay mejora medible. Con 1 hilo no puede haber false sharing, y la diferencia del 8 % viene de 8.6 % más instrucciones, no de la caché. A 8 hilos la diferencia entra en el ruido entre corridas (Otsu pasó de 6.85 a 8.00 ms entre dos corridas). |
| Gaussiano por bandas | 1.40x con 4 hilos, 1.59x con 8; 4.8 veces menos fallos de caché con 1 hilo | Es la optimización de localidad con efecto medido. |
| Núcleos eficientes | Entre 27 % y 49 % de los ciclos con 8 hilos corren en ellos | Es compatible con que el paso de 4 a 8 hilos no mejore. No se probó como causa. |

Conclusión del motor: la optimización de localidad que funcionó fue la de bandas en el gaussiano. El relleno en Otsu no mejora de forma apreciable y así se reporta. Si el enunciado exige una mejora medida sobre Otsu, habría que probar otra optimización.

## 2. Análisis estático con SonarQube

Se corrió SonarQube Community en un codespace con el escáner del `docker compose` del repo.

- Antes: 9 hallazgos (8 Medium, 1 Low).
- Después: 5 hallazgos.

Hallazgos corregidos, cada uno en su commit:

| Regla | Archivos | Cambio | Commit |
|---|---|---|---|
| `kubernetes:S6865` | `trabajador.yaml`, `despachador-job.yaml` | `automountServiceAccountToken: false`. Ningún servicio usa la API de Kubernetes. | `9b4d13f` |
| `kubernetes:S6897` | `trabajador.yaml`, `despachador-job.yaml` | `ephemeral-storage` en `requests` (512Mi y 256Mi). | `f71c098` |

Los valores de `ephemeral-storage` son estimaciones, no medidas.

Hallazgos que quedan abiertos:

- `python:S8786` (3 veces, `tabla_perf.py`): expresiones regulares con backtracking. Es un script de análisis de mediciones, no parte del servicio.
- `python:S5332` (`trabajador.py`, línea 159): es HTTP dentro de la red del clúster. Pasarlo a HTTPS rompería la comunicación.
- Un hallazgo de límite de almacenamiento efímero (`storage limit`): no se corrigió porque un límite corto haría que Kubernetes desaloje el pod en medio de una medición.

Limitaciones del análisis:

- 8 archivos de C++ quedaron sin analizar, porque la edición Community no los soporta. El motor no tiene análisis estático.
- El Quality gate falla solo por cobertura (0.0 % contra el mínimo de 80 %), porque el proyecto no genera reportes de cobertura. No se alteró la configuración para ponerlo en verde.
- No se fijó `sonar.python.version`.

## 3. Qué se intentó y no funcionó

- **Primer escaneo de SonarQube.** Terminó con `EXECUTION FAILURE` y `401 Unauthorized`. Causa: el token se escribió con los símbolos `<` y `>` dentro de las comillas. Se quitaron y el análisis terminó con `EXECUTION SUCCESS`.
- **Mediciones de Debian que no llegaron al repo.** El `git commit` en el live falló con `Author identity unknown` y no se repitió antes de apagar. Se descubrió al comparar `main` con el informe: faltaban `otsu_sin_relleno`, el `todo.sh` nuevo y el `tabla_perf.py` para CPU híbrido. Se subieron después desde el codespace (commit `a62eb36`). El CSV crudo de 150 filas no se conservó; queda la salida de la corrida en `mediciones/salida-corrida-debian13.md`.
- **Código descomprimido en la carpeta equivocada.** El `unzip` cayó en `~/Downloads/codigo-live/` y no sobre el repo, y el bucle de medición con `2>/dev/null` no mostró que el binario no tenía la variante nueva.
- **Un commit con dos correcciones.** Las dos correcciones de Sonar se subieron juntas en `be74e4f`. Se separaron con `git reset --hard` y `git push --force-with-lease` en dos commits.
- **Primer rollout en GKE.** Los pods quedaron `Pending` porque la política `constraints/compute.vmExternalIpAccess` bloqueaba IP externas para las VMs de Autopilot. Se actualizó el clúster para usar nodos privados; después aparecieron nodos `Ready`, el Deployment quedó en 3/3 y el Job de medición completó. El primer intento del workflow había terminado antes de crear el Job, por lo que se volvió a ejecutar después de que los trabajadores estuvieran listos.

## 4. Límites

- CPU híbrido: los resultados con 8 hilos mezclan núcleos de rendimiento y eficientes.
- Hay variación entre corridas, del orden de la diferencia que se midió en Otsu con 8 hilos.
- Requests y limits de los pods sin respaldo medido, incluido `ephemeral-storage`.
- Sin CSV crudo de la corrida final.
- C++ sin análisis estático y cobertura sin medir.

## 5. Qué se haría distinto

- Verificar que lo medido quedó en el repo antes de apagar el entorno: `git status` limpio y un `git log` que muestre el commit en `origin/main`.
- No silenciar errores (`2>/dev/null`) la primera vez que se corre un comando.
- Configurar la identidad de git al empezar cualquier sesión nueva.
- Guardar el CSV crudo fuera del entorno temporal apenas termina la medición.

## 6. Servicio y nube (avance)

Se midió el servicio local con Docker Compose en Debian 13, Intel Core i5-3470
(4 CPU, 11 GiB de RAM), Docker 26.1.5 y Compose v5.8.1. Con 64 imágenes de
1024x1024, concurrencia 8 y cinco repeticiones por configuración, la mediana
fue 3.08 s con un trabajador (20.78 imágenes/s) y 2.32 s con cuatro (27.59
imágenes/s), una mejora de 1.33x. El CSV crudo está en
[`mediciones/servicio.csv`](../mediciones/servicio.csv). Estos resultados
caracterizan esta PC; no son directamente comparables con el bench del motor
hecho en el i5-12450HX.

- **Throughput en GKE:** con 3 trabajadores, una ejecución dio 2.22 s (28.83 imágenes/s); con 1 trabajador, una ejecución dio 4.30 s (14.88 imágenes/s), sobre 64 imágenes en ambos casos. Cada valor es una muestra única, no una mediana; faltan repeticiones. No se comparan directamente con el resultado local por ser hardware y entorno distintos.
- **Intento fallido del despliegue:** el rollout inicial agotó el timeout por pods `Pending`; la política de IP externa impedía crear nodos. Al pasar Autopilot a nodos privados se aprovisionaron dos nodos y el trabajo terminó.
- **Gasto del crédito de Google Cloud y apagado del clúster, con evidencia:** pendiente.
- **Lecciones del despliegue:** revisar la política de IPs antes de crear el clúster; consultar eventos del autoescalador cuando los pods estén `Pending`; lanzar el Job de medición solo cuando las réplicas estén disponibles.
