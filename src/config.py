"""Settings shared by every pipeline step."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BRONZE = DATA / "bronze"          # raw API responses, exactly as received
SILVER = DATA / "silver"          # cleaned, de-duplicated rates (source of truth)
GOLD = DATA / "gold"              # analysis tables for the dashboard and Power BI
QUALITY = DATA / "quality"        # data-quality results
LOGS = DATA / "logs"              # one row per pipeline run
SQL = ROOT / "sql"
SEEDS = ROOT / "seeds"
WAREHOUSE = DATA / "warehouse.duckdb"   # rebuilt on every run, not committed

API_URL = "https://api.frankfurter.dev/v2/rates"
PROVIDER = "ECB"                  # European Central Bank reference rates (official, published once a day)
BASE = "ZAR"

CURRENCIES = pd.read_csv(SEEDS / "currencies.csv")["currency"].tolist()

BACKFILL_START = "2010-01-01"     # first run loads full history from here
PAUSE_BETWEEN_CALLS_S = 3          # pause between API calls during a back-fill
LOOKBACK_DAYS = 7                 # each run re-reads the last week to pick up any revisions
SILVER_FILE = SILVER / "fx_rates.csv"

# Data-quality thresholds
MAX_DAILY_MOVE_PCT = 5.0          # moves larger than this are flagged for review
MAX_GAP_DAYS = 6                  # longest normal gap (Easter: Thursday -> Tuesday is 5 days)
STALE_AFTER_DAYS = 6              # warn if the newest rate is older than this
