# Arquitectura del servicio

El servicio tiene tres componentes y cada uno vive en su propio contenedor: un
despachador que reparte el lote, un trabajador que se replica y un
almacenamiento que solo monta el despachador.

```mermaid
flowchart LR
    subgraph red["Red de Compose o clúster de Kubernetes"]
        direction LR
        D["Despachador<br/>(Python, 1 réplica)"]
        S(("Service / nombre<br/>trabajador:8000"))
        T1["Trabajador<br/>Python + motor C++"]
        T2["Trabajador<br/>Python + motor C++"]
        T3["Trabajador<br/>Python + motor C++"]
        V[("Almacenamiento<br/>entrada/ y salida/")]
    end
    V -- "lee el lote y escribe las salidas" --- D
    D -- "POST /procesar?filtros=..." --> S
    S --> T1
    S --> T2
    S --> T3
```

El despachador pide siempre al mismo nombre, `http://trabajador:8000`, y la capa
de red escoge la réplica: con Compose lo hace la resolución de nombres del
servicio, y en Kubernetes el `Service` de tipo `ClusterIP`. Subir el número de
trabajadores no cambia una línea del despachador. Los trabajadores no comparten
estado, así que el número de réplicas es el único parámetro que cambia entre
una medición y la siguiente.

## Trabajador (`trabajador/trabajador.py`)

Servidor HTTP en Python (solo biblioteca estándar) que llama al binario del
motor con `subprocess`, sin shell. Cada petición escribe la imagen en una
carpeta temporal, corre el motor y devuelve el resultado. El cómputo de los
filtros se hace en C++, no en Python.

| Ruta | Descripción |
|---|---|
| `GET /healthz` | 200 si el proceso está vivo. Es la sonda de *liveness*. (`/salud` queda como alias.) |
| `GET /readyz` | 200 solo si el binario del motor está presente y responde; si no, 503. Es la sonda de *readiness*. |
| `POST /procesar?filtros=gris,gaussiano` | cuerpo: PPM o PGM en crudo (`application/octet-stream`); respuesta: la imagen resultante (P5 o P6) |

La respuesta de `/procesar` trae las cabeceras `X-Tiempo-Ms` (lo que tardó el
motor), `X-Hilos` (hilos de OpenMP con que corrió) y `X-Trabajador` (el nombre
del contenedor que la atendió, que permite comprobar que el reparto llega a
todas las réplicas).

| Código | Cuándo |
|---|---|
| 200 | listo |
| 400 | cadena inválida, filtro desconocido o imagen ilegible; el cuerpo trae el motivo del motor |
| 411 / 413 | falta `Content-Length` / imagen mayor que `MAX_BYTES` |
| 501 | filtro sin implementar |
| 503 | `/readyz`: el motor no está disponible |
| 504 | el motor pasó de `TIEMPO_MAX` |
| 500 | el motor terminó de forma inesperada |

Atiende una imagen a la vez (`MAX_CONCURRENTES=1`), porque OpenMP ya usa todos
los hilos de la réplica y dos imágenes a la vez solo se estorban; las demás
peticiones esperan su turno. Las sondas se responden en otros hilos
(`ThreadingHTTPServer`), de modo que una réplica ocupada no se ve como caída.
El nombre del filtro se valida con `^[a-z_]+(,[a-z_]+)*$` antes de pasarlo al
motor.

Variables: `PUERTO` (8080; en el contenedor 8000), `MOTOR`, `HILOS` (fija
`OMP_NUM_THREADS` del motor), `TIEMPO_MAX` (120 s), `MAX_BYTES`,
`MAX_CONCURRENTES`.

## Despachador (`despachador/despachador.py`)

Lee las imágenes de una carpeta, las reparte, recoge las salidas, las escribe y
reporta el throughput.

- Mantiene varias peticiones en vuelo: `--concurrencia N` (variable
  `CONCURRENCIA`) lanza N hilos por URL, que toman la siguiente imagen de una
  cola común apenas terminan la anterior. Con una sola URL (el nombre del
  servicio) eso mantiene ocupadas a todas las réplicas.
- Antes de empezar consulta `/healthz` (o `/salud`) y omite a los que no
  responden. Con `--esperar S` aguanta hasta S segundos a que aparezca alguno,
  porque en Kubernetes el Job puede arrancar antes que las réplicas.
- Si un trabajador deja de contestar a mitad del lote, su imagen vuelve a la
  cola (hasta `--reintentos` veces) y a ese hilo no se le envía más.
- Un 400 o un 501 no se reintenta: otra réplica daría la misma respuesta.
- Imprime una tabla por imagen y, al final, la fila de throughput con el formato
  de `mediciones/servicio.csv` (`entorno,trabajadores,concurrencia,imagenes,segundos`);
  con `--servicio-csv` la agrega a ese archivo.

El despachador no sabe cuántas réplicas hay detrás de la URL, y así debe ser;
`--n-trabajadores` (variable `N_TRABAJADORES`) solo rotula la fila del reporte.

```console
$ python3 despachador/despachador.py --trabajadores http://trabajador:8000 \
      --filtros gris,gaussiano,sobel,otsu --entrada /datos/entrada --salida /datos/salida \
      --concurrencia 8 --entorno local --n-trabajadores 4
```

`bash despachador/pruebas.sh` levanta dos trabajadores reales y revisa el
reparto, el contrato (sondas y cabeceras), la concurrencia, la recuperación
ante una caída y los errores; cada salida se compara byte a byte con la del
motor corrido directamente.

## Almacenamiento

Un volumen con `entrada/` y `salida/` que **solo monta el despachador**. Los
trabajadores no tocan disco compartido: reciben la imagen en el cuerpo de la
petición y devuelven el resultado en la respuesta. Por eso se pueden replicar
sin coordinación (no hay archivos que dos réplicas puedan pisarse ni un
volumen `ReadWriteMany` que montar), y en Kubernetes basta un volumen
`ReadWriteOnce` para el Job.

## Por qué las imágenes viajan en crudo

Las imágenes van en el cuerpo de la petición como `application/octet-stream` y
no en JSON codificado en base64. Son archivos binarios de varios megabytes, y
base64 agrega un tercio de tamaño y obliga a una conversión por petición, en el
despachador y en el trabajador, que no aporta nada: HTTP transporta bytes
sin problema. Con el PPM en crudo el cuerpo es exactamente el archivo que el
motor sabe leer.
