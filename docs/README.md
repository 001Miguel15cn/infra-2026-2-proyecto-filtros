# Informe del proyecto

Servicio paralelo de procesamiento de imágenes por lotes: un motor en C++ con
OpenMP, un trabajador que lo expone por HTTP y un despachador en Python, primero
en Docker Compose y después en Google Kubernetes Engine.

## Índice

1. [Arquitectura](01-arquitectura.md): componentes, contrato HTTP, reparto del lote.
2. [El motor](02-motor.md): filtros, paralelización, mediciones y perfilado.
3. [Despliegue](03-despliegue.md): Compose, GKE, GitHub Actions y SonarQube.
4. [Conclusiones](04-conclusiones.md): lectura de las cifras, límites y cierre.

## Dónde se atiende cada criterio de la rúbrica

| Criterio | Archivo |
|---|---|
| Corrección de los filtros nuevos | [02-motor.md](02-motor.md) |
| Paralelización con OpenMP | [02-motor.md](02-motor.md) |
| Instrumentación y análisis | [02-motor.md](02-motor.md) |
| Separación de componentes y despliegue local | [01-arquitectura.md](01-arquitectura.md) y [03-despliegue.md](03-despliegue.md) |
| Despliegue en la nube con Kubernetes | [03-despliegue.md](03-despliegue.md) |
| Automatización y calidad de código | [03-despliegue.md](03-despliegue.md) |
| Informe y conclusiones | Este índice y [04-conclusiones.md](04-conclusiones.md) |
