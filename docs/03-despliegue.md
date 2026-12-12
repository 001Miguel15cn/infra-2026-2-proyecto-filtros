# Despliegue

Este documento describe los archivos de despliegue que hay en el repositorio.
Los comandos de Docker Compose y las imágenes se pueden validar localmente. La
configuración de autenticación y ejecución real en Google Cloud no está en
`.github/workflows/ci.yml`, que por ahora solo contiene CI del motor y las
pruebas de integración; las evidencias de la nube se dejan como TODO.

## Imágenes Docker

Ambos Dockerfile usan dos etapas sobre `debian:trixie-slim`. La primera instala
`g++` y `make` y compila solo el ejecutable que necesita la imagen. La segunda
parte de una imagen limpia, instala el intérprete Python y las bibliotecas de
ejecución y copia el binario compilado. Separar las etapas evita llevar al
contenedor final el compilador, `make` y los encabezados de desarrollo; por
eso la imagen final contiene lo necesario para ejecutar, no para compilar.

Debian aporta los paquetes que instalan las etapas y `slim` reduce la base
respecto de una instalación completa. El repositorio declara `trixie-slim`
para ambas etapas; no documenta por qué se eligió específicamente Trixie ni
qué compatibilidad concreta motivó esa versión: **TODO:** pegar la decisión
de versión/base y su evidencia de compatibilidad.

En las dos imágenes finales, `libstdc++6` satisface la biblioteca dinámica de
C++ y `libgomp1` es el runtime de OpenMP que requiere el motor. Los procesos
corren como el usuario de sistema `app`, UID `10001`, en vez de como `root`.

El contexto de construcción debe ser la raíz del repositorio, aunque el
Dockerfile esté dentro de `trabajador/` o `despachador/`: ambos necesitan
copiar contenido de `motor/`, que está fuera de esos subdirectorios. Por eso
los comandos usan `-f` para seleccionar el Dockerfile y `.` como contexto.
Usar `./trabajador` como contexto no permitiría copiar `motor/`:

```console
docker build -f trabajador/Dockerfile -t trabajador:local .
docker build -f despachador/Dockerfile -t despachador:local .
```

La imagen del trabajador compila el motor y copia `trabajador.py`. La del
despachador incluye `despachador.py`, el script de entrada y el ejecutable
`generar`: `ejecutar.sh` crea el lote de entrada en `/datos/entrada` si está
vacío y reutiliza las imágenes si el volumen ya contiene un lote.

## Servicio local con Docker Compose

[`deploy/local/docker-compose.yml`](../deploy/local/docker-compose.yml)
declara dos servicios y un volumen nombrado:

- **`trabajador`** construye desde la raíz con `trabajador/Dockerfile`, escucha
  en el puerto de contenedor `8000` y expone ese puerto solo dentro de la red
  de Compose. No publica puertos del anfitrión, de modo que puede escalarse.
  `OMP_NUM_THREADS=2` indica los hilos OpenMP de cada instancia. El healthcheck
  consulta `/healthz`; el despachador espera que el servicio esté saludable.
- **`despachador`** también construye desde la raíz. `URL_TRABAJADOR` apunta al
  nombre estable `trabajador`; Compose distribuye las conexiones entre sus
  instancias. `CONCURRENCIA` limita las peticiones en vuelo. `FILTROS` es la
  cadena aplicada a cada imagen; `ENTORNO` y `N_TRABAJADORES` etiquetan la
  fila de medición (`N_TRABAJADORES` no cambia el escalado real). `NUM_IMAGENES`,
  `ANCHO` y `ALTO` controlan el lote generado y `N_TRABAJADORES` puede
  sobrescribirse desde el entorno.
- El volumen `lote` se monta como `/datos` solo en el despachador, donde se
  crean `entrada/` y `salida/`.

Fragmento de servicios y variables tal como están configurados:

```yaml
services:
  trabajador:
    build:
      context: ../..
      dockerfile: trabajador/Dockerfile
    environment:
      OMP_NUM_THREADS: "2"
    expose:
      - "8000"

  despachador:
    build:
      context: ../..
      dockerfile: despachador/Dockerfile
    environment:
      URL_TRABAJADOR: "http://trabajador:8000"
      CONCURRENCIA: "8"
      FILTROS: "gris,gaussiano,sobel,otsu"
      ENTORNO: "local"
      N_TRABAJADORES: "${N_TRABAJADORES:-1}"
      NUM_IMAGENES: "64"
      ANCHO: "1024"
      ALTO: "1024"
    volumes:
      - lote:/datos
    depends_on:
      trabajador:
        condition: service_healthy
```

La configuración declara `FILTROS=gris,gaussiano,sobel,otsu`; el README del
repositorio indica que Otsu aún no está implementado. **TODO:** antes de
presentar estas ejecuciones como mediciones exitosas, aportar evidencia de la
implementación de Otsu o registrar una cadena de filtros que sí termine sin
fallas.

Para ejecutar un trabajador:

```console
N_TRABAJADORES=1 docker compose -f deploy/local/docker-compose.yml up --build \
  --scale trabajador=1 --abort-on-container-exit --exit-code-from despachador
docker compose -f deploy/local/docker-compose.yml logs despachador
docker compose -f deploy/local/docker-compose.yml down -v
```

Para ejecutar cuatro trabajadores:

```console
N_TRABAJADORES=4 docker compose -f deploy/local/docker-compose.yml up --build \
  --scale trabajador=4 --abort-on-container-exit --exit-code-from despachador
docker compose -f deploy/local/docker-compose.yml logs despachador
docker compose -f deploy/local/docker-compose.yml down -v
```

`--abort-on-container-exit` detiene el servicio cuando termina el despachador;
`--exit-code-from` devuelve el código de ese proceso. `down -v` elimina también
el volumen con el lote, para que la próxima ejecución genere uno nuevo.

## Manifiestos de Kubernetes

Los cuatro archivos de [`deploy/nube/`](../deploy/nube/) declaran:

- [`configmap.yaml`](../deploy/nube/configmap.yaml): valores de ejecución
  (`OMP_NUM_THREADS`, `FILTROS`, `CONCURRENCIA`, `URL_TRABAJADOR`,
  `N_TRABAJADORES`, entorno, tamaño del lote y tiempo de espera del trabajador).
- [`trabajador.yaml`](../deploy/nube/trabajador.yaml): un Deployment con tres
  réplicas y un Service `ClusterIP` llamado `trabajador`. El despachador usa
  `http://trabajador:8000`; el Service es el único mecanismo de reparto entre
  réplicas y no se declara un balanceador externo. La restricción de dispersión
  intenta repartir trabajadores entre nodos, sin impedir la planificación.
- [`almacenamiento.yaml`](../deploy/nube/almacenamiento.yaml): un PVC
  `ReadWriteOnce` de `2Gi` para el lote y los resultados. Solo lo necesita el
  despachador; las réplicas de trabajador reciben y devuelven imágenes por HTTP.
- [`despachador-job.yaml`](../deploy/nube/despachador-job.yaml): un Job que
  ejecuta el lote, con `backoffLimit: 0`, plazo máximo y montaje del PVC en
  `/datos`. El contexto de seguridad configura UID y grupo `10001`, para
  permitir que el usuario sin privilegios escriba en el volumen.

El Deployment reserva por trabajador `cpu: "1"` y `memory: 256Mi`, y limita a
`cpu: "2"` y `memory: 768Mi`. El ConfigMap configura
`OMP_NUM_THREADS: "2"`: se mantiene el límite de CPU igual al número de hilos
OpenMP para evitar que el kernel estrangule esos hilos por un límite menor o
que se configuren más hilos que CPU disponibles para el contenedor. El Job
reserva `250m` de CPU y `128Mi` de memoria y limita a `1` CPU y `512Mi`.
El repositorio no muestra mediciones que justifiquen los valores de memoria o
los requests concretos: **TODO:** adjuntar las mediciones que respaldan esos
requests y limits.

Las sondas HTTP de disponibilidad y salud tienen `timeoutSeconds: 5` y
umbrales de fallo de 3 (readiness) y 6 (liveness), con intervalos de 5 y 10
segundos, respectivamente. Son holgados porque un trabajador procesa una
imagen a la vez; una petición de procesamiento puede mantener ocupada la
réplica y no debe confundirse con una caída. El PVC solicita `2Gi`; la
justificación del manifiesto estima cerca de `260 MiB` para el lote de 64
imágenes de `1024x1024` y sus resultados.

Un Job completado no se vuelve a ejecutar cambiando el mismo objeto. Para una
nueva medición se borra y se aplica de nuevo:

```console
kubectl delete job despachador --ignore-not-found
kubectl apply -f deploy/nube/configmap.yaml
kubectl apply -f deploy/nube/almacenamiento.yaml
kubectl apply -f deploy/nube/trabajador.yaml
kubectl apply -f deploy/nube/despachador-job.yaml
```

Las imágenes de los manifiestos llevan los marcadores
`__IMAGEN_TRABAJADOR__` y `__IMAGEN_DESPACHADOR__`. El flujo de despliegue debe
sustituirlos con `sed` por las referencias de imagen etiquetadas con
`${{ github.sha }}`, el SHA del commit, y no por `latest`. El repositorio no
incluye aún ese flujo ni la ruta del registro: **TODO:** agregar el paso de
construcción/publicación y la sustitución `sed` con la URI real del registro;
pegar el manifiesto renderizado como evidencia.

## Integración continua y despliegue

`.github/workflows/ci.yml` ejecuta en cada push a `main` y en cada pull
request. Hace checkout, compila con `make -C motor` (el Makefile emplea
`-Wall -Wextra`) y ejecuta `make -C motor pruebas` y
`bash despachador/pruebas.sh`. Ese trabajo no usa credenciales ni pasos de
Google Cloud. Un segundo trabajo, `sonar`, corre el análisis estático (ver la
sección de SonarQube).

### Autenticación en Google Cloud

TODO: pegar el método de autenticación configurado (sin exponer secretos), el
proveedor/proyecto y la evidencia del job exitoso de autenticación.

### Flujo de despliegue

TODO: pegar el flujo de build y publicación de ambas imágenes, la sustitución
de marcadores por `sed` con `${{ github.sha }}` y los comandos/resultado de
aplicación de los manifiestos. No usar `latest`.

### Evidencia del rollout

TODO: adjuntar la salida fechada del rollout del Deployment y la comprobación
de que las réplicas quedaron disponibles, junto con el commit desplegado.

### SonarQube

**Cómo está integrado.** Como escáner dentro del flujo de Actions, declarado en
el repositorio (no es la aplicación del *marketplace*):

- [`sonar-project.properties`](../sonar-project.properties) fija el proyecto
  (`infra-2026-2-proyecto-filtros`), las carpetas que se analizan
  (`motor/src`, `motor/bench`, `despachador`, `trabajador`, `deploy`,
  `.github`) y excluye las imágenes y `mediciones/`.
- El trabajo `sonar` de [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)
  hace `checkout` con `fetch-depth: 0` y corre `SonarSource/sonarqube-scan-action@v5`
  contra el servidor de los secretos `SONAR_HOST_URL` y `SONAR_TOKEN`. El token
  vive solo en los secretos del repositorio. En un pull request desde un fork
  no hay secretos y el paso se omite.
- Para analizar en local con el contenedor oficial, `deploy/local/sonarqube-compose.yml`
  levanta `sonarqube:community` y el `sonar-scanner-cli`; el token se pasa por
  variable de entorno.

**Alcance.** La edición Community analiza Python, shell, Dockerfile y YAML, pero
no C++. El código del motor se declara en `sonar.sources` por si se usa
SonarCloud o una edición que lo soporte, y con Community queda sin analizar: los
hallazgos de esta sección vienen del código Python (trabajador, despachador y
scripts de `motor/bench`), los Dockerfile y los YAML.

**Evidencia del análisis.** TODO: pegar la captura del tablero de SonarQube del
proyecto y el enlace o salida de la corrida de Actions del trabajo `sonar`
(fecha, commit y resumen de hallazgos).

**Hallazgos corregidos.** TODO: completar con los dos hallazgos reales que
reportó SonarQube; no describirlos de memoria. Para cada uno:

| # | regla de Sonar y severidad | archivo y línea | commit de la corrección |
|---|---|---|---|
| 1 | TODO | TODO | TODO |
| 2 | TODO | TODO | TODO |

Antes y después del código de cada hallazgo:

```diff
TODO: diff del hallazgo 1 (git show <commit> -- <archivo>)
```

```diff
TODO: diff del hallazgo 2
```

Estado final: TODO (captura del tablero sin esos dos hallazgos abiertos).

### Throughput de los cuatro escenarios

TODO: pegar las salidas de medición completas y reproducibles para Compose con
1 y 4 trabajadores, y GKE con 1 y 3 réplicas. Registrar concurrencia, cantidad
de imágenes, segundos, commit e identificación del entorno; adjuntar capturas
solo como evidencia de ejecución.

| entorno | trabajadores | concurrencia | imágenes | segundos | imágenes/s |
|---|---:|---:|---:|---:|---:|
| local | TODO | TODO | TODO | TODO | TODO |
| local | TODO | TODO | TODO | TODO | TODO |
| GKE | TODO | TODO | TODO | TODO | TODO |
| GKE | TODO | TODO | TODO | TODO | TODO |

El throughput se calcula como
$$\text{imágenes/s}=\frac{\text{imágenes}}{\text{segundos}}.$$

### Gasto del crédito de Google Cloud

TODO: pegar el registro de gasto o la pantalla de facturación del crédito,
con periodo, monto/moneda y servicios asociados. No inferir el gasto a partir
de la configuración del clúster.

### Apagado del clúster

TODO: pegar evidencia fechada de que el clúster y los recursos facturables se
apagaron o eliminaron, además de la comprobación final de recursos activos.
