# backend/ — Persona B (AWS)

Lambdas en Python (newsvendor, orquestación, Bedrock), plantilla AWS SAM, DynamoDB, API Gateway, EventBridge Scheduler.

Entrada: [`contracts/prediction.schema.json`](../contracts/prediction.schema.json) + [`contracts/products.json`](../contracts/products.json).
Mientras ML no esté listo, usar [`contracts/examples/prediction.example.json`](../contracts/examples/prediction.example.json) como mock.

Desde la raíz del repositorio, ejecuta el cálculo local con Python:

```powershell
python -m backend.newsvendor contracts/examples/prediction.example.json contracts/products.json
```

El comando devuelve la recomendación según [`recomendacion.schema.json`](../contracts/recomendacion.schema.json). Si el percentil cae fuera de `p05`–`p95`, usa el extremo correspondiente y lo indica en `decision.topado`. Un costo de decisión total de cero sigue siendo un error del catálogo.

## Invocación local con AWS SAM

Con SAM CLI y Docker en ejecución, invoca la Lambda desde la raíz del repositorio.

```powershell
sam local invoke CalcularHorneadoFunction --template backend/template.yaml --event contracts/examples/prediction.example.json
```

La función recibe directamente el JSON del pronóstico y devuelve la recomendación. SAM monta el catálogo de `contracts/` como una capa de Lambda, por lo que el evento solo contiene el pronóstico. Para el ejemplo, la salida es de 51 conchas, 131 bolillos, 29 cuernitos, 37 donas y 30 polvorones.

## Pronóstico y cálculo en una sola invocación

`PronosticarYCalcularFunction` recibe la fecha, el identificador de la panadería y su historial de ventas, como en [`inference_request.example.json`](../contracts/examples/inference_request.example.json). En AWS, invoca `predictor-pan` en la región del stack, calcula la recomendación y la guarda en DynamoDB. Si ya existe una para esa panadería y fecha, devuelve la que está guardada.

El parámetro SAM `SageMakerEndpointName` configura el endpoint y limita el permiso `sagemaker:InvokeEndpoint` del rol al recurso correspondiente.

La publicación usa `BedrockModelId` para **redactar** el mensaje de la madrugada ([`mensajes.py`](mensajes.py)). El código interpreta los motivos del pronóstico y arma explicaciones ya correctas, como "Las conchas se acabaron ayer a las 14:13; por eso hoy van más" o "Los martes se vende menos bolillo y cuernito". Bedrock escribe 2 o 3 oraciones con las cantidades y las 2 explicaciones más útiles. El texto solo se guarda con `mensaje.origen = "bedrock"` si cada pan aparece con su cantidad exacta y no trae ninguna cifra que no venga en los datos. Si no pasa, se reintenta una vez y después se guarda la plantilla con `origen = "plantilla"`. **El LLM nunca decide cantidades.** Para completar una recomendación publicada, invoca la misma Lambda con `{"accion":"completar_mensaje","panaderia_id":"demo-001","fecha":"2026-12-14"}`. Un reintento puede sustituir una plantilla por un mensaje válido de Bedrock y conserva los demás campos de la recomendación.

## Disparo diario

EventBridge Scheduler (`DisparoDiario`) invoca `PronosticarYCalcularFunction` a las **3:00 a. m. de Ciudad de México** con `{"panaderia_id": "demo-001"}`. La Lambda completa la solicitud en [`historial.py`](historial.py):

- `fecha`: hoy en Ciudad de México.
- `historial`: los 35 días anteriores, tomados de `s3://predictor-pan-CUENTA-REGION/historial/demo-001.json`. El parámetro `HistorialBucket` cambia el bucket. El archivo lo genera [`ml/make_historial.py`](../ml/make_historial.py) y su formato está en [`contracts/README.md`](../contracts/README.md#historial-de-la-demo-en-s3).

Si la solicitud ya trae `historial`, no se lee S3: así se puede publicar una fecha a mano. Si ya existe la recomendación del día, se devuelve sin volver a llamar a SageMaker.

## Consultar desde el frontend

`GET /recomendacion?panaderia_id=demo-001&fecha=2026-12-15` lee la recomendación publicada en DynamoDB. Si se omite `fecha`, consulta el día actual en Ciudad de México. La API devuelve `400` si la consulta es inválida y `404` si no hay recomendación para la panadería y fecha.

Después de desplegar el stack, usa su salida `RecomendacionesApiUrl` en `VITE_API_URL`. Configura `FrontendOrigin` con el origen de la web. La ruta de la demo solo sirve la panadería configurada en `PanaderiaDemoId`, que por defecto es `demo-001`.

Sin llaves de AWS en el código: las Lambdas usan roles de IAM.
