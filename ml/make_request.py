"""Genera una petición de ejemplo para el endpoint a partir del CSV canónico.

Uso: python ml/make_request.py [--sintetico] [--fecha 2022-10-01] [--dias 35] [--salida contracts/examples/inference_request.example.json]
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
COLUMNAS = ["fecha", "producto_id", "piezas", "hora_apertura", "hora_cierre", "hora_ultima_venta", "tickets"]


def sintetico(fecha: pd.Timestamp, dias: int, semilla: int = 7) -> pd.DataFrame:
    """Historial inventado con patrón semanal y algunos agotados. Solo para ejemplos."""
    rng = np.random.default_rng(semilla)
    base = {"bolillo": 180, "concha": 45, "cuernito": 50, "dona": 9, "polvoron": 7}
    semana = [1.0, 0.85, 0.9, 0.9, 1.0, 1.3, 1.6]  # lunes..domingo
    filas = []
    for f in pd.date_range(fecha - pd.Timedelta(days=dias), fecha - pd.Timedelta(days=1)):
        if f.day_of_week == 2:  # cerrado los miércoles
            continue
        for prod, b in base.items():
            piezas = max(0, round(rng.normal(b * semana[f.day_of_week], b * 0.12)))
            agotado = prod in ("concha", "cuernito") and rng.random() < 0.3
            filas.append({"fecha": f, "producto_id": prod, "piezas": float(piezas), "hora_apertura": 7.0,
                          "hora_cierre": 19.0 if f.day_of_week < 6 else 13.0,
                          "hora_ultima_venta": round(rng.uniform(11, 15), 2) if agotado else 18.8 if f.day_of_week < 6 else 12.9,
                          "tickets": float(max(1, round(piezas * 0.7)))})
    return pd.DataFrame(filas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(ROOT / "data" / "processed" / "sm" / "ventas.csv"))
    ap.add_argument("--fecha", default="2022-10-01")
    ap.add_argument("--dias", type=int, default=35)
    ap.add_argument("--salida", default=str(ROOT / "contracts" / "examples" / "inference_request.example.json"))
    ap.add_argument("--sintetico", action="store_true",
                    help="números inventados (para el repo público: los datos de Kaggle no se redistribuyen)")
    args = ap.parse_args()

    fecha = pd.Timestamp(args.fecha)
    df = sintetico(fecha, args.dias) if args.sintetico else pd.read_csv(args.csv, parse_dates=["fecha"])
    h = df[(df["fecha"] < fecha) & (df["fecha"] >= fecha - pd.Timedelta(days=args.dias))][COLUMNAS].copy()
    h["fecha"] = h["fecha"].dt.strftime("%Y-%m-%d")
    for c in ("hora_apertura", "hora_cierre", "hora_ultima_venta"):
        h[c] = h[c].round(2)
    filas = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in h.to_dict("records")]
    req = {"fecha": args.fecha, "panaderia_id": "demo-001", "historial": filas}
    Path(args.salida).write_text(json.dumps(req, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"{args.salida}: {len(filas)} filas, {h['fecha'].nunique()} días")


if __name__ == "__main__":
    main()
