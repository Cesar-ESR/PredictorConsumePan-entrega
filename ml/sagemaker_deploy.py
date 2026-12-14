"""Despliega (o actualiza) el endpoint SERVERLESS de SageMaker con el último modelo entrenado.

Uso:  python ml/sagemaker_deploy.py [--job predictor-pan-AAAAMMDD-HHMMSS] [--probar]

- Model: el contenedor oficial de XGBoost + nuestro model.tar.gz, que ya trae code/inference.py.
- Endpoint config: Serverless (escala a cero: sin peticiones no cobra).
- Endpoint: siempre se llama `predictor-pan`; actualizarlo no cambia el nombre que usa la Lambda.
"""
import argparse
import json
import time
from pathlib import Path

import boto3

REGION, PROFILE, STACK = "us-east-2", "pan", "predictor-pan-ml-base"
ENDPOINT = "predictor-pan"
XGB_IMAGE = f"257758044811.dkr.ecr.{REGION}.amazonaws.com/sagemaker-xgboost:3.2-0"
ROOT = Path(__file__).resolve().parent.parent


def ultimo_job(sm):
    jobs = sm.list_training_jobs(NameContains="predictor-pan-", StatusEquals="Completed",
                                 SortBy="CreationTime", SortOrder="Descending", MaxResults=1)
    return jobs["TrainingJobSummaries"][0]["TrainingJobName"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", help="training job a desplegar (por defecto, el último completado)")
    ap.add_argument("--memoria", type=int, default=2048, help="MB del endpoint serverless")
    ap.add_argument("--probar", action="store_true", help="invoca el endpoint con la petición de ejemplo")
    args = ap.parse_args()

    s = boto3.Session(profile_name=PROFILE, region_name=REGION)
    sm = s.client("sagemaker")
    role = {o["OutputKey"]: o["OutputValue"] for o in
            s.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"][0]["Outputs"]}["SageMakerRoleArn"]

    job = args.job or ultimo_job(sm)
    artefacto = sm.describe_training_job(TrainingJobName=job)["ModelArtifacts"]["S3ModelArtifacts"]
    sufijo = time.strftime("%H%M%S")  # cada despliegue crea Model/Config nuevos (son inmutables)
    modelo, config = f"{job}-m{sufijo}", f"{job}-c{sufijo}"
    print("Desplegando", job)

    sm.create_model(
        ModelName=modelo, ExecutionRoleArn=role,
        PrimaryContainer={"Image": XGB_IMAGE, "ModelDataUrl": artefacto, "Environment": {
            "SAGEMAKER_PROGRAM": "inference.py",
            "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code",
            "SAGEMAKER_REGION": REGION,
            # En serverless el servidor corre sin permisos sobre /opt/venv: el contenedor
            # "instala" nuestro código con pip, así que lo mandamos a /tmp y lo importamos
            # directo desde code/.
            "PIP_TARGET": "/tmp/pip-target",
            "PYTHONPATH": "/opt/ml/model/code",
        }},
        Tags=[{"Key": "proyecto", "Value": "predictor-pan"}])
    sm.create_endpoint_config(
        EndpointConfigName=config,
        ProductionVariants=[{"VariantName": "AllTraffic", "ModelName": modelo,
                             "ServerlessConfig": {"MemorySizeInMB": args.memoria, "MaxConcurrency": 2}}],
        Tags=[{"Key": "proyecto", "Value": "predictor-pan"}])

    actual = next((e for e in sm.list_endpoints(NameContains=ENDPOINT)["Endpoints"]
                   if e["EndpointName"] == ENDPOINT), None)
    if actual and actual["EndpointStatus"] == "Failed":
        # Un endpoint fallido no se puede actualizar: se borra y se crea de nuevo.
        print("Borrando endpoint fallido...")
        sm.delete_endpoint(EndpointName=ENDPOINT)
        sm.get_waiter("endpoint_deleted").wait(EndpointName=ENDPOINT)
        actual = None
    existe = actual is not None
    if existe:
        sm.update_endpoint(EndpointName=ENDPOINT, EndpointConfigName=config)
    else:
        sm.create_endpoint(EndpointName=ENDPOINT, EndpointConfigName=config,
                           Tags=[{"Key": "proyecto", "Value": "predictor-pan"}])
    print(("Actualizando" if existe else "Creando"), "endpoint", ENDPOINT, "(tarda unos minutos)...")
    while True:
        d = sm.describe_endpoint(EndpointName=ENDPOINT)
        print(f"  {time.strftime('%H:%M:%S')} {d['EndpointStatus']}")
        if d["EndpointStatus"] in ("InService", "Failed"):
            break
        time.sleep(30)
    if d["EndpointStatus"] == "Failed":
        print("FALLÓ:", d.get("FailureReason"))
        return

    if args.probar:
        rt = s.client("sagemaker-runtime")
        body = (ROOT / "contracts" / "examples" / "inference_request.example.json").read_text(encoding="utf-8")
        for intento in ("en frío", "en caliente"):
            t = time.time()
            r = rt.invoke_endpoint(EndpointName=ENDPOINT, ContentType="application/json",
                                   Accept="application/json", Body=body.encode("utf-8"))
            res = json.loads(r["Body"].read())
            print(f"Invocación {intento}: {time.time() - t:.1f} s")
        for p in res["predicciones"]:
            print(f"  {p['producto_id']:<9} pred={p['pred']:>6}  motivos={[m['codigo'] for m in p['motivos']]}")


if __name__ == "__main__":
    main()
