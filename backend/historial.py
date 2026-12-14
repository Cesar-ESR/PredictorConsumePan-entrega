"""Completa la solicitud del disparo diario: fecha de hoy e historial de ventas desde S3.

EventBridge Scheduler solo manda {"panaderia_id": "demo-001"}. Esta función agrega:
- `fecha`: hoy en Ciudad de México, si no viene.
- `historial`: las ventas de los 35 días anteriores a `fecha`, leídas de
  s3://$HISTORIAL_BUCKET/historial/{panaderia_id}.json (formato en contracts/README.md).
Si la solicitud ya trae historial, no se toca: así se siguen pudiendo publicar fechas a mano.
"""

import json
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

DIAS_HISTORIAL = 35


def hoy_en_mexico():
    return datetime.now(ZoneInfo("America/Mexico_City")).date().isoformat()


def filtrar_historial(filas, fecha, dias=DIAS_HISTORIAL):
    """Filas con fecha − dias ≤ fecha_fila < fecha. Las fechas son texto AAAA-MM-DD."""
    fin = date.fromisoformat(fecha)
    inicio = (fin - timedelta(days=dias)).isoformat()
    return [fila for fila in filas if inicio <= fila["fecha"] < fecha]


def leer_historial(panaderia_id, cliente_s3=None):
    import boto3

    cliente = cliente_s3 or boto3.client("s3")
    objeto = cliente.get_object(
        Bucket=os.environ["HISTORIAL_BUCKET"], Key=f"historial/{panaderia_id}.json"
    )
    return json.loads(objeto["Body"].read())["filas"]


def completar_solicitud(event, cliente_s3=None):
    """Devuelve una copia del evento con fecha e historial listos para el endpoint."""
    if not isinstance(event, dict):
        return event
    solicitud = dict(event)
    solicitud.setdefault("fecha", hoy_en_mexico())
    if "historial" not in solicitud and isinstance(solicitud.get("panaderia_id"), str):
        filas = leer_historial(solicitud["panaderia_id"], cliente_s3)
        solicitud["historial"] = filtrar_historial(filas, solicitud["fecha"])
    return solicitud
