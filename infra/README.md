# infra/ — infraestructura como código

Región: **us-east-2** (región base de la cuenta; fuera de ella los servicios se deniegan).

## `ml-base.yaml` (CloudFormation)

- Bucket S3 privado y cifrado `predictor-pan-<cuenta>-us-east-2`: `datos/`, `codigo/`, `modelos/`.
- Rol `predictor-pan-sagemaker-us-east-2` que asume SageMaker, con mínimo privilegio: solo ese bucket, sus logs, métricas y descargar la imagen del contenedor.

```powershell
aws cloudformation deploy --template-file infra/ml-base.yaml --stack-name predictor-pan-ml-base --capabilities CAPABILITY_NAMED_IAM --tags proyecto=predictor-pan --profile pan
```

Todos los recursos llevan la etiqueta `proyecto=predictor-pan`.
