"""Exploración rápida del dataset "French bakery daily sales" (Kaggle).

Uso:  python ml/explore_french_bakery.py "data/raw/french_bakery/Bakery sales.csv"

Responde: ¿qué productos hay?, ¿cuántos días?, ¿hay huecos?, ¿cómo es la semana?,
¿a qué hora se vende la última pieza de cada producto? (pista de agotados).
"""
import sys

import pandas as pd

pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 20)

path = sys.argv[1]
df = pd.read_csv(path, index_col=0)
df.columns = [c.lower() for c in df.columns]
df["date"] = pd.to_datetime(df["date"])
df["unit_price"] = df["unit_price"].str.replace("€", "").str.replace(",", ".").str.strip().astype(float)
df["hour"] = pd.to_datetime(df["time"], format="%H:%M").dt.hour + pd.to_datetime(df["time"], format="%H:%M").dt.minute / 60

print("== Filas, rango de fechas ==")
print(len(df), df["date"].min().date(), "->", df["date"].max().date())
print("Cantidades <= 0 (devoluciones/errores):", (df["quantity"] <= 0).sum())

days = pd.date_range(df["date"].min(), df["date"].max())
open_days = df["date"].dt.normalize().unique()
print("\n== Días ==")
print("Días calendario:", len(days), "| días con ventas:", len(open_days))
closed = days.difference(open_days)
print("Días sin ventas por día de semana:", pd.Series(closed.day_name()).value_counts().to_dict())

print("\n== Top 15 productos por piezas totales ==")
pos = df[df["quantity"] > 0]
top = (pos.groupby("article")
          .agg(piezas=("quantity", "sum"),
               dias_con_venta=("date", "nunique"),
               precio_mediano=("unit_price", "median"))
          .sort_values("piezas", ascending=False))
top["piezas_por_dia"] = (top["piezas"] / top["dias_con_venta"]).round(1)
print(top.head(15))
print("Productos distintos:", len(top))

daily = (pos.groupby(["date", "article"])["quantity"].sum().reset_index())
print("\n== Venta promedio por día de semana (top 6 productos) ==")
daily["dow"] = daily["date"].dt.day_name()
order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
piv = daily[daily["article"].isin(top.index[:6])].pivot_table(index="dow", columns="article", values="quantity", aggfunc="mean")
print(piv.reindex(order).round(1))

print("\n== Hora de cierre (última venta del día, cualquier producto) ==")
close = pos.groupby("date")["hour"].max()
print(close.describe().round(2))

print("\n== Hora de la ÚLTIMA venta de cada producto vs. cierre (pista de agotados) ==")
last = pos.groupby(["date", "article"])["hour"].max().rename("ultima").reset_index()
last = last.merge(close.rename("cierre"), left_on="date", right_index=True)
last["antes_cierre_h"] = last["cierre"] - last["ultima"]
for art in top.index[:8]:
    s = last.loc[last["article"] == art, "antes_cierre_h"]
    print(f"{art:<22} mediana {s.median():.1f} h antes del cierre | "
          f"% días que la última venta fue >2 h antes del cierre: {(s > 2).mean():.0%}")

print("\n== Serie mensual (piezas totales) ==")
print(pos.groupby(pos["date"].dt.to_period("M"))["quantity"].sum().to_string())
