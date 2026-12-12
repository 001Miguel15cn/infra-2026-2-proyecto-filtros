#!/usr/bin/env bash
# Corre todas las mediciones del informe en una sola pasada, en la misma
# máquina, y deja mediciones/motor.csv. Si hay perf, también deja las salidas
# de perf stat de Otsu en /tmp para bench/tabla_perf.py.
#
#   cd motor && make && bash bench/todo.sh
#
# Tarda unos minutos con la imagen de 4096x4096. Cerrar el IDE y lo demás.
set -euo pipefail

ppm=/tmp/medicion.ppm
pgm=/tmp/medicion_gris.pgm
salida="../mediciones/motor.csv"
reps=5

./generar "$ppm" 4096 4096
./motor gris "$ppm" "$pgm"

echo "filtro,hilos,repeticion,milisegundos" > "$salida"

# Filtros que reciben la imagen de color
for f in gaussiano gaussiano_bandas cadena; do
    for h in 1 2 4 8; do
        OMP_NUM_THREADS=$h ./arnes "$f" "$ppm" "$reps" 2>/dev/null >> "$salida"
    done
done
# Filtros que reciben la imagen en grises
for f in sobel otsu otsu_atomico otsu_sin_relleno; do
    for h in 1 2 4 8; do
        OMP_NUM_THREADS=$h ./arnes "$f" "$pgm" "$reps" 2>/dev/null >> "$salida"
    done
done
# Solo con un hilo: la forma directa 5x5 y el barrido de umbrales
OMP_NUM_THREADS=1 ./arnes gaussiano_directo "$ppm" "$reps" 2>/dev/null >> "$salida"
OMP_NUM_THREADS=1 ./arnes barrido_otsu "$pgm" "$reps" 2>/dev/null >> "$salida"

echo "escrito $salida con $(( $(wc -l < "$salida") - 1 )) filas"

if command -v perf >/dev/null; then
    for f in otsu otsu_atomico otsu_sin_relleno sobel gaussiano gaussiano_bandas; do
        entrada="$pgm"; case $f in gaussiano*) entrada="$ppm";; esac
        for h in 1 2 4 8; do
            OMP_NUM_THREADS=$h LC_ALL=C perf stat -r 3 \
                -e task-clock,cycles,instructions,cache-references,cache-misses \
                ./arnes "$f" "$entrada" 5 > /dev/null 2> "/tmp/perf_${f}_$h.txt"
        done
    done
    echo "perf listo: /tmp/perf_<filtro>_<hilos>.txt"
else
    echo "no hay perf; instalarlo (linux-perf o linux-tools) para el perfilado"
fi
echo "ahora: python3 bench/informe.py"
