"""Load: merge newly extracted rates into the silver table.

The merge is idempotent. Re-running the same batch never creates duplicates:
rows are matched on (rate_date, currency), new rows are inserted, changed rates
are updated, and unchanged rows are left alone. The counts are returned for the
run log.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import duckdb
import pandas as pd

from src import config

COLUMNS = ["rate_date", "currency", "zar_per_unit", "source_rate", "loaded_at_utc", "run_id"]


@dataclass
class LoadResult:
    inserted: int
    updated: int
    unchanged: int
    total_rows: int


def read_silver() -> pd.DataFrame:
    if not config.SILVER_FILE.exists():
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(config.SILVER_FILE)
    df["rate_date"] = pd.to_datetime(df["rate_date"]).dt.date
    return df


def watermark(silver: pd.DataFrame) -> date | None:
    return None if silver.empty else max(silver["rate_date"])


def merge(silver: pd.DataFrame, batch: pd.DataFrame, run_id: str, loaded_at: str) -> tuple[pd.DataFrame, LoadResult]:
    con = duckdb.connect()
    batch = batch.drop_duplicates(["rate_date", "currency"], keep="last").assign(loaded_at_utc=loaded_at, run_id=run_id)
    con.register("silver_df", silver[COLUMNS] if not silver.empty else pd.DataFrame(columns=COLUMNS))
    con.register("batch_df", batch[COLUMNS] if not batch.empty else pd.DataFrame(columns=COLUMNS))
    con.execute("""
        CREATE TABLE silver AS SELECT CAST(rate_date AS DATE) rate_date, currency, CAST(zar_per_unit AS DOUBLE) zar_per_unit,
               CAST(source_rate AS DOUBLE) source_rate, CAST(loaded_at_utc AS VARCHAR) loaded_at_utc, CAST(run_id AS VARCHAR) run_id
        FROM silver_df""")
    con.execute("""
        CREATE TABLE batch AS SELECT CAST(rate_date AS DATE) rate_date, currency, CAST(zar_per_unit AS DOUBLE) zar_per_unit,
               CAST(source_rate AS DOUBLE) source_rate, CAST(loaded_at_utc AS VARCHAR) loaded_at_utc, CAST(run_id AS VARCHAR) run_id
        FROM batch_df""")
    inserted = con.execute("""SELECT count(*) FROM batch b ANTI JOIN silver s USING (rate_date, currency)""").fetchone()[0]
    updated = con.execute("""SELECT count(*) FROM batch b JOIN silver s USING (rate_date, currency)
                             WHERE abs(b.source_rate - s.source_rate) > 1e-12""").fetchone()[0]
    unchanged = len(batch) - inserted - updated
    merged = con.execute("""
        SELECT * FROM silver s ANTI JOIN batch b USING (rate_date, currency)
        UNION ALL
        -- keep the original load stamp for rows whose value did not change
        SELECT b.rate_date, b.currency, b.zar_per_unit, b.source_rate,
               CASE WHEN s.source_rate IS NOT NULL AND abs(b.source_rate - s.source_rate) <= 1e-12 THEN s.loaded_at_utc ELSE b.loaded_at_utc END,
               CASE WHEN s.source_rate IS NOT NULL AND abs(b.source_rate - s.source_rate) <= 1e-12 THEN s.run_id ELSE b.run_id END
        FROM batch b LEFT JOIN silver s USING (rate_date, currency)
        ORDER BY rate_date, currency""").df()
    merged["rate_date"] = pd.to_datetime(merged["rate_date"]).dt.date
    return merged, LoadResult(int(inserted), int(updated), int(unchanged), len(merged))


def write_silver(df: pd.DataFrame) -> None:
    config.SILVER.mkdir(parents=True, exist_ok=True)
    df[COLUMNS].to_csv(config.SILVER_FILE, index=False)
