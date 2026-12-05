"""Data-quality checks on the silver table.

Each check returns a result with a severity:
- "error": the data is wrong. The pipeline stops and nothing is published.
- "warning": the data is usable but worth a look (for example a very large move).

Results for every run are written to data/quality/ so the dashboard can show
the pipeline's health alongside the numbers.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date

import pandas as pd

from src import config


@dataclass
class Check:
    check: str
    severity: str
    passed: bool
    failing_rows: int
    detail: str


def run_checks(silver: pd.DataFrame, previous_rows: int, today: date) -> tuple[list[Check], pd.DataFrame]:
    df = silver.copy()
    df["rate_date"] = pd.to_datetime(df["rate_date"])
    out: list[Check] = []

    def add(name, severity, failing, detail_ok, detail_bad):
        out.append(Check(name, severity, failing == 0, int(failing), detail_ok if failing == 0 else detail_bad))

    # Completeness of required fields
    nulls = int(df[["rate_date", "currency", "zar_per_unit"]].isna().any(axis=1).sum())
    add("no_missing_values", "error", nulls, "No missing dates, currencies or rates", f"{nulls} rows have missing values")

    # Validity
    bad = int((df["zar_per_unit"] <= 0).sum())
    add("rates_are_positive", "error", bad, "All rates are above zero", f"{bad} rates are zero or negative")

    unknown = sorted(set(df["currency"]) - set(config.CURRENCIES))
    add("currencies_are_known", "error", len(unknown), "Every currency is in the reference list",
        f"Unexpected currencies: {', '.join(unknown)}")

    # Uniqueness
    dupes = int(df.duplicated(["rate_date", "currency"]).sum())
    add("one_rate_per_currency_per_day", "error", dupes, "No duplicate (date, currency) rows", f"{dupes} duplicate rows")

    # No silent data loss between runs
    lost = max(previous_rows - len(df), 0)
    add("no_rows_lost", "error", lost, f"Row count grew or held ({previous_rows:,} to {len(df):,})",
        f"Silver shrank by {lost:,} rows")

    # Every trading day should have every currency
    per_day = df.groupby("rate_date")["currency"].nunique()
    partial = per_day[per_day < len(config.CURRENCIES)]
    recent_partial = partial[partial.index >= pd.Timestamp(today) - pd.Timedelta(days=365)]
    add("all_currencies_every_day", "warning", len(recent_partial),
        "Every trading day in the last year has all currencies",
        f"{len(recent_partial)} days in the last year are missing at least one currency")

    # Gaps longer than a holiday weekend
    days = pd.Series(sorted(df["rate_date"].unique()))
    gaps = days.diff().dt.days
    long_gaps = days[gaps > config.MAX_GAP_DAYS]
    add("no_unexpected_gaps", "warning", len(long_gaps), f"No gaps longer than {config.MAX_GAP_DAYS} days",
        "Gaps end on " + ", ".join(d.strftime("%Y-%m-%d") for d in long_gaps.tail(5)))

    # Freshness
    latest = df["rate_date"].max()
    age = (pd.Timestamp(today) - latest).days if pd.notna(latest) else 999
    add("data_is_fresh", "warning", int(age > config.STALE_AFTER_DAYS),
        f"Newest rate is {age} day(s) old ({latest:%Y-%m-%d})" if pd.notna(latest) else "No data",
        f"Newest rate is {age} days old" if pd.notna(latest) else "No data")

    # Unusually large daily moves (kept, but flagged for review)
    df = df.sort_values(["currency", "rate_date"])
    df["pct_change"] = df.groupby("currency")["zar_per_unit"].pct_change() * 100
    anomalies = df[df["pct_change"].abs() > config.MAX_DAILY_MOVE_PCT][["rate_date", "currency", "zar_per_unit", "pct_change"]]
    add("large_daily_moves_reviewed", "warning", len(anomalies),
        f"No daily move above {config.MAX_DAILY_MOVE_PCT:.0f}%",
        f"{len(anomalies)} daily moves above {config.MAX_DAILY_MOVE_PCT:.0f}% (listed in anomalies.csv)")
    anomalies = anomalies.assign(rate_date=anomalies["rate_date"].dt.date, pct_change=anomalies["pct_change"].round(2))
    return out, anomalies


def to_frame(checks: list[Check], run_id: str) -> pd.DataFrame:
    return pd.DataFrame([asdict(c) | {"run_id": run_id} for c in checks])


def has_errors(checks: list[Check]) -> bool:
    return any(c.severity == "error" and not c.passed for c in checks)

