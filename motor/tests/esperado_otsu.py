#!/usr/bin/env python3
"""Calcula la salida esperada del umbral de Otsu con una implementación aparte.

No comparte código con el motor: calcula el histograma de 256 niveles, barre
los 255 umbrales t en [0, 254] buscando el máximo de la varianza entre clases
w0(t)*w1(t)*(mu0(t)-mu1(t))^2 (con desempate hacia el primer umbral) y binariza
con O(x,y) = 0 si I(x,y) <= t*, o 255 en caso contrario. La entrada tiene que
ser un PGM (un canal).

    python3 tests/esperado_otsu.py entrada.pgm salida.pgm
"""
import sys
import numpy as np


def leer(ruta):
    datos = open(ruta, "rb").read()
    campos, i = [], 0
    while len(campos) < 4:
        while datos[i:i + 1].isspace():
            i += 1
        if datos[i:i + 1] == b"#":
            i = datos.index(b"\n", i) + 1
            continue
        j = i
        while not datos[j:j + 1].isspace():
            j += 1
        campos.append(datos[i:j])
        i = j
    i += 1  # un solo separador antes de los píxeles
    magico, ancho, alto = campos[0], int(campos[1]), int(campos[2])
    if magico != b"P5":
        sys.exit("esperado_otsu: la entrada tiene que ser P5 (un canal)")
    return np.frombuffer(datos[i:], dtype=np.uint8).reshape(alto, ancho)


def otsu(img):
    h = np.bincount(img.ravel(), minlength=256).astype(np.float64)
    total = float(img.size)
    mejor, umbral = -1.0, 0
    for t in range(255):
        p0 = h[:t + 1].sum()
        if p0 == 0.0:
            continue
        p1 = total - p0
        if p1 == 0.0:
            break
        w0 = p0 / total
        w1 = p1 / total
        mu0 = (np.arange(t + 1, dtype=np.float64) * h[:t + 1]).sum() / p0
        mu1 = (np.arange(t + 1, 256, dtype=np.float64) * h[t + 1:]).sum() / p1
        var = w0 * w1 * (mu0 - mu1) ** 2
        if var > mejor:
            mejor = var
            umbral = t
    return np.where(img <= umbral, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    img = leer(sys.argv[1])
    with open(sys.argv[2], "wb") as f:
        f.write(b"P5\n%d %d\n255\n" % (img.shape[1], img.shape[0]))
        f.write(otsu(img).tobytes())
