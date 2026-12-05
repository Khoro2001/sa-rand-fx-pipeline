"""Run the whole pipeline: extract -> bronze -> load (silver) -> quality checks -> gold.

If any error-level quality check fails, the run stops before anything is written
to silver or gold, the failure is logged, and the process exits with code 1 so
GitHub Actions marks the run as failed and nothing bad is published.
"""
from __future__ import annotations

import sys
import uuid
from datetime import datetime, timezone

import pandas as pd

from src import config, extract, load, quality, transform

RUN_LOG = config.LOGS / "pipeline_runs.csv"


def log_run(row: dict) -> None:
    config.LOGS.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame([row])
    df.to_csv(RUN_LOG, mode="a", header=not RUN_LOG.exists(), index=False)


def main(today=None) -> int:
    started = datetime.now(timezone.utc)
    today = today or started.date()
    run_id = started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    run = {"run_id": run_id, "started_at_utc": started.isoformat(timespec="seconds"), "status": "running"}
    print(f"Run {run_id}")

    try:
        silver = load.read_silver()
        mark = load.watermark(silver)
        print(f"1. Extract (watermark: {mark or 'none, full back-fill'})")
        batch = extract.extract(mark, today, run_id)
        run.update(rows_extracted=len(batch), extract_from=str(extract.plan_extract(mark, today)[0]))

        print(f"2. Load: merging {len(batch):,} rows into silver")
        merged, res = load.merge(silver, batch, run_id, started.isoformat(timespec="seconds"))
        run.update(rows_inserted=res.inserted, rows_updated=res.updated, rows_unchanged=res.unchanged, total_rows=res.total_rows)

        print("3. Quality checks")
        checks, anomalies = quality.run_checks(merged, previous_rows=len(silver), today=today)
        for c in checks:
            print(f"   [{'PASS' if c.passed else c.severity.upper()}] {c.check}: {c.detail}")
        config.QUALITY.mkdir(parents=True, exist_ok=True)
        quality.to_frame(checks, run_id).to_csv(config.QUALITY / "dq_results.csv", index=False)
        anomalies.to_csv(config.QUALITY / "anomalies.csv", index=False)
        run.update(checks_passed=sum(c.passed for c in checks), checks_total=len(checks),
                   warnings=sum((not c.passed) and c.severity == "warning" for c in checks))
        if quality.has_errors(checks):
            raise RuntimeError("Error-level data-quality check failed; nothing was published")

        load.write_silver(merged)
        print("4. Transform: building gold tables")
        tables = transform.build_gold(merged)
        transform.write_gold(tables)
        run.update(latest_rate_date=str(max(merged["rate_date"])), status="success")
    except Exception as exc:  # noqa: BLE001 - every failure must reach the run log
        run.update(status="failed", error=str(exc)[:300])
        print(f"FAILED: {exc}")
    finally:
        run["finished_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        run["duration_s"] = round((datetime.now(timezone.utc) - started).total_seconds(), 1)
        cols = ["run_id", "started_at_utc", "finished_at_utc", "duration_s", "status", "extract_from", "rows_extracted",
                "rows_inserted", "rows_updated", "rows_unchanged", "total_rows", "latest_rate_date",
                "checks_passed", "checks_total", "warnings", "error"]
        log_run({c: run.get(c) for c in cols})

    if run["status"] == "success":
        transform.write_summary(transform.summary(tables, {k: run.get(k) for k in
                                ("run_id", "finished_at_utc", "status", "rows_inserted", "rows_updated", "total_rows",
                                 "checks_passed", "checks_total", "warnings")}))
        print(f"Done: {run['rows_inserted']} new, {run['rows_updated']} updated, {run['total_rows']:,} rows in silver")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
