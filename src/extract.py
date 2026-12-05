"""Extract: pull daily ECB reference rates for the rand from the Frankfurter API.

Loading is incremental. The pipeline reads the newest date already in the silver
layer (the "watermark") and only asks the API for what came after it, plus a
short look-back window so late corrections are picked up. On the very first run
there is no watermark, so the full history is back-filled one year at a time.

Every response is saved untouched to the bronze layer before it is parsed, so
any run can be replayed or audited later.
"""
from __future__ import annotations

import json
import time
from datetime import date, timedelta

import pandas as pd
import requests

from src import config


def date_windows(start: date, end: date, years_per_call: int = 1) -> list[tuple[date, date]]:
    """Split [start, end] into calendar-year chunks so no single API call is too large."""
    windows, s = [], start
    while s <= end:
        e = min(date(s.year + years_per_call - 1, 12, 31), end)
        windows.append((s, e))
        s = e + timedelta(days=1)
    return windows


def plan_extract(watermark: date | None, today: date) -> tuple[date, date]:
    """Work out which dates to request on this run."""
    if watermark is None:
        return date.fromisoformat(config.BACKFILL_START), today
    return max(watermark - timedelta(days=config.LOOKBACK_DAYS), date.fromisoformat(config.BACKFILL_START)), today


def fetch(start: date, end: date, session: requests.Session | None = None, retries: int = 6) -> list[dict]:
    """Call the API with back-off on network errors and 5xx responses.

    On HTTP 429 (rate limited) the wait time the API sends in Retry-After is respected.
    """
    session = session or requests.Session()
    params = {"base": config.BASE, "quotes": ",".join(config.CURRENCIES), "providers": config.PROVIDER,
              "from": start.isoformat(), "to": end.isoformat()}
    for attempt in range(retries):
        try:
            r = session.get(config.API_URL, params=params, timeout=60,
                            headers={"User-Agent": "sa-rand-fx-pipeline (github.com/Khoro2001)"})
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            body = r.json()
            if not isinstance(body, list):
                raise ValueError(f"Unexpected response shape: {type(body).__name__}")
            return body
        except (requests.RequestException, ValueError) as exc:
            if attempt == retries - 1:
                raise
            wait = 2 ** attempt * 5
            resp = getattr(exc, "response", None)
            if resp is not None and resp.status_code == 429:
                wait = max(int(resp.headers.get("Retry-After", 0) or 0), 30 * (attempt + 1))
            print(f"  attempt {attempt + 1} failed ({exc}); retrying in {wait}s")
            time.sleep(wait)
    return []


def bronze_path(start: date, end: date):
    return config.BRONZE / f"year={start.year}" / f"fx_{start.isoformat()}_{end.isoformat()}.json"


def read_bronze(start: date, end: date, today: date) -> list[dict] | None:
    """Replay a saved response instead of calling the API again.

    Only used for windows that closed well before today: published reference rates for
    those days will not change, so the saved copy is as good as a new download.
    """
    path = bronze_path(start, end)
    if end < today - timedelta(days=config.LOOKBACK_DAYS) and path.exists():
        return json.loads(path.read_text())["records"]
    return None


def save_bronze(records: list[dict], start: date, end: date, run_id: str) -> None:
    """Keep the raw payload, partitioned by the year of the data it holds."""
    path = bronze_path(start, end)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"run_id": run_id, "requested_from": start.isoformat(), "requested_to": end.isoformat(),
               "provider": config.PROVIDER, "base": config.BASE, "records": records}
    path.write_text(json.dumps(payload, indent=0))


def to_frame(records: list[dict]) -> pd.DataFrame:
    """Turn API rows (quote per 1 ZAR) into rand per unit of foreign currency."""
    cols = ["rate_date", "currency", "zar_per_unit", "source_rate"]
    rows = [r for r in records if r.get("quote") != config.BASE]   # drop the ZAR->ZAR identity row
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows)
    out = pd.DataFrame({
        "rate_date": pd.to_datetime(df["date"]).dt.date,
        "currency": df["quote"].str.upper(),
        "source_rate": pd.to_numeric(df["rate"], errors="coerce"),
    })
    out["zar_per_unit"] = (1 / out["source_rate"]).round(6)
    return out[cols]


def extract(watermark: date | None, today: date, run_id: str) -> pd.DataFrame:
    start, end = plan_extract(watermark, today)
    frames = []
    called = False
    for s, e in date_windows(start, end):
        records = read_bronze(s, e, today)
        if records is not None:
            print(f"  {s} to {e}: replayed from bronze")
        else:
            if called:
                time.sleep(config.PAUSE_BETWEEN_CALLS_S)   # be polite to a free public API
            print(f"  {s} to {e}: requesting from API")
            records = fetch(s, e)
            save_bronze(records, s, e, run_id)
            called = True
        frames.append(to_frame(records))
    out = pd.concat(frames, ignore_index=True) if frames else to_frame([])
    # The API also returns the last rate before each requested start date; keep only what was asked for.
    return out[out["rate_date"] >= start].reset_index(drop=True)
