"""Features para el modelo, a partir del formato canónico (ml/canonical.py).

Regla anti-fuga de datos: la fila del día t solo usa información disponible a las
3 a. m. de ese día, o sea, ventas hasta t-1. Los rezagos (lags) se calculan sobre
días CALENDARIO: si ayer estuvo cerrado, el lag de 1 día queda vacío (NaN) y
XGBoost sabe manejar vacíos.
"""
import numpy as np
import pandas as pd

FEATURES = [
    "producto", "dia_semana", "mes", "dia_mes", "quincena", "festivo", "dias_a_festivo",
    "lag_1", "lag_7", "lag_14", "media_mismo_dia_4sem", "media_7d", "media_28d",
    "agotado_ayer", "agotados_7d",
]
TARGET = "demanda"


def festivos(pais: str, desde: int, hasta: int) -> list[str]:
    """Fechas festivas del país. Se calculan al ENTRENAR y se guardan con el modelo,
    para que la inferencia no dependa de la librería `holidays`."""
    import holidays
    return sorted(str(d) for d in holidays.country_holidays(pais, years=range(desde, hasta + 1)))


def _calendar(fechas: pd.Series, pais: str, fest_lista: list[str] | None) -> pd.DataFrame:
    if fest_lista is None:
        fest_lista = festivos(pais, fechas.dt.year.min(), fechas.dt.year.max() + 1)
    fest = np.sort(pd.to_datetime(fest_lista).values)
    idx = np.searchsorted(fest, fechas.values)  # próximo festivo >= fecha
    proximo = pd.to_datetime(fest[np.minimum(idx, len(fest) - 1)])
    return pd.DataFrame({
        "dia_semana": fechas.dt.dayofweek,                     # 0 = lunes
        "mes": fechas.dt.month,
        "dia_mes": fechas.dt.day,
        # quincena en México: días de pago 15 y último del mes (+ el día siguiente)
        "quincena": fechas.dt.day.isin([1, 2, 15, 16]) | fechas.dt.is_month_end,
        "festivo": fechas.isin(fest),
        "dias_a_festivo": (proximo - fechas).dt.days.clip(upper=30),
    }, index=fechas.index)


def build(df: pd.DataFrame, pais: str, productos: list[str] | None = None,
          fest_lista: list[str] | None = None, objetivo: pd.Timestamp | None = None) -> pd.DataFrame:
    """Devuelve una fila por (producto, día abierto) con FEATURES + TARGET.

    - Entrenamiento: `objetivo=None` -> filas de los días con venta registrada.
    - Inferencia: `objetivo=fecha` -> además, una fila para ese día (aún sin ventas)
      con sus features calculadas solo con el historial anterior.
    """
    partes = []
    for (pan, prod), g in df.groupby(["panaderia_id", "producto_id"]):
        # Serie en días calendario (los días cerrados quedan NaN).
        s = g.set_index("fecha")[["demanda", "agotado"]]
        fin = max(s.index.max(), objetivo) if objetivo is not None else s.index.max()
        s = s.reindex(pd.date_range(s.index.min(), fin, freq="D"))
        d = s["demanda"]
        ag = s["agotado"].astype(float)
        f = pd.DataFrame(index=s.index)
        f["lag_1"] = d.shift(1)
        f["lag_7"] = d.shift(7)
        f["lag_14"] = d.shift(14)
        f["media_mismo_dia_4sem"] = pd.concat([d.shift(k) for k in (7, 14, 21, 28)], axis=1).mean(axis=1)
        f["media_7d"] = d.shift(1).rolling(7, min_periods=3).mean()
        f["media_28d"] = d.shift(1).rolling(28, min_periods=10).mean()
        f["agotado_ayer"] = ag.shift(1)
        f["agotados_7d"] = ag.shift(1).rolling(7, min_periods=1).sum()
        f[TARGET] = d
        f["piezas"] = g.set_index("fecha")["piezas"].reindex(s.index)
        f["agotado"] = s["agotado"]
        f["panaderia_id"] = pan
        f["producto_id"] = prod
        conservar = d.notna() if objetivo is None else (d.notna() | (s.index == objetivo))
        partes.append(f[conservar].rename_axis("fecha").reset_index())  # días abiertos (+ objetivo)
    out = pd.concat(partes, ignore_index=True)
    out = pd.concat([out, _calendar(out["fecha"], pais, fest_lista)], axis=1)
    # Categorías FIJAS: el modelo ve cada producto como un código numérico; si en
    # producción llegan menos productos, los códigos deben seguir siendo los mismos.
    out["producto"] = pd.Categorical(out["producto_id"], categories=productos or sorted(out["producto_id"].unique()))
    out["quincena"] = out["quincena"].astype(int)
    out["festivo"] = out["festivo"].astype(int)
    return out
