"""Publica recomendaciones y responde las consultas de la página web."""

import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import boto3

from historial import completar_solicitud
from mensajes import crear_mensaje
from newsvendor import _validar_fecha_y_panaderia, pronosticar_y_calcular


def _clave(datos):
    return {
        "panaderia_id": {"S": datos["panaderia_id"]},
        "sk": {"S": f"REC#{datos['fecha']}"},
    }


def _leer_recomendacion(cliente, clave):
    resultado = cliente.get_item(
        TableName=os.environ["RECOMENDACIONES_TABLE"], Key=clave, ConsistentRead=True
    )
    if "Item" in resultado:
        return resultado["Item"]["recomendacion"]["S"]
    return None


def publicar_recomendacion(event, context):
    """Obtiene el pronóstico y conserva la primera recomendación de cada día."""
    if isinstance(event, dict) and event.get("accion") == "completar_mensaje":
        return _completar_mensaje(event)

    # El disparo diario solo manda panaderia_id: la fecha y el historial se completan aquí.
    event = completar_solicitud(event)
    _validar_fecha_y_panaderia(event)
    cliente = boto3.client("dynamodb")
    # Si ya hay recomendación para ese día, se devuelve sin volver a llamar a SageMaker.
    existente = _leer_recomendacion(cliente, _clave(event))
    if existente is not None:
        return json.loads(existente)

    recomendacion = pronosticar_y_calcular(event, context)
    clave = _clave(recomendacion)
    recomendacion["mensaje"] = crear_mensaje(recomendacion)
    try:
        cliente.put_item(
            TableName=os.environ["RECOMENDACIONES_TABLE"],
            Item={**clave, "recomendacion": {"S": json.dumps(recomendacion, ensure_ascii=False)}},
            ConditionExpression="attribute_not_exists(panaderia_id)",
        )
    except cliente.exceptions.ConditionalCheckFailedException:
        existente = _leer_recomendacion(cliente, clave)
        if existente is None:
            raise RuntimeError("La recomendación publicada ya no está disponible")
        return json.loads(existente)
    return recomendacion


def _completar_mensaje(event):
    """Rellena el mensaje de una recomendación ya publicada sin volver a pronosticar."""
    _validar_fecha_y_panaderia(event)
    cliente = boto3.client("dynamodb")
    clave = _clave(event)
    anterior = _leer_recomendacion(cliente, clave)
    if anterior is None:
        raise ValueError("No hay recomendación publicada para esa panadería y fecha")
    recomendacion = json.loads(anterior)
    previo = recomendacion["mensaje"]
    if previo and previo["origen"] == "bedrock":
        return recomendacion

    nuevo = crear_mensaje(recomendacion)
    if previo and nuevo["origen"] == "plantilla":
        return recomendacion
    recomendacion["mensaje"] = nuevo
    try:
        cliente.update_item(
            TableName=os.environ["RECOMENDACIONES_TABLE"], Key=clave,
            UpdateExpression="SET #recomendacion = :nueva",
            ConditionExpression="#recomendacion = :anterior",
            ExpressionAttributeNames={"#recomendacion": "recomendacion"},
            ExpressionAttributeValues={
                ":anterior": {"S": anterior},
                ":nueva": {"S": json.dumps(recomendacion, ensure_ascii=False)},
            },
        )
    except cliente.exceptions.ConditionalCheckFailedException:
        actual = _leer_recomendacion(cliente, clave)
        if actual is not None and (resultado := json.loads(actual))["mensaje"] is not None:
            return resultado
        raise RuntimeError("La recomendación cambió mientras se completaba el mensaje")
    return recomendacion


def _respuesta(codigo, cuerpo):
    return {
        "statusCode": codigo,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": cuerpo,
    }


def obtener_recomendacion(event, _context):
    """Devuelve la recomendación guardada de la panadería y fecha solicitadas."""
    consulta = (event.get("queryStringParameters") or {}).copy()
    if "fecha" not in consulta:
        consulta["fecha"] = datetime.now(ZoneInfo("America/Mexico_City")).date().isoformat()
    try:
        _validar_fecha_y_panaderia(consulta)
    except ValueError as error:
        return _respuesta(400, json.dumps({"error": str(error)}, ensure_ascii=False))

    # La ruta de la demo solo sirve datos de la panadería autorizada para ella.
    cuerpo = None
    if consulta["panaderia_id"] == os.environ["PANADERIA_DEMO_ID"]:
        cuerpo = _leer_recomendacion(boto3.client("dynamodb"), _clave(consulta))
    if cuerpo is None:
        return _respuesta(404, json.dumps({"error": "No hay recomendación para esa panadería y fecha"},
                                           ensure_ascii=False))
    return _respuesta(200, cuerpo)
