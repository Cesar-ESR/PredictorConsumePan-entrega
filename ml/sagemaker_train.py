"""Lanza el entrenamiento en Amazon SageMaker desde tu computadora (con boto3, sin el SDK).

Uso:
    python ml/sagemaker_train.py "data/raw/french_bakery/Bakery sales.csv" [--instance ml.g5.xlarge] [--local-only]

Qué hace, paso a paso (lo mismo que haría el SDK de SageMaker por debajo):
1. Convierte la fuente al formato canónico y lo sube a S3 (canal "train").
2. Empaqueta el código de ml/ en sourcedir.tar.gz y lo sube a S3.
3. Crea un training job con el contenedor oficial de XGBoost en "script mode":
   el contenedor descarga nuestro código y ejecuta train.py.
4. Espera, muestra las métricas y dónde quedó el modelo (model.tar.gz).
"""
import argparse
import io
import json
import tarfile
import time
from datetime import datetime
from pathlib import Path

import boto3

from sources import french_bakery

ML_DIR = Path(__file__).resolve().parent
ROOT = ML_DIR.parent
REGION = "us-east-2"
PROFILE = "pan"
STACK = "predictor-pan-ml-base"
XGB_IMAGE = f"257758044811.dkr.ecr.{REGION}.amazonaws.com/sagemaker-xgboost:3.2-0"
CODE_FILES = ["train.py", "inference.py", "canonical.py", "features.py", "backtest.py", "sources/__init__.py", "sources/french_bakery.py"]
# El contenedor ya trae pandas/numpy/xgboost; solo falta la librería de festivos.
CONTAINER_REQUIREMENTS = "holidays>=0.60,<0.110\n"


def stack_outputs(session):
    cf = session.client("cloudformation")
    outs = cf.describe_stacks(StackName=STACK)["Stacks"][0]["Outputs"]
    return {o["OutputKey"]: o["OutputValue"] for o in outs}


def source_tarball() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel in CODE_FILES:
            tar.add(ML_DIR / rel, arcname=rel)
        req = CONTAINER_REQUIREMENTS.encode()
        info = tarfile.TarInfo("requirements.txt")
        info.size = len(req)
        tar.addfile(info, io.BytesIO(req))
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--instance", default="ml.g5.xlarge")
    ap.add_argument("--corte", default="2022-04-01")
    ap.add_argument("--local-only", action="store_true", help="solo genera el CSV canónico local")
    args = ap.parse_args()

    # 1) Datos en formato canónico
    local = ROOT / "data" / "processed" / "sm"
    local.mkdir(parents=True, exist_ok=True)
    french_bakery.load(args.csv).to_csv(local / "ventas.csv", index=False)
    print("CSV canónico:", local / "ventas.csv")
    if args.local_only:
        return

    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    out = stack_outputs(session)
    bucket, role = out["BucketName"], out["SageMakerRoleArn"]
    s3 = session.client("s3")
    job = f"predictor-pan-{datetime.now():%Y%m%d-%H%M%S}"

    s3.upload_file(str(local / "ventas.csv"), bucket, f"datos/{french_bakery.PANADERIA_ID}/ventas.csv")
    s3.put_object(Bucket=bucket, Key=f"codigo/{job}/sourcedir.tar.gz", Body=source_tarball())

    # 2) Training job. Los hiperparámetros van codificados en JSON, como lo hace el SDK.
    hp = {
        "sagemaker_program": "train.py",
        "sagemaker_submit_directory": f"s3://{bucket}/codigo/{job}/sourcedir.tar.gz",
        "sagemaker_region": REGION,
        "corte": args.corte,
        "pais": french_bakery.PAIS,
    }
    sm = session.client("sagemaker")
    sm.create_training_job(
        TrainingJobName=job,
        RoleArn=role,
        # El contenedor oficial no acepta MetricDefinitions propias: las métricas se leen del log.
        AlgorithmSpecification={"TrainingImage": XGB_IMAGE, "TrainingInputMode": "File"},
        HyperParameters={k: json.dumps(v) for k, v in hp.items()},
        InputDataConfig=[{
            "ChannelName": "train",
            "DataSource": {"S3DataSource": {"S3DataType": "S3Prefix", "S3Uri": f"s3://{bucket}/datos/{french_bakery.PANADERIA_ID}/",
                                            "S3DataDistributionType": "FullyReplicated"}},
            "ContentType": "text/csv",
        }],
        OutputDataConfig={"S3OutputPath": f"s3://{bucket}/modelos/"},
        ResourceConfig={"InstanceType": args.instance, "InstanceCount": 1, "VolumeSizeInGB": 10},
        StoppingCondition={"MaxRuntimeInSeconds": 1800},  # tope de costo: nunca más de 30 min
        Tags=[{"Key": "proyecto", "Value": "predictor-pan"}],
    )
    print(f"Training job lanzado: {job} en {args.instance}")

    # 3) Esperar
    while True:
        d = sm.describe_training_job(TrainingJobName=job)
        status, secondary = d["TrainingJobStatus"], d.get("SecondaryStatus")
        print(f"  {datetime.now():%H:%M:%S} {status} / {secondary}")
        if status in ("Completed", "Failed", "Stopped"):
            break
        time.sleep(30)

    if status != "Completed":
        print("FALLÓ:", d.get("FailureReason"))
    logs = session.client("logs")
    eventos = logs.filter_log_events(logGroupName="/aws/sagemaker/TrainingJobs", logStreamNamePrefix=job,
                                     filterPattern='"METRICAS"').get("events", [])
    for e in eventos:
        print(" ", e["message"].strip())
    print("Segundos facturados:", d.get("BillableTimeInSeconds"))
    print("Modelo:", d.get("ModelArtifacts", {}).get("S3ModelArtifacts"))
    print(f"Logs: CloudWatch > /aws/sagemaker/TrainingJobs > {job}")


if __name__ == "__main__":
    main()
