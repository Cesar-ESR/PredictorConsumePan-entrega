"""Historial de ventas de la panadería de la demo (`demo-001`), listo para subir a S3.

La panadería de la demo no existe, así que no hay ventas reales de 2026. Este script
"repite" ventas reales de la panadería francesa (Kaggle) en fechas de 2026: corre cada
fecha un número exacto de semanas, de modo que un martes sigue siendo martes.

Por qué 266 semanas (2021-11-10 -> 2026-12-16):
- La panadería real cerró los miércoles del 17-nov al 15-dic de 2021. Si el día a
  pronosticar no tiene ventas del mismo día de la semana en las 4 semanas previas, el
  modelo se dispara en los productos chicos (donas y polvorones ~50 en vez de ~7).
- Con este corrimiento, del 13-dic-2026 al 19-ene-2027 todos los días dan números normales.
  El primer día raro es el miércoles 20-ene-2027.

Cada madrugada, la Lambda lee este archivo, toma los 35 días anteriores a la fecha y llama
al endpoint. Formato: contracts/README.md, sección "Historial de la demo en S3".

Uso:
    python ml/make_historial.py                                   # escribe data/processed/historial/demo-001.json
    python ml/make_historial.py --subir s3://BUCKET/historial/demo-001.json   # además lo sube (perfil: AWS_PROFILE)
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from make_request import COLUMNAS

ROOT = Path(__file__).resolve().parent.parent
SEMANAS = 266
DESDE, HASTA = "2026-10-01", "2027-01-31"  # 35+ días antes de diciembre, y holgura después de la revisión


def construir(csv: Path, panaderia_id: str) -> dict:
    df = pd.read_csv(csv, parse_dates=["fecha"])
    df["fecha"] = df["fecha"] + pd.Timedelta(weeks=SEMANAS)
    df = df[(df["fecha"] >= DESDE) & (df["fecha"] <= HASTA)].sort_values(["fecha", "producto_id"])
    df["fecha"] = df["fecha"].dt.strftime("%Y-%m-%d")
    for c in ("hora_apertura", "hora_cierre", "hora_ultima_venta"):
        df[c] = df[c].round(2)
    filas = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in df[COLUMNAS].to_dict("records")]
    return {
        "panaderia_id": panaderia_id,
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "origen": f"ventas reales de la panadería francesa (Kaggle) corridas {SEMANAS} semanas",
        "desde": filas[0]["fecha"],
        "hasta": filas[-1]["fecha"],
        "filas": filas,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=ROOT / "data" / "processed" / "sm" / "ventas.csv")
    ap.add_argument("--panaderia", default="demo-001")
    ap.add_argument("--salida", type=Path, default=None)
    ap.add_argument("--subir", metavar="S3_URI", help="s3://bucket/llave donde dejar el archivo")
    args = ap.parse_args()

    salida = args.salida or ROOT / "data" / "processed" / "historial" / f"{args.panaderia}.json"
    datos = construir(args.csv, args.panaderia)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8", newline="\n")
    dias = len({f["fecha"] for f in datos["filas"]})
    print(f"{salida}: {len(datos['filas'])} filas, {dias} días con ventas, {datos['desde']} a {datos['hasta']}")

    if args.subir:
        import boto3
        bucket, _, llave = args.subir.removeprefix("s3://").partition("/")
        boto3.client("s3").upload_file(str(salida), bucket, llave, ExtraArgs={"ContentType": "application/json"})
        print(f"subido a {args.subir}")


if __name__ == "__main__":
    main()
