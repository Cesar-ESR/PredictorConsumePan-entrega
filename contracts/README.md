# Contratos de datos

Acuerdo entre **ML (Persona A)** y **backend (Persona B)**. Si cambias algo aquí, avísale al otro primero.

## Ventas diarias (entrada del modelo) — definido en [`ml/canonical.py`](../ml/canonical.py)

Cualquier fuente de datos (Kaggle, notas de una panadería, un punto de venta) se convierte a esta tabla con un adaptador en `ml/sources/`. El modelo solo conoce esta tabla.

| Columna | Obligatoria | Significado |
|---|---|---|
| `panaderia_id` | sí | Identificador de la panadería |
| `fecha` | sí | Día **abierto** (los días cerrados no van) |
| `producto_id` | sí | Debe existir en `products.json` |
| `piezas` | sí | Piezas vendidas ese día (0 si ninguna) |
| `hora_apertura`, `hora_cierre` | no | Horas decimales (7.5 = 7:30) |
| `hora_ultima_venta` | no | Para inferir agotados |
| `tickets` | no | Nº de ventas que incluyeron el producto |
| `agotado` | no | Si la fuente lo reporta directo ("se acabó a las 11") |

## `prediction.schema.json` — lo que ML entrega cada día

Un documento por panadería y día con, para cada producto:

- `pred`: demanda pronosticada (piezas). Es el **pronóstico puntual** del modelo.
- `factores_pct`: percentiles del factor `real / predicho` medido en backtesting, del p05 al p95 de 5 en 5.
  Sirven para construir el rango: `demanda en el percentil q ≈ pred × factores_pct[q]`.
  Son **relativos** para que el rango crezca en temporada alta y se encoja en temporada baja.
  Para una proporción crítica entre dos percentiles (p. ej. 0.67), se interpola entre p65 y p70.
- `motivos`: por qué hoy es distinto (día flojo, quincena, temporada…). Salen de reglas sobre las features, **no** del LLM.

Ejemplo: [`examples/prediction.example.json`](examples/prediction.example.json).

## Endpoint de SageMaker `predictor-pan` — cómo pedir una predicción

Endpoint **serverless** en us-east-2 (sin peticiones no cobra; la primera llamada tras un rato inactivo tarda unos segundos más).

**Petición** (`Content-Type: application/json`): la fecha a predecir + el historial de ventas de los **28+ días anteriores** en el formato canónico de arriba. Las features se calculan dentro del endpoint, así que la Lambda no necesita pandas. Ejemplo con números sintéticos (los datos de Kaggle no se redistribuyen): [`examples/inference_request.example.json`](examples/inference_request.example.json), generado con `python ml/make_request.py --sintetico --fecha 2026-12-15`.

```json
{
  "fecha": "2022-10-01",
  "panaderia_id": "demo-001",
  "historial": [
    {"fecha": "2022-09-30", "producto_id": "concha", "piezas": 41, "hora_apertura": 7.2,
     "hora_cierre": 19.1, "hora_ultima_venta": 16.5, "tickets": 30}
  ]
}
```

**Respuesta**: un documento que cumple `prediction.schema.json`.

Desde una Lambda en Python:

```python
import json, boto3
rt = boto3.client("sagemaker-runtime", region_name="us-east-2")
r = rt.invoke_endpoint(EndpointName="predictor-pan", ContentType="application/json",
                       Body=json.dumps(peticion))
prediccion = json.loads(r["Body"].read())
```

El rol de la Lambda necesita el permiso `sagemaker:InvokeEndpoint` sobre `arn:aws:sagemaker:us-east-2:<cuenta>:endpoint/predictor-pan`.

## `products.json` — catálogo y costos

Precio y costo por pieza de cada producto, más cuánto se recupera si sobra (`recuperacion_sobrante`, p. ej. se vende al día siguiente con descuento).
Con eso el backend calcula la **proporción crítica** del newsvendor:

```
Cu = precio − costo                         (costo de que FALTE una pieza: margen perdido)
Co = costo − recuperacion_sobrante          (costo de que SOBRE una pieza)
proporción crítica = Cu / (Cu + Co)
hornear = pred × factor en ese percentil    (redondeado hacia arriba, nunca < 0)
```

Precios y costos de la **entrevista a una panadería de barrio** (`"fuente": "entrevista"`). Cuernito y polvorón no estaban en su lista y se aproximan con un pan parecido (`"fuente": "aproximado"`). Detalle en `_nota` de `products.json` y en [`ml/README.md`](../ml/README.md#simulación-en-pesos-precios-reales-2026-12-13).

**Tope del percentil.** Los factores solo existen de p05 a p95. Si `100 × proporción crítica` queda fuera de ese rango, se usa el límite (97 → p95, 3 → p05) y se marca en `decision.topado` (`"alto"` / `"bajo"`). Siguen siendo error las fallas del catálogo: `Cu + Co = 0` o que no se cumpla `recuperación ≤ costo ≤ precio`.

## `recomendacion.schema.json` — lo que la API entrega a la página web

Una respuesta por panadería y día (Propuesta 02 del doc del equipo, aprobada por ambos el 2026-12-12). Extiende la salida de la Lambda de horneado sin quitar nada: `fecha`, `panaderia_id` y `recomendaciones[].producto_id` / `piezas` siguen igual. Por producto agrega:

| Campo | De dónde sale | Para qué lo usa la página |
|---|---|---|
| `nombre`, `nombre_plural` | `products.json` | "51 conchas" |
| `pred` | pronóstico | "esperamos vender ~48" |
| `rango.p10`, `rango.p90` | `pred × factores_pct`, al entero más cercano | "8 de cada 10 días vendes entre 26 y 76" |
| `decision.*` | cálculo newsvendor (Cu, Co, proporción crítica, percentil ya topado, factor, `topado`) | pantalla "¿Por qué ese número?" |
| `costos_fuente` | `products.json` (`fuente`) | avisar qué panes no tienen precio de la entrevista (`supuesto` o `aproximado`) |
| `motivos` | pronóstico, tal cual | "es quincena", "martes flojo" |

Y para todo el día, `mensaje` (`texto` + `origen`: `bedrock` o `plantilla` si Bedrock falló o escribió una cifra que no coincide con `piezas`). Es `null` mientras no exista la Lambda de Bedrock.

Ejemplo: [`examples/recomendacion.example.json`](examples/recomendacion.example.json), calculado con `prediction.example.json` + `products.json`; coincide con lo que devuelve `backend/newsvendor.py` (51 conchas, 131 bolillos, 29 cuernitos, 37 donas, 30 polvorones). El frontend lo usa como datos de prueba mientras no haya API.

## Historial de la demo en S3

Ventas de los días anteriores que la Lambda manda al endpoint cada madrugada. Lo genera [`ml/make_historial.py`](../ml/make_historial.py); el porqué de las fechas está en [`ml/README.md`](../ml/README.md#historial-de-la-demo-en-s3-2026-12-13).

- **Ubicación:** `s3://<bucket-del-proyecto>/historial/demo-001.json`, una llave por panadería: `historial/{panaderia_id}.json`.
- **Forma** (valores ilustrativos):

```json
{
  "panaderia_id": "demo-001",
  "generado_en": "2026-12-13T20:10:00+00:00",
  "origen": "ventas reales de la panadería francesa (Kaggle) corridas 266 semanas",
  "desde": "2026-10-01",
  "hasta": "2027-01-31",
  "filas": [
    {"fecha": "2026-10-01", "producto_id": "bolillo", "piezas": 112.0, "hora_apertura": 7.87,
     "hora_cierre": 18.87, "hora_ultima_venta": 18.87, "tickets": 69.0}
  ]
}
```

- `filas` usa el mismo formato que `historial` en la petición al endpoint. Los días sin filas son días cerrados.
- **Cómo usarlo:** para pronosticar la fecha `F`, mandar al endpoint solo las filas con `F − 35 días ≤ fecha < F`. El archivo trae fechas futuras; el endpoint ignora las que no son anteriores a `F`, pero conviene no mandarlas.
