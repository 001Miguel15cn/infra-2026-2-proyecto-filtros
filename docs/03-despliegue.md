# Despliegue

Este documento describe los archivos de despliegue que hay en el repositorio.
Los comandos de Docker Compose y las imágenes se pueden validar localmente.
La autenticación y el despliegue real en Google Cloud están en
`.github/workflows/desplegar.yml`, separados de `.github/workflows/ci.yml`,
que ejecuta CI del motor y pruebas de integración. Este documento registra
una primera medición en GKE y deja señalados los datos que aún faltan.

## Imágenes Docker

Ambos Dockerfile usan dos etapas sobre `debian:trixie-slim`. La primera instala
`g++` y `make` y compila solo el ejecutable que necesita la imagen. La segunda
parte de una imagen limpia, instala el intérprete Python y las bibliotecas de
ejecución y copia el binario compilado. Separar las etapas evita llevar al
contenedor final el compilador, `make` y los encabezados de desarrollo; por
eso la imagen final contiene lo necesario para ejecutar, no para compilar.

Debian aporta los paquetes que instalan las etapas y `slim` reduce la base
respecto de una instalación completa. Las imágenes usan `trixie-slim` en ambas
etapas y en ambas capas finales porque el motor y las herramientas de medición
validaron un entorno Debian 13 (Trixie): el motor se ejecutó en Debian 13,
las imágenes construidas sobre Trixie terminaron en Docker Compose local y
también llegaron a GKE. Esta evidencia demuestra compatibilidad en los
entornos usados, pero no compara alternativas ni demuestra compatibilidad
con todas las versiones futuras de Debian.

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

La configuración declara `FILTROS=gris,gaussiano,sobel,otsu`. La cadena se
ejecutó correctamente en las mediciones locales: las 64 imágenes terminaron
con HTTP 200 tanto con un trabajador como con cuatro.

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
Los valores anteriores son estimaciones operativas, no un ajuste respaldado
por métricas de uso sostenido. El límite de CPU en el trabajador coincide con
los dos hilos OpenMP, mientras que los límites de memoria dan margen sobre el
request; la elección no se presenta como una optimización demostrada.

Para medir su uso real mientras el trabajador y el Job están activos:

```console
kubectl top nodes
kubectl top pods -A
kubectl get pod -l app=trabajador -o \
  custom-columns='NOMBRE:.metadata.name,CPU_REQUEST:.spec.containers[0].resources.requests.cpu,MEM_REQUEST:.spec.containers[0].resources.requests.memory,CPU_LIMIT:.spec.containers[0].resources.limits.cpu,MEM_LIMIT:.spec.containers[0].resources.limits.memory'
```

El consumo debe conservarse junto con el número de réplicas y la configuración
de `N_TRABAJADORES`; la información disponible no permite asignar el pico real
de memoria a una sola imagen ni justificar todavía los límites sin una corrida
de carga y un muestreo de recursos.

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
`__IMAGEN_TRABAJADOR__` y `__IMAGEN_DESPACHADOR__`. El flujo
[`desplegar.yml`](../.github/workflows/desplegar.yml) los sustituye con `sed`
por imágenes etiquetadas con `${{ github.sha }}` y las publica en Artifact
Registry; no usa `latest`. La evidencia del manifiesto renderizado queda
pendiente.

## Integración continua y despliegue

`.github/workflows/ci.yml` ejecuta en cada push a `main` y en cada pull
request. Hace checkout, compila con `make -C motor` (el Makefile emplea
`-Wall -Wextra`) y ejecuta `make -C motor pruebas` y
`bash despachador/pruebas.sh`. Ese trabajo no usa credenciales ni pasos de
Google Cloud. Un segundo trabajo, `sonar`, corre el análisis estático (ver la
sección de SonarQube).

### Autenticación en Google Cloud

El flujo usa Workload Identity Federation mediante
`google-github-actions/auth@v2`; los valores del proveedor y de la cuenta de
servicio se leen de los secretos `WIF_PROVIDER` y `GCP_SA`. No se guarda una
llave JSON en el repositorio. El proyecto es `keen-gift-517320-b2` y el
Artifact Registry está en `us-central1`. No se incluyen los valores de los
secretos.

### Flujo de despliegue

El flujo `.github/workflows/desplegar.yml` se ejecuta al hacer push a `main` o
manualmente con `workflow_dispatch`. Compila y prueba el motor, construye y
publica las dos imágenes con el SHA del commit, obtiene credenciales del
clúster, sustituye los marcadores de imagen y aplica PVC, ConfigMap y
Deployment. Espera el rollout del Deployment hasta 300 segundos, luego elimina
un Job anterior y aplica `despachador`. El workflow no espera a que el Job
termine ni recopila su log; eso se comprueba manualmente con `kubectl wait` y
`kubectl logs`.

### Evidencia del rollout

El 13 de diciembre de 2026, en GKE Autopilot `filtros-gke` (`us-central1`),
las tres réplicas del trabajador quedaron `Ready` y el Job `despachador`
terminó con `Complete` (1/1; duración Kubernetes: 24 s). La fila emitida por
el despachador fue `gke,3,8,64,2.22`; los 2.22 s son el tiempo medido del
servicio, no la duración total del Job ni del aprovisionamiento del clúster.
En una ejecución posterior con un trabajador, el Job también completó y
produjo `gke,1,8,64,4.30`.

El primer rollout no pudo programar los pods: el autoescalador informó que la
política `constraints/compute.vmExternalIpAccess` bloqueaba IP externas para
las VMs de GKE. Se cambió el clúster a nodos privados con
`gcloud container clusters update filtros-gke --enable-private-nodes`; la
configuración quedó en `enablePrivateNodes: true` y posteriormente aparecieron
nodos `Ready`.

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
scripts de `motor/bench`), los Dockerfile y los YAML. El propio SonarQube lo
avisa en el análisis: "8 unanalyzed C++ files were detected in this project
during the last analysis. C++ cannot be analyzed with your current SonarQube
edition". Tampoco se generaron reportes de cobertura, así que la cobertura es
0.0 % y es la única condición que falla en el Quality gate (ver el estado
final).

**Cómo se corrió.** SonarQube Community Build en un contenedor local, dentro de
un GitHub Codespace, con `deploy/local/sonarqube-compose.yml`, y el escáner
oficial con el token en la variable `SONAR_TOKEN` (nunca en el repositorio):

```bash
docker compose -f deploy/local/sonarqube-compose.yml up -d sonarqube
export SONAR_TOKEN="<token>"
docker compose -f deploy/local/sonarqube-compose.yml run --rm escaner
```

El trabajo `sonar` de Actions no se usó, porque necesita un servidor accesible
desde internet y el de esta sección era local (el trabajo se omite sin los
secretos).

**Evidencia del análisis (antes).** Análisis del 12 de diciembre de 2026 sobre
el commit `a62eb36`: 9 hallazgos abiertos (8 de severidad Medium y 1 Low, 3 h 45
min de esfuerzo estimado) y 679 líneas de código analizadas.

![Tablero de SonarQube antes de corregir](img/sonar-antes-overview.png)

![Lista de hallazgos antes de corregir](img/sonar-antes-issues.png)

Los 9 hallazgos eran:

| regla | archivo | resultado |
|---|---|---|
| `kubernetes:S6865` (token de la cuenta de servicio montado sin necesidad) | `deploy/nube/trabajador.yaml` L33 y `deploy/nube/despachador-job.yaml` L24 | **corregido** |
| `kubernetes:S6897` (sin request de almacenamiento) | `deploy/nube/trabajador.yaml` L34 y `deploy/nube/despachador-job.yaml` L25 | **corregido** |
| `python:S8786` (expresión regular con retroceso super-lineal) | `motor/bench/tabla_perf.py` L52, L54 y L55 | abierto |
| `python:S5332` (uso de HTTP) | `trabajador/trabajador.py` L159 | abierto |
| "Specify a storage limit for this container" | `deploy/nube/despachador-job.yaml` L25 | abierto |

**Hallazgos corregidos.** Se corrigieron dos reglas, cada una en su commit (cada
regla aparecía en los dos archivos de Kubernetes y se corrigió en ambos):

| # | regla de Sonar y severidad | archivo y línea | commit de la corrección |
|---|---|---|---|
| 1 | `kubernetes:S6865`, "Bind this resource's automounted service account to RBAC or disable automounting"; severidad Major (impacto Medium en seguridad y mantenibilidad) | `deploy/nube/trabajador.yaml` L33; `deploy/nube/despachador-job.yaml` L24 | `9b4d13f` |
| 2 | `kubernetes:S6897`, "Specify a storage request for this container"; severidad Major (impacto Medium) | `deploy/nube/trabajador.yaml` L34; `deploy/nube/despachador-job.yaml` L25 | `f71c098` |

Por qué cada corrección es segura:

1. **S6865.** Por defecto Kubernetes monta en cada pod el token de su cuenta de
   servicio, que da acceso a la API del clúster. El trabajador y el despachador
   no llaman a esa API (en `despachador/` y `trabajador/` no aparece ninguna
   referencia a `kubernetes`, `kubectl` ni `serviceaccount`), así que el token
   solo ampliaba la superficie de ataque. Se desactiva con
   `automountServiceAccountToken: false` en el pod.
2. **S6897.** Sin un request de almacenamiento efímero el planificador no sabe
   cuánto disco local necesita cada pod. Se agregó `ephemeral-storage` a los
   `requests`. Los valores (512Mi en el trabajador, 256Mi en el despachador) son
   estimaciones y **no se midieron**; solo reservan, no limitan, para que un
   valor corto no cause desalojos en medio de una medición.

Antes y después de cada corrección (`git show 9b4d13f` y `git show f71c098`):

```diff
commit 9b4d13f  Sonar: kubernetes:S6865, desactivar automount del token de servicio

--- a/deploy/nube/despachador-job.yaml
+++ b/deploy/nube/despachador-job.yaml
@@ -16,6 +16,7 @@ spec:
         app: despachador
     spec:
       restartPolicy: Never
+      automountServiceAccountToken: false
       securityContext:
         runAsNonRoot: true
         runAsUser: 10001
--- a/deploy/nube/trabajador.yaml
+++ b/deploy/nube/trabajador.yaml
@@ -18,6 +18,7 @@ spec:
       labels:
         app: trabajador
     spec:
+      automountServiceAccountToken: false
       securityContext:
         runAsNonRoot: true
         runAsUser: 10001
```

```diff
commit f71c098  Sonar: kubernetes:S6897, request de almacenamiento efimero

--- a/deploy/nube/despachador-job.yaml
+++ b/deploy/nube/despachador-job.yaml
@@ -33,6 +33,7 @@ spec:
             requests:
               cpu: 250m
               memory: 128Mi
+              ephemeral-storage: 256Mi
             limits:
               cpu: "1"
               memory: 512Mi
--- a/deploy/nube/trabajador.yaml
+++ b/deploy/nube/trabajador.yaml
@@ -52,6 +52,7 @@ spec:
             requests:
               cpu: "1"
               memory: 256Mi
+              ephemeral-storage: 512Mi
             limits:
               cpu: "2"
               memory: 768Mi
```

**Estado final (después).** Nuevo análisis tras los dos commits: los hallazgos
bajan de 9 a 5, y ya no aparece ninguno de `S6865` ni de `S6897`.

![Tablero de SonarQube después de corregir](img/sonar-despues-overview.png)

![Lista de hallazgos después de corregir](img/sonar-despues-issues.png)

El Quality gate sigue en **Failed** con una sola condición: cobertura de 0.0 %
frente a un mínimo de 80 % sobre 30 líneas nuevas. Los hallazgos nuevos están en
0, las duplicaciones en 0.0 % y los *security hotspots* en 0. La cobertura no se
corrigió: el proyecto no genera reportes de cobertura y no se excluyeron
archivos de la medición para que el gate pasara.

![Quality gate después de corregir](img/sonar-despues-gate.png)

**Hallazgos que quedan abiertos, y por qué no se corrigieron:**

- **`python:S8786` en `tabla_perf.py` (3).** Son expresiones regulares de un
  script local que lee salidas de `perf` generadas por el propio equipo, sin
  entrada de terceros. No se corrigió por falta de tiempo y por riesgo bajo; es
  la corrección más sencilla que queda.
- **`python:S5332` en `trabajador.py`.** El trabajador atiende por HTTP sin
  cifrar y el tráfico con el despachador viaja así dentro del clúster, por un
  Service interno. Es una limitación real de diseño, no un falso positivo;
  corregirla exigiría certificados y quedó fuera de alcance.
- **Límite de almacenamiento en `despachador-job.yaml`.** No se agregó porque un
  límite de almacenamiento efímero demasiado corto hace que Kubernetes desaloje
  el pod en mitad de una medición, y no se midió el uso de disco.

**Limitaciones del análisis.** SonarQube Community no analizó los 8 archivos de
C++ del motor; no hay reportes de cobertura; y el escáner asumió Python 3.10 a
3.15 por no fijarse `sonar.python.version`.

### Throughput de los cuatro escenarios

Las mediciones locales son la mediana de cinco repeticiones por configuración.
El CSV crudo está en [`mediciones/servicio.csv`](../mediciones/servicio.csv).
Se usó Debian 13 en un Intel Core i5-3470 a 3.20 GHz (4 CPU, 11 GiB de RAM),
Docker 26.1.5 y Compose v5.8.1. La configuración procesó 64 imágenes PPM de
1024x1024 con `gris,gaussiano,sobel,otsu`, concurrencia 8 y
`OMP_NUM_THREADS=2`; el código medido corresponde al commit `36639c8`.

El tiempo del despachador incluye la lectura de las imágenes, las solicitudes
HTTP, el procesamiento y la escritura de resultados; excluye la construcción
de imágenes, la generación del lote y el arranque/health-check de los
contenedores. La máquina tiene cuatro CPU, así que cuatro trabajadores con dos
hilos OpenMP cada uno pueden competir por los mismos núcleos.

| entorno | trabajadores | concurrencia | imágenes | segundos | imágenes/s |
|---|---:|---:|---:|---:|---:|
| local | 1 | 8 | 64 | 3.08 | 20.78 |
| local | 4 | 8 | 64 | 2.32 | 27.59 |
| GKE | 3 | 8 | 64 | 2.22 | 28.83 |
| GKE | 1 | 8 | 64 | 4.30 | 14.88 |

El throughput se calcula como
$$\text{imágenes/s}=\frac{\text{imágenes}}{\text{segundos}}.$$

Cada fila de GKE representa una sola ejecución, no una mediana; faltan
repeticiones en ambas configuraciones. No se concluye que GKE sea más rápido
que la ejecución local: el hardware y el entorno son distintos.

### Gasto del crédito de Google Cloud

Para el despliegue se utilizó una cuenta de facturación de Google Cloud que cuenta con un crédito promocional asociado a la actividad académica **Parallel and distributed infrastructures G51**.

**Información del crédito promocional:**

| Concepto | Valor |
|---|---|
| Crédito asignado | USD $50.00 |
| Crédito disponible | USD $50.00 |
| Porcentaje disponible | 100 % |
| Modalidad | De un solo uso |
| Fecha de inicio | 10 de diciembre de 2026 |
| Fecha de vencimiento | 21 de octubre de 2027 |
| Servicios aplicables | Cualquier servicio de la cuenta de facturación |

**Registro de facturación consultado:**

En Google Cloud Billing → Informes se consultó el periodo comprendido entre el **12 y el 13 de diciembre de 2026**, utilizando la agrupación por servicio.

El informe presentó los siguientes resultados:

- **Periodo consultado:** 12 al 13 de diciembre de 2026.
- **Costo registrado:** USD $0.00.
- **Ahorros registrados:** USD $0.00.
- **Agrupación:** por servicio.

Durante esta consulta no se reflejaron costos asociados a los servicios en el informe.

**Conclusión:** En la consulta realizada, el crédito promocional de USD $50.00 aparecía disponible en su totalidad (100 %), mientras que el informe de facturación del periodo indicado mostraba un costo de USD $0.00. Estos resultados corresponden únicamente al periodo consultado y no permiten establecer el costo acumulado de todo el despliegue.


### Evidencias de facturación de Google Cloud

**Crédito promocional disponible:**

![Créditos de Google Cloud](img/creditos.png)

**Informe de costos:**

![Informe de costos de Google Cloud](img/informe-costos.png)
docs\img\informe-costos.png
**Resumen de costos:**

![Resumen de costos de Google Cloud](img/resumen.costos.png)

### Estado del clúster

**Evidencia del estado del clúster de Kubernetes:**

![Estado del clúster](img/estado-cluster.png)

### Apagado del clúster

TODO: pegar evidencia fechada de que el clúster y los recursos facturables se
apagaron o eliminaron, además de la comprobación final de recursos activos.
