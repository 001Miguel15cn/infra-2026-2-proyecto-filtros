# Despachador: reparte el lote entre los trabajadores. Lleva también el
# generador de imágenes (motor/bench/generar), que escribe el lote de
# medición en el volumen la primera vez, porque las imágenes no se versionan.
#
# Contexto de construcción: la RAÍZ del repositorio.
#
#   docker build -f despachador/Dockerfile -t despachador:local .

# --- Etapa 1: compilar el generador -----------------------------------------
FROM debian:trixie-slim AS compilar
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ make \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY motor/Makefile motor/Makefile
COPY motor/src/imagen.cpp motor/src/imagen.hpp motor/src/
COPY motor/bench/generar.cpp motor/bench/generar.cpp
RUN make -C motor generar

# --- Etapa 2: imagen final --------------------------------------------------
FROM debian:trixie-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 libstdc++6 libgomp1 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --no-create-home app \
 && mkdir /datos && chown app /datos
COPY --from=compilar /src/motor/generar /usr/local/bin/generar
WORKDIR /app
COPY despachador/despachador.py /app/despachador.py
COPY despachador/ejecutar.sh /app/ejecutar.sh
RUN chmod 0755 /app/ejecutar.sh
ENV PYTHONUNBUFFERED=1
# /datos lo monta solo el despachador: entrada/ y salida/.
VOLUME ["/datos"]
USER app
CMD ["/app/ejecutar.sh"]
