#!/bin/sh
# Punto de entrada del contenedor del despachador. Prepara el lote en el
# volumen y lanza el despachador con lo que dicen las variables de ambiente,
# para que Compose y Kubernetes solo cambien variables y no esta línea.
set -eu

ENTRADA=/datos/entrada
SALIDA=/datos/salida
N="${NUM_IMAGENES:-64}"
ANCHO="${ANCHO:-1024}"
ALTO="${ALTO:-1024}"

mkdir -p "$ENTRADA" "$SALIDA"

# El lote se genera una sola vez: si el volumen ya trae imágenes, se reusan.
if [ -z "$(ls -A "$ENTRADA")" ]; then
    echo "generando $N imágenes de ${ANCHO}x${ALTO} en $ENTRADA"
    i=1
    while [ "$i" -le "$N" ]; do
        generar "$ENTRADA/img$(printf '%03d' "$i").ppm" "$ANCHO" "$ALTO" > /dev/null
        i=$((i + 1))
    done
fi
rm -f "$SALIDA"/*

exec python3 /app/despachador.py \
    --trabajadores "${URL_TRABAJADOR:?falta URL_TRABAJADOR}" \
    --filtros "${FILTROS:-gris,gaussiano,sobel,otsu}" \
    --entrada "$ENTRADA" \
    --salida "$SALIDA" \
    --concurrencia "${CONCURRENCIA:-1}" \
    --esperar "${ESPERA_TRABAJADORES:-60}" \
    --entorno "${ENTORNO:-local}" \
    --n-trabajadores "${N_TRABAJADORES:-1}"
