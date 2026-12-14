# ml/ — Persona A (datos + ML)

Formato canónico, detección de agotados, features, XGBoost (training job en SageMaker), backtesting, factores de rango y simulación de costos en pesos.

Salida: documentos que cumplen [`contracts/prediction.schema.json`](../contracts/prediction.schema.json).

## Entorno

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r ml/requirements.txt
```

Requiere el perfil `pan` del AWS CLI (`aws login --profile pan`, región us-east-2). `boto3[crt]` es necesario para que Python use esa sesión.

## Entrenamiento en Amazon SageMaker

Requiere la infraestructura de [`infra/ml-base.yaml`](../infra/README.md).

```powershell
.\.venv\Scripts\python ml/sagemaker_train.py "data/raw/french_bakery/Bakery sales.csv"
```

1. Convierte la fuente al formato canónico y lo sube a `s3://<bucket>/datos/`.
2. Empaqueta el código (`train.py`, `canonical.py`, `features.py`, `backtest.py`, `sources/`) y lo sube a `s3://<bucket>/codigo/`.
3. Crea un **training job** con el contenedor oficial `sagemaker-xgboost:3.2-0` en *script mode* (el contenedor ejecuta nuestro `train.py`) en `ml.g5.xlarge`. La cuenta tiene cuota 0 para entrenar en CPU (`ml.m5.*`); la GPU sí tiene cuota y el job dura pocos minutos. Tope de 30 min por job.
4. `train.py` hace el backtesting, calcula los factores del rango, reentrena con todos los datos y guarda en `model.tar.gz`: `xgboost-model.json`, `factores.json`, `metadata.json` (métricas, productos, features, festivos, versión) y `code/` (el código de inferencia). El modelo es **autocontenido**: el endpoint usa el mismo `features.py` con el que se entrenó (evita *training-serving skew*) y no necesita la librería de festivos.

## Endpoint serverless

```powershell
.\.venv\Scripts\python ml/sagemaker_deploy.py --probar
```

Crea (o actualiza) el endpoint **`predictor-pan`** con el último modelo entrenado: contenedor `sagemaker-xgboost:3.2-0` + `code/inference.py`, configuración **serverless** de 2 GB y concurrencia 2. Sin peticiones no cobra. Cómo llamarlo: [`contracts/README.md`](../contracts/README.md#endpoint-de-sagemaker-predictor-pan--cómo-pedir-una-predicción).

`inference.py`: recibe la fecha + el historial reciente, aplica `canonical.prepare` (agotados) y `features.build(objetivo=fecha)`, predice y agrega `factores_pct` y `motivos` (reglas sobre las features: día de la semana, festivo, quincena en MX, tendencia, agotado ayer). `python ml/make_request.py` arma una petición con datos reales (queda en `data/`, no en el repo si usas `--salida`); con `--sintetico` genera el ejemplo público.

Primer job (2026-12-12, `predictor-pan-20261212-150435`): ~2.5 min de principio a fin, **79 s facturados** (~0.03 USD), MAE 17.66 vs 31.49 de la línea base (**−43.9 %**). La pequeña diferencia con la corrida local (17.55) viene del muestreo aleatorio de XGBoost en otra máquina.

Prueba en local con los mismos datos: `python ml/train.py --train data/processed/sm --model-dir data/processed/modelo` (antes: `sagemaker_train.py ... --local-only`).

## Datos

### Dataset real: "French bakery daily sales" (Kaggle)

- Fuente: https://www.kaggle.com/datasets/matthieugimbert/french-bakery-daily-sales (autor: Matthieu Gimbert).
- Licencia: "Data files © Original Authors" → **no se redistribuye**: el CSV vive en `data/` (ignorado por git) y cada quien lo descarga.
- Contenido: 234,005 líneas de ticket (fecha, hora, ticket, artículo, cantidad, precio unitario) de 2021-01-02 a 2022-09-30.

Descarga:

```powershell
New-Item -ItemType Directory -Force data/raw/french_bakery
curl.exe -L -o data/raw/french_bakery/dataset.zip https://www.kaggle.com/api/v1/datasets/download/matthieugimbert/french-bakery-daily-sales
Expand-Archive data/raw/french_bakery/dataset.zip data/raw/french_bakery -Force
```

Exploración: `python ml/explore_french_bakery.py "data/raw/french_bakery/Bakery sales.csv"`

### Hallazgos (2026-12-12)

| Qué | Resultado | Implicación |
|---|---|---|
| Cobertura | 637 días calendario, 600 con ventas; cierra casi siempre en miércoles | Los días cerrados no son "demanda 0": se excluyen |
| Productos | 149 artículos; los 6 grandes venden 37–197 piezas/día | Nos quedamos con 5–6 productos de alto volumen |
| `COUPE` | Es el servicio de rebanar pan, no un producto | Se descarta |
| Semana | Domingo ≈ 2× martes (croissant 105 vs 31) | `día de la semana` será la feature más fuerte |
| Año | Julio–agosto ≈ 3× enero (zona turística) | Hace falta una feature de temporada/mes |
| Devoluciones | 1,295 líneas con cantidad ≤ 0 | Se descartan al agregar |
| **Agotados** | Croissant y pain au chocolat: en 35–38 % de los días la última venta ocurre > 2 h antes del cierre (baguette tradicional: 1 %) | **Evidencia real de demanda censurada**: la hora de la última venta sirve para detectar agotados |

## Pipeline

```
fuente (ml/sources/*.py) -> canonical.prepare() -> features.build() -> XGBoost
                             valida, detecta        lags, calendario,
                             agotados, corrige      festivos del país
```

- Mapeo para la demo (vive solo en `ml/sources/french_bakery.py`): TRADITIONAL BAGUETTE → bolillo, CROISSANT → cuernito, PAIN AU CHOCOLAT → concha, TARTELETTE → dona, COOKIE → polvorón.
- **Agotado inferido**: si con el ritmo de venta del producto ese día la probabilidad de pasar el resto del horario sin vender ninguno es < 5 % (y el hueco es > 1 h), se marca agotado. Tasas resultantes: bolillo 7 %, concha 40 %, cuernito 47 %, dona 18 %, polvorón 24 %.
- **Demanda corregida** en días agotados: `piezas × horario / horas_vendiendo`, con tope ×1.5.

## Resultados del backtesting (2026-12-12)

`python ml/backtest.py "data/raw/french_bakery/Bakery sales.csv"` — entrena hasta 2022-03-31, prueba 2022-04-01 → 2022-09-30 (6 meses no vistos, incluye el pico de verano).

| Producto | Demanda media | MAE línea base | MAE modelo | Mejora |
|---|---|---|---|---|
| bolillo | 238 | 85.5 | 36.3 | 58 % |
| cuernito | 75 | 34.7 | 22.9 | 34 % |
| concha | 61 | 27.0 | 19.5 | 28 % |
| dona | 10 | 5.5 | 5.0 | 9 % |
| polvorón | 8 | 4.7 | 4.1 | 13 % |
| **Total** | | 31.5 | **17.5** | **44 %** |

- Features que más pesan: promedio de 7 días, lag de 7 días, promedio del mismo día 4 semanas, lag de 1 día, festivo.
- Sesgo bajo (error medio entre −1.5 y +6 piezas).
- El error crece con la temporada (agosto ≈ 3× septiembre). Por eso el rango usa **factores relativos** (`real / predicho`, en `data/processed/factores.json`) en vez de residuos en piezas: el ancho medio p10–p90 baja de 57 a 38 piezas en septiembre y sube de 57 a 94 en agosto, que es justo lo que debe pasar.
- Limitación conocida: los factores se calculan sobre el mismo periodo de prueba; con más datos conviene reservar un periodo aparte para calibrarlos (la simulación de abajo ya lo hace).

## Simulación en pesos (precios reales, 2026-12-13)

`python ml/simulate_costs.py "data/raw/french_bakery/Bakery sales.csv"`: ¿cuánto pierde la panadería al mes según cómo decide cuánto hornear?

- **Split honesto:** los factores del rango salen de un periodo de validación (oct 2021 – mar 2022) que el modelo de prueba no vio. La simulación corre en abr – sep 2022.
- **Costo** = merma (piezas que sobran × costo no recuperado) + venta perdida (piezas que faltan × margen).
- **Precios y costos** de `contracts/products.json`, tomados de la **entrevista a una panadería de barrio** (13-dic-2026):
  - bolillo: $3, con costo de $0.50;
  - concha: $5;
  - dona: $7;
  - costo del pan dulce: $2.50, el punto medio de los $2–3 que reportaron.
  - Cuernito y polvorón no estaban en la lista de precios: se aproximan con la oreja y el pan relleno ($7).
- **Recuperación del sobrante:** 0, porque no reportaron reventa.
- **"A ojo"** = hornear lo que se vendió el mismo día de la semana pasada.

| Política | Merma $/mes | Venta perdida $/mes | **Costo total $/mes** | Nivel de servicio | Ahorro vs "a ojo" |
|---|---|---|---|---|---|
| A ojo (lo del mismo día de la semana pasada) | 2,097 | 8,007 | **10,105** | 78.6 % | — |
| Promedio 4 semanas (línea base) | 3,219 | 7,545 | **10,765** | 78.9 % | −6.5 % |
| Modelo (predicción puntual) | 2,281 | 4,278 | **6,559** | 88.5 % | 35.1 % |
| **Modelo + newsvendor** (nuestra política) | 2,363 | 3,559 | **5,923** | **90.8 %** | **41.4 % (≈ 4,182 MXN/mes)** |

Lectura:
- El panadero "a ojo" pierde sobre todo **ventas**: 8.0 mil de 10.1 mil. Copia las ventas de la semana pasada, que ya venían recortadas por los agotados, y repite el agotado. Es el **ciclo de la demanda censurada** en datos reales.
- El modelo corta ese ciclo: atiende 90.8 % de la demanda en vez de 78.6 %.
- El newsvendor pesa más con precios reales. El **bolillo** tiene un margen enorme frente a su costo ($2.50 contra $0.50; proporción crítica 0.83), así que conviene hornear de más: su pérdida baja de 3,259 a 1,177 $/mes. La **concha** ($2.50 contra $2.50; proporción 0.50) se hornea cerca del pronóstico.
- Escala: esta panadería vende ~240 bolillos y ~60 conchas al día. El ahorro en pesos se mueve con el volumen y con los precios de cada panadería; el **porcentaje** (≈ 41 %) es el dato más transferible.
- Con los costos supuestos del 12-dic el ahorro era 38.0 % (≈ 6,535 MXN/mes): los pesos bajan porque los precios reales son menores, pero el porcentaje sube.

## Historial de la demo en S3 (2026-12-13)

La panadería de la demo (`demo-001`) no existe, así que no hay ventas de 2026. Para que la Lambda pueda pronosticar cada madrugada, [`make_historial.py`](make_historial.py) **repite ventas reales** de la panadería francesa en fechas de 2026:

```powershell
$env:AWS_PROFILE = "pan"; python ml/make_historial.py --subir s3://NOMBRE_DEL_BUCKET/historial/demo-001.json
```

- **Corrimiento de 266 semanas exactas**: cada fecha conserva su día de la semana (el miércoles 10-nov-2021 pasa a ser el miércoles 16-dic-2026). Cubre del 1-oct-2026 al 31-ene-2027. Formato en [`contracts/README.md`](../contracts/README.md#historial-de-la-demo-en-s3).
- **Por qué esa ventana y no diciembre de 2021**: la panadería real cerró los miércoles del 17-nov al 15-dic de 2021. Cuando el día a pronosticar **no tiene ventas del mismo día de la semana en las 4 semanas previas**, el modelo se dispara en los productos chicos: donas y polvorones ≈ 50 en vez de ≈ 7. Eso fue lo que pasó con la recomendación del 16-dic publicada con el historial sintético de `make_request.py --sintetico`, que cierra todos los miércoles.
- Con este historial, del 13-dic-2026 al 19-ene-2027 todos los días dan números normales (probado con el modelo local y con el endpoint). **El primer día raro es el miércoles 20-ene-2027**: antes de esa fecha hay que regenerar con otra ventana.
- **Pendiente del modelo**: cuando faltan los rezagos del mismo día de la semana, debería usar el promedio de 7 días en vez de dispararse. Se puede corregir en `features.py` o en el reentrenamiento.
- El archivo vive solo en S3 y en `data/` (ignorado por git): los datos de Kaggle no se redistribuyen en el repo público.
