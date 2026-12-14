"""Adaptador: "French bakery daily sales" (Kaggle) -> formato canónico (ml/canonical.py).

Cada producto francés se mapea a su equivalente mexicano para la demo. El mapeo vive
SOLO aquí: el resto del pipeline no sabe que los datos vienen de Francia.
"""
import pandas as pd

PANADERIA_ID = "fr-kaggle-001"
PAIS = "FR"

# artículo francés -> producto_id de contracts/products.json
MAPEO = {
    "TRADITIONAL BAGUETTE": "bolillo",
    "CROISSANT": "cuernito",
    "PAIN AU CHOCOLAT": "concha",
    "TARTELETTE": "dona",
    "COOKIE": "polvoron",
}


def _horas(s: pd.Series) -> pd.Series:
    t = pd.to_datetime(s, format="%H:%M")
    return t.dt.hour + t.dt.minute / 60


def load(path: str) -> pd.DataFrame:
    raw = pd.read_csv(path, index_col=0)
    raw.columns = [c.lower() for c in raw.columns]
    raw["fecha"] = pd.to_datetime(raw["date"])
    raw["hora"] = _horas(raw["time"])

    # Horario real de cada día = primera y última venta de CUALQUIER producto.
    dias = raw.groupby("fecha")["hora"].agg(hora_apertura="min", hora_cierre="max").reset_index()

    ventas = raw[(raw["quantity"] > 0) & raw["article"].isin(MAPEO)].copy()
    ventas["producto_id"] = ventas["article"].map(MAPEO)
    por_prod = (ventas.groupby(["fecha", "producto_id"])
                      .agg(piezas=("quantity", "sum"),
                           tickets=("ticket_number", "nunique"),
                           hora_ultima_venta=("hora", "max"))
                      .reset_index())

    # Rejilla completa: cada día abierto x cada producto (si no se vendió, piezas = 0).
    grid = dias.merge(pd.DataFrame({"producto_id": sorted(set(MAPEO.values()))}), how="cross")
    df = grid.merge(por_prod, on=["fecha", "producto_id"], how="left")
    df["piezas"] = df["piezas"].fillna(0.0)
    df["tickets"] = df["tickets"].fillna(0.0)
    df["panaderia_id"] = PANADERIA_ID
    return df
