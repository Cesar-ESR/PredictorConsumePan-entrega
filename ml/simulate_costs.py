"""Simulación en pesos: ¿cuánto pierde la panadería según cómo decide cuánto hornear?

Uso:  python ml/simulate_costs.py "data/raw/french_bakery/Bakery sales.csv"

Políticas comparadas (cada día y producto, ¿cuántas piezas hornear?):
  a_ojo              lo que se vendió el mismo día de la semana pasada (como decide hoy el panadero)
  promedio_4sem      promedio del mismo día de la semana en las últimas 4 semanas (línea base)
  modelo             la predicción puntual de XGBoost
  modelo_newsvendor  predicción × factor en la proporción crítica de cada producto (NUESTRA política)

Costos por pieza (contracts/products.json):
  sobra una pieza  -> Co = costo − recuperación   (merma)
  falta una pieza  -> Cu = precio − costo          (venta perdida: margen que no entró)

Split honesto (sin "ver el futuro"):
  validación  2021-10-01 .. 2022-03-31  -> el modelo entrenado ANTES calcula los factores del rango
  prueba      2022-04-01 .. 2022-09-30  -> el modelo entrenado antes de abril predice; se simula aquí
La "demanda real" es la venta corregida por agotados (canonical.py): es una estimación.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

import canonical
import features
from backtest import PARAMS, PERCENTILES
from sources import french_bakery

ROOT = Path(__file__).resolve().parent.parent
INICIO_VAL, INICIO_PRUEBA = pd.Timestamp("2021-10-01"), pd.Timestamp("2022-04-01")


def costos():
    prods = json.loads((ROOT / "contracts" / "products.json").read_text(encoding="utf-8"))["productos"]
    c = pd.DataFrame(prods).set_index("producto_id")
    c["Cu"] = c["precio"] - c["costo"]
    c["Co"] = c["costo"] - c["recuperacion_sobrante"]
    c["proporcion_critica"] = c["Cu"] / (c["Cu"] + c["Co"])
    return c


def factor_en(cr: float, pct: dict) -> float:
    """Interpola el factor en la proporción crítica (p. ej. 0.67 entre p65 y p70)."""
    qs = np.array(PERCENTILES) / 100
    vals = np.array([pct[f"p{q:02d}"] for q in PERCENTILES])
    return float(np.interp(cr, qs, vals))


def entrenar_y_predecir(data, hasta, desde_pred, hasta_pred):
    tr = data[data["fecha"] < hasta]
    te = data[(data["fecha"] >= desde_pred) & (data["fecha"] < hasta_pred)].copy()
    m = xgb.XGBRegressor(**PARAMS).fit(tr[features.FEATURES], tr[features.TARGET])
    te["pred"] = m.predict(te[features.FEATURES]).clip(min=0)
    return te


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    args = ap.parse_args()

    c = costos()
    canon = canonical.prepare(french_bakery.load(args.csv))
    data = features.build(canon, french_bakery.PAIS).dropna(subset=["media_mismo_dia_4sem"])
    # El panadero "a ojo" ve VENTAS, no demanda corregida: lag de 7 días de piezas vendidas.
    piezas = canon.set_index(["producto_id", "fecha"])["piezas"]
    data["a_ojo_ref"] = [piezas.get((p, f - pd.Timedelta(days=7)), np.nan) for p, f in zip(data["producto_id"], data["fecha"])]
    data["a_ojo_ref2"] = [piezas.get((p, f - pd.Timedelta(days=14)), np.nan) for p, f in zip(data["producto_id"], data["fecha"])]

    # 1) Factores en validación (modelo que nunca vio validación ni prueba)
    val = entrenar_y_predecir(data, INICIO_VAL, INICIO_VAL, INICIO_PRUEBA)
    val["factor"] = val["demanda"] / val["pred"].clip(lower=1)
    factores = {p: {f"p{q:02d}": float(np.percentile(g["factor"], q)) for q in PERCENTILES}
                for p, g in val.groupby("producto_id")}

    # 2) Predicción en prueba
    t = entrenar_y_predecir(data, INICIO_PRUEBA, INICIO_PRUEBA, pd.Timestamp("2100-01-01"))
    t = t.join(c[["Cu", "Co", "proporcion_critica"]], on="producto_id")
    t["f_nv"] = [factor_en(cr, factores[p]) for p, cr in zip(t["producto_id"], t["proporcion_critica"])]

    politicas = {
        "a_ojo": t["a_ojo_ref"].fillna(t["a_ojo_ref2"]).fillna(t["media_mismo_dia_4sem"]).round(),
        "promedio_4sem": t["media_mismo_dia_4sem"].round(),
        "modelo": t["pred"].round(),
        "modelo_newsvendor": np.ceil(t["pred"] * t["f_nv"]),
    }
    D = t["demanda"]
    meses = ((t["fecha"].max() - t["fecha"].min()).days + 1) / 30.4  # meses calendario del periodo

    filas, por_prod = [], []
    for nombre, h in politicas.items():
        sobra, falta = (h - D).clip(lower=0), (D - h).clip(lower=0)
        merma, perdida = sobra * t["Co"], falta * t["Cu"]
        filas.append({
            "politica": nombre,
            "merma_mxn_mes": merma.sum() / meses,
            "venta_perdida_mxn_mes": perdida.sum() / meses,
            "costo_total_mxn_mes": (merma.sum() + perdida.sum()) / meses,
            "piezas_tiradas_mes": sobra.sum() / meses,
            "piezas_faltantes_mes": falta.sum() / meses,
            "nivel_servicio_pct": 100 * np.minimum(h, D).sum() / D.sum(),
        })
        for p, idx in t.groupby("producto_id").groups.items():
            por_prod.append({"politica": nombre, "producto": p,
                             "costo_mxn_mes": (merma[idx].sum() + perdida[idx].sum()) / meses})
    tabla = pd.DataFrame(filas).set_index("politica")
    base = tabla.loc["a_ojo", "costo_total_mxn_mes"]
    tabla["ahorro_vs_a_ojo_mxn_mes"] = base - tabla["costo_total_mxn_mes"]
    tabla["ahorro_pct"] = 100 * tabla["ahorro_vs_a_ojo_mxn_mes"] / base

    pd.set_option("display.width", 200)
    print(f"Periodo simulado: {t['fecha'].min().date()} -> {t['fecha'].max().date()} ({meses:.1f} meses)\n")
    print("== Costo mensual por política (MXN, costos de products.json) ==")
    print(tabla.round(1).to_string(), "\n")
    pp = pd.DataFrame(por_prod).pivot(index="producto", columns="politica", values="costo_mxn_mes")
    print("== Costo mensual por producto (MXN) ==")
    print(pp[list(politicas)].round(0).to_string(), "\n")
    print("Proporción crítica y factor usado:",
          {p: (round(float(c.loc[p, "proporcion_critica"]), 2), round(factor_en(c.loc[p, "proporcion_critica"], factores[p]), 2))
           for p in sorted(factores)})

    out = ROOT / "data" / "processed" / "simulacion.json"
    out.write_text(json.dumps({"periodo": [str(t["fecha"].min().date()), str(t["fecha"].max().date())],
                               "politicas": tabla.round(2).reset_index().to_dict("records"),
                               "por_producto": pp.round(2).reset_index().to_dict("records")},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nResultados ->", out)


if __name__ == "__main__":
    main()
