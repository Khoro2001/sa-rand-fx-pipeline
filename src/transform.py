"""Transform: build the gold tables in a DuckDB warehouse from the silver layer.

The SQL models in sql/ run in file-name order. Each one creates a table, and the
results are exported to data/gold/ as CSV for the dashboard and Power BI.
"""
from __future__ import annotations

import json

import duckdb
import pandas as pd

from src import config

GOLD_TABLES = ["dim_currency", "fx_daily", "fx_monthly", "fx_basket", "fx_latest"]


def build_gold(silver: pd.DataFrame) -> dict[str, pd.DataFrame]:
    config.WAREHOUSE.unlink(missing_ok=True)
    con = duckdb.connect(str(config.WAREHOUSE))
    con.register("silver_df", silver)
    con.execute("""CREATE TABLE silver AS
                   SELECT CAST(rate_date AS DATE) rate_date, currency, CAST(zar_per_unit AS DOUBLE) zar_per_unit
                   FROM silver_df""")
    for path in sorted(config.SQL.glob("*.sql")):
        con.execute(path.read_text().replace("{seeds}", config.SEEDS.as_posix()))
    tables = {t: con.execute(f"SELECT * FROM {t}").df() for t in GOLD_TABLES}
    con.close()
    return tables


def write_gold(tables: dict[str, pd.DataFrame]) -> None:
    config.GOLD.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(config.GOLD / f"{name}.csv", index=False)


def summary(tables: dict[str, pd.DataFrame], run: dict) -> dict:
    latest = tables["fx_latest"].set_index("currency")
    basket = tables["fx_basket"].copy()
    basket["rate_date"] = pd.to_datetime(basket["rate_date"])
    last = basket.iloc[-1]
    year_start = basket[basket["rate_date"] < pd.Timestamp(year=last.rate_date.year, month=1, day=1)]
    ytd = (last.basket_index / year_start.iloc[-1].basket_index - 1) * 100 if len(year_start) else None
    ranked = latest["pct_change_ytd"].sort_values()
    usd = latest.loc["USD"]
    return {
        "as_of": str(pd.Timestamp(usd.rate_date).date()),
        "usd_zar": float(usd.zar_per_unit),
        "usd_zar_change_1d_pct": float(usd.pct_change_1d),
        "usd_zar_change_ytd_pct": float(usd.pct_change_ytd),
        "usd_zar_change_1y_pct": float(usd.pct_change_1y),
        "eur_zar": float(latest.loc["EUR"].zar_per_unit),
        "gbp_zar": float(latest.loc["GBP"].zar_per_unit),
        "cny_zar": float(latest.loc["CNY"].zar_per_unit),
        "basket_index": float(last.basket_index),
        "basket_base_date": str(basket.iloc[0].rate_date.date()),
        "basket_change_ytd_pct": round(ytd, 2) if ytd is not None else None,
        "rand_strongest_against_ytd": ranked.index[0],     # rand price of this currency fell most
        "rand_weakest_against_ytd": ranked.index[-1],
        "history_start": str(pd.to_datetime(tables["fx_daily"]["rate_date"]).min().date()),
        "rows_in_silver": run["total_rows"],
        "last_run": run,
    }


def write_summary(data: dict) -> None:
    (config.GOLD / "fx_summary.json").write_text(json.dumps(data, indent=2, default=str))
