"""Backtesting: ¿el modelo le gana a la línea base en días que nunca vio?

Uso:  python ml/backtest.py "data/raw/french_bakery/Bakery sales.csv" [--corte 2022-04-01]

- Entrena XGBoost con todo lo anterior a --corte y predice lo posterior (split temporal,
  nunca aleatorio: mezclar fechas dejaría al modelo "ver el futuro").
- Línea base: promedio del mismo día de la semana en las últimas 4 semanas.
- Guarda los percentiles del factor (real / predicho) de cada producto en
  data/processed/factores.json: con ellos se arma el rango del contrato.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

import canonical
import features
from sources import french_bakery

PARAMS = dict(n_estimators=600, learning_rate=0.03, max_depth=5, subsample=0.8,
              colsample_bytree=0.8, min_child_weight=3, enable_categorical=True,
              tree_method="hist", random_state=42)
PERCENTILES = list(range(5, 100, 5))
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"


def metricas(real, pred):
    err = np.abs(real - pred)
    return pd.Series({"MAE": err.mean(), "WAPE": err.sum() / np.abs(real).sum()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--corte", default="2022-04-01")
    args = ap.parse_args()

    df = features.build(canonical.prepare(french_bakery.load(args.csv)), french_bakery.PAIS)
    df = df.dropna(subset=["media_mismo_dia_4sem"])  # primeras semanas sin historia
    corte = pd.Timestamp(args.corte)
    train, test = df[df["fecha"] < corte], df[df["fecha"] >= corte].copy()
    print(f"Entrenamiento: {train.fecha.min().date()} -> {train.fecha.max().date()} ({len(train)} filas)")
    print(f"Prueba:        {test.fecha.min().date()} -> {test.fecha.max().date()} ({len(test)} filas)\n")

    model = xgb.XGBRegressor(**PARAMS)
    model.fit(train[features.FEATURES], train[features.TARGET])
    test["pred_modelo"] = model.predict(test[features.FEATURES]).clip(min=0)
    test["pred_base"] = test["media_mismo_dia_4sem"]

    filas = []
    for prod, g in test.groupby("producto_id"):
        m, b = metricas(g["demanda"], g["pred_modelo"]), metricas(g["demanda"], g["pred_base"])
        filas.append({"producto": prod, "demanda_media": g["demanda"].mean(),
                      "MAE_base": b.MAE, "MAE_modelo": m.MAE,
                      "mejora_%": 100 * (1 - m.MAE / b.MAE),
                      "WAPE_base": b.WAPE, "WAPE_modelo": m.WAPE})
    tabla = pd.DataFrame(filas).set_index("producto")
    tot_m, tot_b = metricas(test["demanda"], test["pred_modelo"]), metricas(test["demanda"], test["pred_base"])
    tabla.loc["TOTAL"] = [test["demanda"].mean(), tot_b.MAE, tot_m.MAE,
                          100 * (1 - tot_m.MAE / tot_b.MAE), tot_b.WAPE, tot_m.WAPE]
    print("== Error en días no vistos (MAE en piezas, WAPE en %) ==")
    fmt = tabla.copy()
    for c in ("WAPE_base", "WAPE_modelo"):
        fmt[c] = (100 * fmt[c]).round(1)
    print(fmt.round(1).to_string(), "\n")

    imp = pd.Series(model.get_booster().get_score(importance_type="gain")).sort_values(ascending=False)
    print("== Qué features pesan más (ganancia) ==")
    print((100 * imp / imp.sum()).round(1).head(10).to_string(), "\n")

    # Factor = real / predicho. Es relativo: en temporada alta el rango crece con la
    # predicción y en temporada baja se encoge (con residuos en piezas no pasaba).
    test["factor"] = test["demanda"] / test["pred_modelo"].clip(lower=1)
    factores = {prod: {f"p{q:02d}": round(float(np.percentile(g["factor"], q)), 3) for q in PERCENTILES}
                for prod, g in test.groupby("producto_id")}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "factores.json").write_text(json.dumps(factores, indent=2), encoding="utf-8")
    test.to_csv(OUT_DIR / "backtest_predicciones.csv", index=False)
    print(f"Factores por percentil -> {OUT_DIR / 'factores.json'}")
    print("Rango p10–p90 como factor de la predicción:",
          {p: (f["p10"], f["p90"]) for p, f in factores.items()})

    # Comparación de ancho del rango p10–p90 en un mes flojo vs. un mes pico.
    test["mes"] = test["fecha"].dt.month
    test["residuo"] = test["demanda"] - test["pred_modelo"]
    abs_pct = test.groupby("producto_id")["residuo"].quantile([0.1, 0.9]).unstack()
    rel = pd.DataFrame(factores).T[["p10", "p90"]]
    print("\n== Ancho medio del rango p10–p90 (piezas): absoluto vs relativo ==")
    for mes in (9, 8):
        g = test[test["mes"] == mes]
        ancho_abs = (abs_pct[0.9] - abs_pct[0.1]).reindex(g["producto_id"]).to_numpy()
        ancho_rel = (g["pred_modelo"] * (rel["p90"] - rel["p10"]).reindex(g["producto_id"]).to_numpy())
        print(f"mes {mes}: absoluto {ancho_abs.mean():.1f} | relativo {ancho_rel.mean():.1f}")


if __name__ == "__main__":
    main()
