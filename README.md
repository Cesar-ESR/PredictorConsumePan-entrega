# 🥖 Copiloto de producción para panaderías

> Recomienda **cuánto hornear de cada pan** según la demanda esperada y el costo de que sobren o falten piezas.

Hackatón **AWS desde Cero** (Código Facilito) — **Reto 1: Copilotos inteligentes**.

**[Abrir la demo de Pan Prediction](https://panprediction.lunumia.com/)**

Copia pública de entrega del hackatón, basada en el commit `f725f3c` de la rama `main`.

## El problema

Las panaderías de barrio en México deciden "a ojo" cuánto hornear. El pan es perecedero: lo que sobra se pierde o se malbarata, y lo que falta son ventas perdidas. Las grandes cadenas ya usan IA para esto; la panadería de la esquina no tiene nada.

En la panadería de barrio que entrevistamos **sobran de 10 a 13 piezas de pan blanco al día** y **el pan se acaba antes de cerrar 2 de cada 5 días**. El dueño decide a ojo y no usa celular: por eso la hoja del día se puede imprimir.

## Cómo funciona

1. **Pronóstico.** XGBoost en Amazon SageMaker estima la demanda diaria por producto a partir del historial de ventas.
2. **Rango.** Los errores del modelo en *backtesting* permiten estimar un intervalo de demanda para cada producto.
3. **Decisión.** La Lambda aplica el modelo del vendedor de periódicos (*newsvendor*) con el precio, costo y recuperación por sobrante del catálogo. Guarda las cantidades, el rango y los motivos por panadería y fecha.
4. **Mensaje.** Amazon Bedrock redacta la recomendación con las cantidades y sus motivos. La Lambda verifica las cifras y usa una plantilla si el modelo falla o el texto no pasa la validación.
5. **Consulta.** La web muestra la hoja del día a partir de la recomendación guardada, con el mensaje, la cantidad a hornear, la venta esperada y el rango.

## Arquitectura AWS

```mermaid
flowchart LR
    Web["Web publicada · React + Vite"] -->|GET /recomendacion| Gateway

    subgraph AWS["Proyecto AWS · us-east-2 (Ohio)"]
        S3["Amazon S3 · datos y artefactos"] --> Entrenamiento["Entrenamiento XGBoost · SageMaker"]
        Entrenamiento --> Endpoint["SageMaker Serverless · predictor-pan"]
        Disparo["Amazon EventBridge Scheduler · 03:00 CDMX"] --> Publicar
        Catalogo["Capa de Lambda · catálogo de costos"] --> Publicar["Lambda · pronosticar y calcular"]
        Publicar -->|Lee los 35 días previos| S3
        Publicar -->|Solicita y recibe el pronóstico| Endpoint
        Publicar -->|Solicita el mensaje| Bedrock["Amazon Bedrock · Nova Lite"]
        Publicar -->|Publica por panadería y fecha| Tabla["Amazon DynamoDB · recomendaciones"]
        Gateway["Amazon API Gateway"] --> Consulta["Lambda · obtener recomendación"]
        Consulta -->|Lee por panadería y fecha| Tabla
    end
```

La infraestructura de entrenamiento está en [infra/](infra/README.md) y el backend se define en la [plantilla de AWS SAM](backend/template.yaml). EventBridge Scheduler ejecuta la publicación todos los días a las **03:00**, hora de Ciudad de México. El historial de la demo son **ventas reales** de una panadería francesa (Kaggle), corridas a fechas de 2026 para conservar el día de la semana ([detalle](ml/README.md#historial-de-la-demo-en-s3-2026-12-13)).

## Resultados

### Evaluación del modelo y simulación de costos

| Métrica | Referencia | Resultado |
|---|---:|---:|
| MAE en SageMaker, en piezas | 31.49 | 17.66 (**43.9 % menos error**) |
| Costo mensual simulado de merma y ventas perdidas | $10,105 MXN | $5,923 MXN (**41.4 % de ahorro**) |
| Nivel de servicio simulado | 78.6 % | **90.8 %** |

El MAE se compara con el promedio del mismo día de las últimas cuatro semanas. La simulación compara la política de horneado con repetir lo vendido el mismo día de la semana anterior. Usa datos históricos de una panadería francesa, un periodo de prueba de abril a septiembre de 2022 y los **precios de la panadería entrevistada**: bolillo $3, concha $5 y dona $7, con costos de $0.50 el pan blanco y $2.50 el pan dulce. Cuernito y polvorón usan un precio aproximado de $7. El ahorro simulado fue de **$4,182 MXN al mes**. [Metodología y resultados de ML](ml/README.md#simulación-en-pesos-precios-reales-2026-12-13)

### Pruebas de la demo publicada

Se ejecutó el flujo SageMaker → Lambda → DynamoDB → API Gateway para `demo-001`. Esta primera publicación usó 30 días de ventas sintéticas y los costos supuestos de entonces. La API devolvió `HTTP 200`, los cinco productos y un JSON válido según el [contrato de recomendaciones](contracts/recomendacion.schema.json).

| Fecha | Respuesta de la API | Piezas recomendadas |
|---|---|---:|
| 14 de diciembre de 2026 | `200` | 289 |
| 15 de diciembre de 2026 | `200` | 279 |
| 16 de diciembre de 2026 | `200` | 441 |
| 17 de diciembre de 2026 | `200` | 224 |

Después, las recomendaciones se volvieron a publicar con el historial de ventas reales y los precios de la entrevista. El 16 de diciembre traía donas y polvorones disparados por el historial sintético, que cerraba todos los miércoles ([por qué](ml/README.md#historial-de-la-demo-en-s3-2026-12-13)). Estas son las recomendaciones publicadas en la demo (la del 19 la publicó la prueba del disparo diario); todas tienen mensaje de Bedrock que pasó la verificación de cifras:

| Fecha | Bolillos | Conchas | Cuernitos | Donas | Polvorones | **Total** |
|---|---:|---:|---:|---:|---:|---:|
| 13 de diciembre de 2026 | 240 | 71 | 101 | 23 | 8 | **443** |
| 14 de diciembre de 2026 | 156 | 34 | 29 | 13 | 6 | **238** |
| 15 de diciembre de 2026 | 116 | 23 | 28 | 8 | 7 | **182** |
| 16 de diciembre de 2026 | 115 | 25 | 26 | 9 | 8 | **183** |
| 17 de diciembre de 2026 | 149 | 26 | 27 | 8 | 7 | **217** |
| 18 de diciembre de 2026 | 183 | 32 | 37 | 10 | 8 | **270** |
| 19 de diciembre de 2026 | 209 | 38 | 60 | 10 | 8 | **325** |

También se comprobó que la API responde `400` para una fecha inválida, `404` para una fecha sin recomendación y conserva la recomendación original al repetir una publicación. La web publicada muestra las mismas piezas que devuelve la API, con el acceso desde el dominio de la demo habilitado por CORS.

### Prueba del disparo diario

El 13 de diciembre de 2026, después de desplegar los precios de la entrevista, se ejecutó una programación única de EventBridge en el stack `predictor-pan-backend-test`. Se usó el mismo destino que el disparo diario y se indicó el **19 de diciembre** para probar una fecha sin recomendación previa. El evento incluyó la panadería `demo-001` y la fecha. EventBridge eliminó la programación de prueba al ejecutarla; el disparo diario sigue activo a las 03:00.

| Verificación | Resultado |
|---|---|
| Lectura de Amazon S3 | La Lambda leyó `historial/demo-001.json`: los **35 días** previos (del 14 de noviembre al 18 de diciembre) de ventas reales corridas a 2026. |
| Amazon Bedrock | Nova Lite (`amazon.nova-lite-v1:0`) generó el mensaje, pasó la verificación de cifras y la Lambda lo publicó con `mensaje.origen = "bedrock"`. |
| CloudWatch y API | La Lambda terminó en **27,8 s**. La API pasó de `HTTP 404` a `HTTP 200` y devolvió la recomendación de **325 piezas** con CORS habilitado para la demo. |
| Hoja del día | Una vista de prueba por fecha, con el frontend publicado y la API real, mostró las **325 piezas** y el mensaje completo. La demo pública consulta la fecha actual en Ciudad de México. |

Mensaje publicado en esa prueba:

> Hoy sábado hornea 209 bolillos, 38 conchas, 60 cuernitos, 10 donas y 8 polvorones. Los bolillos se acabaron ayer a las 17:13; por eso hoy van más. Los cuernitos se acabaron ayer a las 16:18; por eso hoy van más.

Una primera prueba, del 18 de diciembre, se hizo igual con los costos supuestos de entonces; esa recomendación se volvió a publicar con los precios de la entrevista.

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| `contracts/` | Contrato de datos entre ML y backend (JSON Schema + ejemplos) |
| `ml/` | Adaptadores de datos, features, entrenamiento, backtesting, simulación de costos, historial de la demo |
| `backend/` | Lambdas (Python), plantilla SAM, tests |
| `frontend/` | Página web (React + Vite) |
| `docs/` | Decisiones técnicas y materiales de presentación |

## Equipo

| Integrante | Rol |
|---|---|
| [Kevin](https://github.com/KevinYamilC) | Datos y ML (XGBoost en SageMaker, backtesting, simulación en pesos, historial de la demo), página web y mensajes de Bedrock |
| [Cesar](https://github.com/Cesar-ESR) | Backend y AWS (Lambdas, DynamoDB, API Gateway, EventBridge, Bedrock, despliegue con SAM) y entrevista a la panadería |
