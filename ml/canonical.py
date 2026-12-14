"""Formato canónico de ventas diarias + detección y corrección de agotados.

Todo lo que viene después (features, modelo, backtesting) solo conoce ESTE formato.
Cada fuente de datos (Kaggle, notas de una panadería, un punto de venta) tiene su
propio adaptador en ml/sources/ que la convierte a estas columnas. Así, agregar una
panadería real es escribir un adaptador nuevo, no cambiar el modelo.

Una fila = una panadería, un día ABIERTO, un producto.
"""
import numpy as np
import pandas as pd

REQUIRED = {
    "panaderia_id": "str",
    "fecha": "datetime64[ns]",
    "producto_id": "str",          # debe existir en contracts/products.json
    "piezas": "float",             # piezas vendidas ese día (0 si no se vendió ninguna)
}
OPTIONAL = {
    "hora_apertura": "float",      # horas decimales, p. ej. 7.5 = 7:30
    "hora_cierre": "float",
    "hora_ultima_venta": "float",  # NaN si no hubo ventas del producto
    "tickets": "float",            # nº de ventas distintas que incluyeron el producto
    "agotado": "boolean",          # si la fuente lo reporta directo ("se acabó a las 11")
}

# Si en el tiempo que faltaba para cerrar lo normal habría sido vender algo
# (probabilidad de "cero ventas por puro azar" < 5 %), concluimos que se agotó.
P_AZAR = 0.05
MIN_HUECO_H = 1.0        # huecos menores a 1 h nunca cuentan (en la tarde se vende más lento)
FACTOR_MAX = 1.5         # la corrección nunca infla la venta más de 50 %


def validate(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Faltan columnas obligatorias: {missing}")
    df = df.copy()
    for c in OPTIONAL:
        if c not in df.columns:
            df[c] = np.nan
    if df.duplicated(["panaderia_id", "fecha", "producto_id"]).any():
        raise ValueError("Hay filas duplicadas (panaderia_id, fecha, producto_id)")
    if (df["piezas"] < 0).any():
        raise ValueError("Hay piezas negativas")
    return df.sort_values(["panaderia_id", "producto_id", "fecha"]).reset_index(drop=True)


def infer_stockouts(df: pd.DataFrame) -> pd.DataFrame:
    """Marca `agotado` cuando la fuente no lo trae, usando la hora de la última venta.

    Modelo mental (proceso de Poisson): si el producto se vendió `tickets` veces entre
    la apertura y su última venta, su ritmo es λ = tickets / horas. La probabilidad de
    pasar `hueco` horas sin ninguna venta por azar es exp(-λ·hueco). Si es muy baja,
    lo más probable es que ya no hubiera pan.
    """
    df = df.copy()
    horas_vendiendo = (df["hora_ultima_venta"] - df["hora_apertura"]).clip(lower=0.25)
    ritmo = df["tickets"] / horas_vendiendo
    hueco = df["hora_cierre"] - df["hora_ultima_venta"]
    p_azar = np.exp(-ritmo * hueco)
    inferido = (hueco > MIN_HUECO_H) & (p_azar < P_AZAR)
    df["agotado"] = df["agotado"].astype("boolean").fillna(inferido.fillna(False)).astype(bool)
    return df


def correct_demand(df: pd.DataFrame) -> pd.DataFrame:
    """`demanda` = lo que se habría vendido si no se agota (estimación sencilla).

    Supone ritmo de venta parejo durante el día: si se agotó a la mitad del horario,
    la demanda ~ 2x lo vendido, pero con tope FACTOR_MAX para no exagerar.
    En días sin agotado, demanda = piezas.
    """
    df = df.copy()
    horario = df["hora_cierre"] - df["hora_apertura"]
    vendio = (df["hora_ultima_venta"] - df["hora_apertura"]).clip(lower=0.25)
    factor = (horario / vendio).clip(lower=1, upper=FACTOR_MAX).fillna(1)
    df["demanda"] = np.where(df["agotado"], df["piezas"] * factor, df["piezas"])
    return df


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    return correct_demand(infer_stockouts(validate(df)))
