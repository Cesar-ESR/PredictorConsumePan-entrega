"""Inferencia del endpoint de SageMaker (contenedor sagemaker-xgboost, script mode).

SageMaker llama a estas 4 funciones en orden:
    model_fn(model_dir)            -> carga modelo + factores + metadatos (una vez)
    input_fn(body, content_type)   -> lee el JSON de la petición
    predict_fn(datos, modelo)      -> features + predicción + motivos
    output_fn(resultado, accept)   -> JSON según contracts/prediction.schema.json

Petición (ver contracts/examples/inference_request.example.json):
    {"fecha": "2022-10-01", "panaderia_id": "...", "historial": [ filas del formato canónico ]}
El historial debe cubrir al menos los 28 días anteriores a `fecha`.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

import canonical
import features

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MIN_DIAS_HISTORIAL = 14


def model_fn(model_dir):
    d = Path(model_dir)
    modelo = xgb.XGBRegressor(enable_categorical=True)
    modelo.load_model(d / "xgboost-model.json")
    return {
        "modelo": modelo,
        "factores": json.loads((d / "factores.json").read_text(encoding="utf-8")),
        "meta": json.loads((d / "metadata.json").read_text(encoding="utf-8")),
    }


def input_fn(body, content_type="application/json"):
    if content_type != "application/json":
        raise ValueError(f"Solo se acepta application/json, llegó {content_type}")
    return json.loads(body)


def _motivos(r) -> list[dict]:
    """Por qué hoy es distinto. Reglas simples y explicables sobre las features (no LLM)."""
    m = []
    base = r["media_28d"]
    if pd.notna(r["media_mismo_dia_4sem"]) and pd.notna(base) and base > 0:
        ratio = r["media_mismo_dia_4sem"] / base
        if ratio <= 0.9 or ratio >= 1.1:
            m.append({"codigo": "dia_semana", "efecto": "baja" if ratio < 1 else "sube",
                      "detalle": DIAS[int(r["dia_semana"])]})
    if r["festivo"] == 1:
        m.append({"codigo": "festivo", "efecto": "sube" if r["pred"] >= base else "baja", "detalle": "día festivo"})
    elif r["dias_a_festivo"] == 1:
        m.append({"codigo": "festivo", "efecto": "sube" if r["pred"] >= base else "baja", "detalle": "víspera de festivo"})
    if r["quincena"] == 1 and r["pais"] == "MX":
        m.append({"codigo": "quincena", "efecto": "sube", "detalle": f"día {int(r['dia_mes'])}"})
    if pd.notna(r["media_7d"]) and pd.notna(base) and base > 0:
        t = r["media_7d"] / base
        if t >= 1.15 or t <= 0.85:
            m.append({"codigo": "tendencia_reciente", "efecto": "sube" if t > 1 else "baja",
                      "detalle": f"última semana {abs(t - 1):.0%} {'arriba' if t > 1 else 'abajo'} del mes"})
    if r["agotado_ayer"] == 1:
        hora = r.get("hora_agotado_ayer")
        detalle = f"se acabó ayer a las {int(hora):02d}:{int(round(hora % 1 * 60)):02d}" if pd.notna(hora) else "se acabó ayer"
        m.append({"codigo": "agotado_reciente", "efecto": "sube", "detalle": detalle})
    return m


def predict_fn(req, artefactos):
    meta, modelo = artefactos["meta"], artefactos["modelo"]
    objetivo = pd.Timestamp(req["fecha"])
    panaderia = req.get("panaderia_id", "sin-id")

    hist = pd.DataFrame(req["historial"])
    hist["fecha"] = pd.to_datetime(hist["fecha"])
    hist["panaderia_id"] = panaderia
    hist = hist[(hist["fecha"] < objetivo) & hist["producto_id"].isin(meta["productos"])]
    dias = hist["fecha"].nunique()
    if dias < MIN_DIAS_HISTORIAL:
        raise ValueError(f"Historial insuficiente: {dias} días (mínimo {MIN_DIAS_HISTORIAL}, ideal 28+)")

    prep = canonical.prepare(hist)
    productos_hoy = sorted(prep["producto_id"].unique())
    hoy = pd.DataFrame({"panaderia_id": panaderia, "fecha": objetivo, "producto_id": productos_hoy,
                        "piezas": np.nan, "demanda": np.nan, "agotado": False})
    data = features.build(pd.concat([prep, hoy], ignore_index=True), meta["pais"],
                          meta["productos"], meta["festivos"], objetivo=objetivo)
    filas = data[data["fecha"] == objetivo].copy()
    filas["pred"] = modelo.predict(filas[features.FEATURES]).clip(min=0)
    filas["pais"] = meta["pais"]

    # Hora a la que se agotó ayer (si se sabe), para el motivo.
    ayer = prep[(prep["fecha"] == objetivo - pd.Timedelta(days=1)) & prep["agotado"]]
    filas = filas.merge(ayer[["producto_id", "hora_ultima_venta"]].rename(columns={"hora_ultima_venta": "hora_agotado_ayer"}),
                        on="producto_id", how="left")

    return {
        "fecha": objetivo.date().isoformat(),
        "panaderia_id": panaderia,
        "modelo_version": meta.get("modelo_version", "desconocida"),
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "predicciones": [{
            "producto_id": r["producto_id"],
            "pred": round(float(r["pred"]), 1),
            "factores_pct": artefactos["factores"][r["producto_id"]],
            "motivos": _motivos(r),
        } for _, r in filas.iterrows()],
    }


def output_fn(resultado, accept="application/json"):
    return json.dumps(resultado, ensure_ascii=False)
