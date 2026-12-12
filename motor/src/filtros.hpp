#ifndef FILTROS_HPP
#define FILTROS_HPP

#include "imagen.hpp"

#include <cstdint>

// Escala de grises con la ponderación BT.601. Entra un PPM de color y sale
// un PGM de un canal. Cada píxel de salida depende solo del píxel de entrada
// en la misma posición.
Imagen gris_secuencial(const Imagen& e);
Imagen gris_paralelo(const Imagen& e);

// Desenfoque de caja: cada píxel pasa a ser el promedio de los nueve de su
// vecindad de 3x3. Trabaja igual sobre uno o tres canales.
Imagen caja_secuencial(const Imagen& e);
Imagen caja_paralelo(const Imagen& e);

// Desenfoque gaussiano separable con el núcleo binomial [1 4 6 4 1]/16, en
// una pasada horizontal y otra vertical sobre el resultado intermedio.
Imagen gaussiano_secuencial(const Imagen& e);
Imagen gaussiano_paralelo(const Imagen& e);

// Forma directa en 2D con la máscara completa de 5x5 (25 multiplicaciones por
// componente). Es secuencial y existe solo para compararla en tiempo con la
// separable; da la misma salida porque los pesos son enteros.
Imagen gaussiano_directo(const Imagen& e);

// Misma salida que gaussiano_paralelo, pero por bandas de filas para que la
// intermedia quepa en caché. Se pide con el nombre "gaussiano_bandas".
const int BANDA_FILAS = 32;
Imagen gaussiano_paralelo_bandas(const Imagen& e);

// Magnitud del gradiente de Sobel sobre una imagen de un canal.
Imagen sobel_secuencial(const Imagen& e);
Imagen sobel_paralelo(const Imagen& e);

// Umbral de Otsu: busca el umbral que maximiza la varianza entre clases del
// histograma y binariza con él.
Imagen otsu_secuencial(const Imagen& e);
Imagen otsu_paralelo(const Imagen& e);
// Misma salida, con un histograma compartido protegido con atomic. Solo para
// la comparación contra el de histogramas privados.
Imagen otsu_atomico(const Imagen& e);

// Misma reducción que otsu_paralelo, pero con los histogramas privados seguidos
// en un solo arreglo, sin alignas(64). Existe solo para medir el efecto del
// relleno (optimización de localidad de Otsu).
Imagen otsu_sin_relleno(const Imagen& e);

// Solo el barrido de los 255 umbrales, sobre un histograma ya calculado. Se
// expone para cronometrarlo aparte y estimar con Amdahl su fracción del total.
int barrido_otsu(const std::uint64_t* histograma, std::uint64_t total);

#endif
