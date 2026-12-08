# Trabajador: el motor en C++ y la capa HTTP en Python.
#
# El contexto de construcción es la RAÍZ del repositorio, porque la imagen
# necesita motor/ (que está fuera de trabajador/):
#
#   docker build -f trabajador/Dockerfile -t trabajador:local .

# --- Etapa 1: compilar el motor -------------------------------------------
FROM debian:trixie-slim AS compilar
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ make \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY motor/Makefile motor/Makefile
COPY motor/src motor/src
# Solo el objetivo "motor": el Makefile compila con -Wall -Wextra -fopenmp.
RUN make -C motor motor

# --- Etapa 2: imagen final --------------------------------------------------
FROM debian:trixie-slim
# libstdc++6 y libgomp1 son las bibliotecas dinámicas que enlaza el motor
# (ldd motor); sin libgomp1 el binario no arranca.
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 libstdc++6 libgomp1 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --no-create-home app
WORKDIR /app
COPY --from=compilar /src/motor/motor /app/motor
COPY trabajador/trabajador.py /app/trabajador.py

# El enunciado fija http://trabajador:8000. OMP_NUM_THREADS no se fija aquí:
# lo pone Compose o el ConfigMap, que es lo que cambia entre mediciones.
ENV PUERTO=8000 \
    MOTOR=/app/motor \
    PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
CMD ["python3", "/app/trabajador.py"]
