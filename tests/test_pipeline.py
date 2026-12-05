"""Pipeline tests. They replace the API with generated data, so they run offline in seconds."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pandas as pd
import pytest

from src import config, extract, load, pipeline, quality

BASE_RATES = {"USD": 0.055, "EUR": 0.05, "GBP": 0.043, "CNY": 0.39, "JPY": 8.2,
              "INR": 4.6, "BRL": 0.3, "AUD": 0.085, "CHF": 0.048}


def fake_api(start: date, end: date, *_, bump: float = 1.0, **__) -> list[dict]:
    """Business-day rates (quote per 1 ZAR) with a gentle trend, like the real API."""
    rows, d = [], start
    while d <= end:
        if d.weekday() < 5:
            t = (d - date(2010, 1, 1)).days
            rows.append({"date": d.isoformat(), "base": "ZAR", "quote": "ZAR", "rate": 1.0})
            for cur, r in BASE_RATES.items():
                rows.append({"date": d.isoformat(), "base": "ZAR", "quote": cur,
                             "rate": r * bump * (1 + 0.05 * math.sin(t / 90)) * (1 - t / 40000)})
        d += timedelta(days=1)
    return rows


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point every output folder at a temporary directory."""
    for name in ("DATA", "BRONZE", "SILVER", "GOLD", "QUALITY", "LOGS"):
        monkeypatch.setattr(config, name, tmp_path / name.lower())
    monkeypatch.setattr(config, "SILVER_FILE", tmp_path / "silver" / "fx_rates.csv")
    monkeypatch.setattr(config, "WAREHOUSE", tmp_path / "warehouse.duckdb")
    monkeypatch.setattr(config, "BACKFILL_START", "2023-01-01")
    monkeypatch.setattr(config, "PAUSE_BETWEEN_CALLS_S", 0)
    monkeypatch.setattr(pipeline, "RUN_LOG", tmp_path / "logs" / "pipeline_runs.csv")
    monkeypatch.setattr(extract, "fetch", fake_api)
    return tmp_path


def test_year_windows_cover_range_without_overlap():
    w = extract.date_windows(date(2023, 6, 1), date(2025, 2, 3))
    assert w[0] == (date(2023, 6, 1), date(2023, 12, 31))
    assert w[-1] == (date(2025, 1, 1), date(2025, 2, 3))
    assert all(b[0] == a[1] + timedelta(days=1) for a, b in zip(w, w[1:]))


def test_incremental_plan_uses_watermark_and_lookback():
    assert extract.plan_extract(None, date(2026, 12, 5))[0] == date.fromisoformat(config.BACKFILL_START)
    assert extract.plan_extract(date(2026, 12, 4), date(2026, 12, 5)) == (date(2026, 11, 27), date(2026, 12, 5))


def test_rates_are_inverted_to_rand_per_unit():
    df = extract.to_frame([{"date": "2026-12-04", "base": "ZAR", "quote": "USD", "rate": 0.05},
                           {"date": "2026-12-04", "base": "ZAR", "quote": "ZAR", "rate": 1.0}])
    assert len(df) == 1 and df.zar_per_unit.iloc[0] == pytest.approx(20.0)


def test_merge_is_idempotent_and_counts_updates():
    batch = extract.to_frame(fake_api(date(2026, 11, 2), date(2026, 11, 6)))
    first, r1 = load.merge(load.read_silver().iloc[0:0], batch, "r1", "t1")
    again, r2 = load.merge(first, batch, "r2", "t2")
    assert (r1.inserted, r2.inserted, r2.updated, r2.unchanged) == (45, 0, 0, 45)
    assert len(again) == 45 and set(again.run_id) == {"r1"}          # unchanged rows keep their original load stamp
    revised = batch.copy()
    revised.loc[0, "source_rate"] *= 1.001
    _, r3 = load.merge(again, revised, "r3", "t3")
    assert (r3.inserted, r3.updated) == (0, 1)


def test_quality_checks_catch_bad_data():
    good = extract.to_frame(fake_api(date(2026, 11, 2), date(2026, 11, 27)))
    checks, _ = quality.run_checks(good, previous_rows=0, today=date(2026, 11, 28))
    assert not quality.has_errors(checks)

    bad = pd.concat([good, good.head(1)])                               # duplicate row
    bad.loc[bad.index[1], "zar_per_unit"] = -1                          # negative rate
    checks, _ = quality.run_checks(bad, previous_rows=10_000, today=date(2026, 11, 28))
    failed = {c.check for c in checks if not c.passed}
    assert {"rates_are_positive", "one_rate_per_currency_per_day", "no_rows_lost"} <= failed


def test_large_moves_are_flagged_not_dropped():
    df = extract.to_frame(fake_api(date(2026, 11, 2), date(2026, 11, 13)))
    i = df[(df.currency == "USD")].index[5]
    df.loc[i, "zar_per_unit"] *= 1.10
    checks, anomalies = quality.run_checks(df, previous_rows=0, today=date(2026, 11, 14))
    assert "USD" in set(anomalies.currency)
    assert not quality.has_errors(checks)


def test_full_run_then_incremental_run(sandbox):
    assert pipeline.main(today=date(2026, 12, 4)) == 0
    silver = pd.read_csv(config.SILVER_FILE)
    first_rows = len(silver)
    assert silver.duplicated(["rate_date", "currency"]).sum() == 0

    assert pipeline.main(today=date(2026, 12, 7)) == 0                 # Monday: only new days are inserted
    runs = pd.read_csv(sandbox / "logs" / "pipeline_runs.csv")
    assert list(runs.status) == ["success", "success"]
    assert runs.iloc[1].rows_inserted == 9                              # one new trading day x 9 currencies
    assert runs.iloc[1].total_rows == first_rows + 9

    daily = pd.read_csv(config.GOLD / "fx_daily.csv")
    usd = daily[daily.currency == "USD"]
    assert usd.ma_200.notna().all() and usd.volatility_30d_pct.iloc[40] > 0
    basket = pd.read_csv(config.GOLD / "fx_basket.csv")
    assert basket.basket_index.iloc[0] == pytest.approx(100)
    latest = pd.read_csv(config.GOLD / "fx_latest.csv")
    assert set(latest.currency) == set(config.CURRENCIES)
    assert (config.GOLD / "fx_summary.json").exists()


def test_failed_quality_check_blocks_publishing(sandbox, monkeypatch):
    monkeypatch.setattr(extract, "fetch", lambda s, e, *a, **k: [
        {"date": "2026-12-01", "base": "ZAR", "quote": "XXX", "rate": 1.0}])
    assert pipeline.main(today=date(2026, 12, 4)) == 1
    assert not config.SILVER_FILE.exists()
    runs = pd.read_csv(sandbox / "logs" / "pipeline_runs.csv")
    assert runs.iloc[-1].status == "failed"


def test_closed_windows_are_replayed_from_bronze(sandbox, monkeypatch):
    calls = []
    def counting_api(s, e, *a, **k):
        calls.append((s, e))
        return fake_api(s, e)
    monkeypatch.setattr(extract, "fetch", counting_api)
    extract.extract(None, date(2026, 12, 4), "r1")
    assert len(calls) == 4                                              # 2023, 2024, 2025, 2026
    calls.clear()
    extract.extract(None, date(2026, 12, 4), "r2")                      # e.g. a retry after a failed run
    assert calls == [(date(2026, 1, 1), date(2026, 12, 4))]            # only the open year is downloaded again


def test_rate_limit_waits_then_retries(monkeypatch):
    class Resp:
        def __init__(self, code): self.status_code, self.headers = code, {"Retry-After": "1"}
        def raise_for_status(self): pass
        def json(self): return [{"date": "2026-12-04", "base": "ZAR", "quote": "USD", "rate": 0.058}]
    replies = iter([Resp(429), Resp(200)])
    class Session:
        def get(self, *a, **k): return next(replies)
    waits = []
    monkeypatch.setattr(extract.time, "sleep", waits.append)
    assert len(extract.fetch(date(2026, 12, 4), date(2026, 12, 4), session=Session())) == 1
    assert waits == [30]
