"""Entrenamiento que corre DENTRO de un training job de SageMaker.

SageMaker monta los datos en SM_CHANNEL_TRAIN y todo lo que se guarde en SM_MODEL_DIR
termina en S3 como model.tar.gz. Pasos:

1. Backtesting (entrena antes de --corte, evalúa después) -> métricas y factores.
2. Reentrena con TODOS los datos -> modelo final.
3. Guarda modelo + factores + metadatos: todo lo que la inferencia necesita.

También corre en local para probarlo:
    python ml/train.py --train data/processed/sm --model-dir data/processed/modelo
"""
import argparse
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

import canonical
import features
from backtest import PARAMS, PERCENTILES, metricas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default=os.environ.get("SM_CHANNEL_TRAIN", "data/processed/sm"))
    ap.add_argument("--model-dir", default=os.environ.get("SM_MODEL_DIR", "data/processed/modelo"))
    ap.add_argument("--corte", default="2022-04-01")
    ap.add_argument("--pais", default="FR")
    args, _ = ap.parse_known_args()  # SageMaker puede pasar argumentos extra

    df = pd.read_csv(Path(args.train) / "ventas.csv", parse_dates=["fecha"])
    productos = sorted(df["producto_id"].unique())
    # Festivos desde el inicio de los datos hasta 2 años después de hoy: viajan con el modelo.
    fest = features.festivos(args.pais, df["fecha"].dt.year.min(), max(df["fecha"].dt.year.max(), datetime.now().year) + 2)
    data = features.build(canonical.prepare(df), args.pais, productos, fest)
    data = data.dropna(subset=["media_mismo_dia_4sem"])

    # 1) Backtesting
    corte = pd.Timestamp(args.corte)
    train, test = data[data["fecha"] < corte], data[data["fecha"] >= corte].copy()
    bt = xgb.XGBRegressor(**PARAMS).fit(train[features.FEATURES], train[features.TARGET])
    test["pred"] = bt.predict(test[features.FEATURES]).clip(min=0)
    m = metricas(test["demanda"], test["pred"])
    b = metricas(test["demanda"], test["media_mismo_dia_4sem"])
    mejora = 100 * (1 - m.MAE / b.MAE)
    # Formato "clave=valor;" para que SageMaker las capture como métricas del job.
    print(f"METRICAS MAE_modelo={m.MAE:.3f}; MAE_base={b.MAE:.3f}; mejora_pct={mejora:.2f}; WAPE_modelo={m.WAPE:.4f};")

    test["factor"] = test["demanda"] / test["pred"].clip(lower=1)
    factores = {p: {f"p{q:02d}": round(float(np.percentile(g["factor"], q)), 3) for q in PERCENTILES}
                for p, g in test.groupby("producto_id")}

    # 2) Modelo final con todos los datos
    final = xgb.XGBRegressor(**PARAMS).fit(data[features.FEATURES], data[features.TARGET])

    # 3) Artefactos
    out = Path(args.model_dir)
    out.mkdir(parents=True, exist_ok=True)
    final.save_model(out / "xgboost-model.json")
    (out / "factores.json").write_text(json.dumps(factores, indent=2), encoding="utf-8")
    meta = {
        "entrenado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "xgboost": xgb.__version__,
        "pais": args.pais,
        "productos": productos,
        "features": features.FEATURES,
        "festivos": fest,
        "modelo_version": os.environ.get("TRAINING_JOB_NAME", "local"),
        "datos": {"desde": str(data["fecha"].min().date()), "hasta": str(data["fecha"].max().date()), "filas": len(data)},
        "backtest": {"corte": args.corte, "MAE_modelo": round(m.MAE, 3), "MAE_base": round(b.MAE, 3),
                     "mejora_pct": round(mejora, 2), "WAPE_modelo": round(m.WAPE, 4)},
    }
    (out / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # El código de inferencia viaja DENTRO de model.tar.gz (carpeta code/): el endpoint
    # usa exactamente el mismo features.py con el que se entrenó.
    code = out / "code"
    code.mkdir(exist_ok=True)
    for f in ("inference.py", "features.py", "canonical.py"):
        shutil.copy(Path(__file__).resolve().parent / f, code / f)
    print("Artefactos:", sorted(p.name for p in out.iterdir()))


if __name__ == "__main__":
    main()
