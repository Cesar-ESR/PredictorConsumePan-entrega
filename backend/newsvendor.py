"""Calcula cuántas piezas hornear con el pronóstico y los costos por producto."""

import argparse
import json
import math
import os
from bisect import bisect_left
from contextlib import closing
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path


PERCENTILES = tuple(range(5, 100, 5))
CLAVES_PERCENTILES = tuple(f"p{percentil:02d}" for percentil in PERCENTILES)


def _numero_no_negativo(valor, campo):
    if isinstance(valor, bool) or not isinstance(valor, (int, float, Decimal)):
        raise ValueError(f"{campo} debe ser un número finito no negativo")

    # Los valores del JSON son decimales. El cálculo exacto evita sumar una
    # pieza al redondear un resultado entero por un error de punto flotante.
    try:
        numero = Fraction(str(valor))
    except ValueError as error:
        raise ValueError(f"{campo} debe ser un número finito no negativo") from error
    if numero < 0:
        raise ValueError(f"{campo} debe ser un número finito no negativo")
    return numero


def _calcular_detalle(prediccion, producto):
    producto_id = prediccion["producto_id"]
    pred = _numero_no_negativo(prediccion["pred"], f"{producto_id}.pred")
    precio = _numero_no_negativo(producto["precio"], f"{producto_id}.precio")
    costo = _numero_no_negativo(producto["costo"], f"{producto_id}.costo")
    recuperacion = _numero_no_negativo(
        producto["recuperacion_sobrante"], f"{producto_id}.recuperacion_sobrante"
    )
    if not recuperacion <= costo <= precio:
        raise ValueError(f"{producto_id}: se requiere recuperación ≤ costo ≤ precio")

    costo_faltante = precio - costo
    costo_sobrante = costo - recuperacion
    costo_total = costo_faltante + costo_sobrante
    if costo_total == 0:
        raise ValueError(f"{producto_id}: los costos de faltante y sobrante son cero")
    proporcion = costo_faltante / costo_total
    percentil_original = 100 * proporcion
    percentil = max(PERCENTILES[0], min(PERCENTILES[-1], percentil_original))
    topado = None
    if percentil != percentil_original:
        topado = "alto" if percentil_original > percentil else "bajo"

    factores_pct = prediccion["factores_pct"]
    if not isinstance(factores_pct, dict) or factores_pct.keys() != set(CLAVES_PERCENTILES):
        raise ValueError(f"{producto_id}: se requieren los percentiles p05 a p95 en pasos de 5")
    factores = {
        clave: _numero_no_negativo(factores_pct[clave], f"{producto_id}.factores_pct.{clave}")
        for clave in CLAVES_PERCENTILES
    }
    valores = list(factores.values())
    if valores != sorted(valores):
        raise ValueError(f"{producto_id}: los factores deben ir en orden no decreciente")

    superior = bisect_left(PERCENTILES, percentil)
    factor = valores[superior]
    if PERCENTILES[superior] != percentil:
        inferior = superior - 1
        peso = (percentil - PERCENTILES[inferior]) / (PERCENTILES[superior] - PERCENTILES[inferior])
        factor = valores[inferior] + peso * (factor - valores[inferior])

    return {
        "piezas": math.ceil(pred * factor),
        "pred": float(pred),
        "rango": {
            clave: math.floor(pred * factores[clave] + Fraction(1, 2))
            for clave in ("p10", "p90")
        },
        "decision": {
            "costo_faltante": float(costo_faltante),
            "costo_sobrante": float(costo_sobrante),
            "proporcion_critica": float(round(proporcion, 3)),
            "percentil_usado": float(round(percentil, 1)),
            "factor": float(round(factor, 3)),
            "topado": topado,
        },
    }


def calcular_piezas(prediccion, producto):
    """Devuelve únicamente las piezas a hornear para un producto."""
    return _calcular_detalle(prediccion, producto)["piezas"]


def calcular_recomendacion(pronostico, catalogo):
    """Genera la recomendación de horneado que consume la página web."""
    productos = {}
    for producto in catalogo["productos"]:
        producto_id = producto["producto_id"]
        if producto_id in productos:
            raise ValueError(f"{producto_id}: producto duplicado en el catálogo")
        productos[producto_id] = producto

    recomendaciones = {}
    for prediccion in pronostico["predicciones"]:
        producto_id = prediccion["producto_id"]
        if producto_id in recomendaciones:
            raise ValueError(f"{producto_id}: producto duplicado en el pronóstico")
        if producto_id not in productos:
            raise ValueError(f"{producto_id}: producto ausente del catálogo")
        producto = productos[producto_id]
        recomendaciones[producto_id] = {
            "producto_id": producto_id,
            "nombre": producto["nombre"],
            "nombre_plural": producto["nombre_plural"],
            **_calcular_detalle(prediccion, producto),
            "costos_fuente": producto["fuente"],
            "motivos": prediccion["motivos"],
        }

    return {
        "fecha": pronostico["fecha"],
        "panaderia_id": pronostico["panaderia_id"],
        "modelo_version": pronostico["modelo_version"],
        "generado_en": pronostico["generado_en"],
        "recomendaciones": list(recomendaciones.values()),
        "mensaje": None,
    }


def _validar_fecha_y_panaderia(event):
    fecha = event.get("fecha")
    try:
        fecha_valida = date.fromisoformat(fecha).isoformat() == fecha
    except (TypeError, ValueError):
        fecha_valida = False
    if not fecha_valida:
        raise ValueError("fecha debe tener el formato AAAA-MM-DD")

    panaderia_id = event.get("panaderia_id")
    if not isinstance(panaderia_id, str) or not panaderia_id.strip():
        raise ValueError("panaderia_id debe ser un texto no vacío")


def lambda_handler(event, _context):
    """Recibe directamente el JSON de pronóstico diario del contrato."""
    if not isinstance(event, dict):
        raise ValueError("El pronóstico debe ser un objeto JSON")
    _validar_fecha_y_panaderia(event)
    for campo in ("modelo_version", "generado_en"):
        valor = event.get(campo)
        if not isinstance(valor, str) or not valor.strip():
            raise ValueError(f"{campo} debe ser un texto no vacío")

    predicciones = event.get("predicciones")
    if not isinstance(predicciones, list) or not predicciones:
        raise ValueError("predicciones debe ser una lista no vacía")
    for posicion, prediccion in enumerate(predicciones):
        if not isinstance(prediccion, dict):
            raise ValueError(f"predicciones[{posicion}] debe ser un objeto JSON")
        producto_id = prediccion.get("producto_id")
        if not isinstance(producto_id, str) or not producto_id.strip():
            raise ValueError(f"predicciones[{posicion}].producto_id debe ser un texto no vacío")
        for campo in ("pred", "factores_pct"):
            if campo not in prediccion:
                raise ValueError(f"{producto_id}: falta el campo {campo}")
        if not isinstance(prediccion.get("motivos"), list):
            raise ValueError(f"{producto_id}: motivos debe ser una lista")

    ruta_catalogo = Path(os.environ.get("CATALOGO_RUTA", "/opt/products.json"))
    with ruta_catalogo.open(encoding="utf-8") as archivo:
        catalogo = json.load(archivo, parse_float=Decimal)

    return calcular_recomendacion(event, catalogo)


def pronosticar_y_calcular(event, context):
    """Obtiene el pronóstico de SageMaker a partir del historial y calcula el horneado."""
    if not isinstance(event, dict):
        raise ValueError("La solicitud de inferencia debe ser un objeto JSON")
    _validar_fecha_y_panaderia(event)

    historial = event.get("historial")
    if not isinstance(historial, list) or not historial:
        raise ValueError("historial debe ser una lista no vacía")
    if not all(isinstance(fila, dict) for fila in historial):
        raise ValueError("Cada fila de historial debe ser un objeto JSON")

    import boto3
    from botocore.config import Config

    solicitud = {campo: event[campo] for campo in ("fecha", "panaderia_id", "historial")}
    runtime = boto3.client(
        "sagemaker-runtime",
        config=Config(connect_timeout=3, read_timeout=70, retries={"total_max_attempts": 1}),
    )
    respuesta = runtime.invoke_endpoint(
        EndpointName=os.environ["SAGEMAKER_ENDPOINT_NAME"],
        ContentType="application/json",
        Accept="application/json",
        Body=json.dumps(solicitud, allow_nan=False).encode("utf-8"),
    )
    with closing(respuesta["Body"]) as cuerpo:
        try:
            pronostico = json.load(cuerpo, parse_float=Decimal)
        except (json.JSONDecodeError, UnicodeError) as error:
            raise ValueError("SageMaker devolvió un cuerpo que no es JSON válido") from error

    if not isinstance(pronostico, dict) or (
        pronostico.get("fecha") != solicitud["fecha"]
        or pronostico.get("panaderia_id") != solicitud["panaderia_id"]
    ):
        raise ValueError("El pronóstico de SageMaker no corresponde a la fecha y panadería solicitadas")

    return lambda_handler(pronostico, context)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pronostico", type=Path, help="Ruta del JSON de predicción diaria")
    parser.add_argument("catalogo", type=Path, help="Ruta del JSON del catálogo y sus costos")
    args = parser.parse_args()

    try:
        with args.pronostico.open(encoding="utf-8") as archivo:
            pronostico = json.load(archivo, parse_float=Decimal)
        with args.catalogo.open(encoding="utf-8") as archivo:
            catalogo = json.load(archivo, parse_float=Decimal)
        recomendacion = calcular_recomendacion(pronostico, catalogo)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"No se pudo calcular la recomendación: {error}\n")

    print(json.dumps(recomendacion, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
