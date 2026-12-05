# Rand Exchange-Rate Pipeline

**A production-style data pipeline that tracks the South African rand against nine currencies every weekday, with incremental loading, layered storage, data-quality gates and a full run history.**

Every weekday evening GitHub Actions wakes the pipeline up. It works out what data it is missing, downloads only that from the European Central Bank's reference rates, saves the raw response, merges it into a clean history without creating duplicates, and runs nine data-quality checks. Only then does it rebuild the analysis tables with SQL and publish them. If a check fails, nothing is published, and the failure is recorded.

🔗 **Live dashboard:** https://khoro2001.github.io/sa-rand-fx-pipeline/

![Dashboard overview](docs/images/dashboard_overview.png)

---

## What the data shows (4 December 2026)

| Indicator | Value |
|---|---|
| Rand per US dollar | **R17.49**, up 5.7% this year (R16.55 at the end of 2025) and 6.3% in the past month |
| Rand per euro / pound / yuan | R18.89 / R22.64 / R2.62 |
| Currency the rand lost most against this year | **Chinese yuan, +10.9%** |
| Currencies the rand gained against this year | Euro (−2.9%) and Swiss franc (−1.9%) |
| Rand basket index (2010 = 100) | **193.7**: a basket of five major currencies costs almost twice as many rand as in January 2010 |
| Weakest point of the basket index | 224.1 on 23 April 2020, at the height of the COVID-19 sell-off |
| Rand per US dollar, January 2010 | R7.34 |
| Daily rates in the history | 39,015 (9 currencies, January 2010 to today) |

*Figures update automatically on every run. "Up" means the foreign currency costs more rand, so the rand is weaker.*

### Events the quality checks flagged

The pipeline flags any day on which a currency moves more than 5% against the rand. These moves are real, so they are kept, but each one is listed for review. Among the 22 flagged moves:

- **15 January 2015:** the Swiss franc jumped 15.6% in one day when Switzerland's central bank abandoned its cap against the euro.
- **10–14 December 2015:** after the finance minister was fired on the evening of 9 December, the rand fell against all nine currencies (about 4.8% against the US dollar, and more than 5% against four of them), fell another 4% the next day, then recovered 3.7% when a new minister was appointed.
- **1 December 2022:** the rand dropped about 4.7% against the US dollar, and more than 5% against six other currencies, the day after the Phala Phala report was released.
- **5 August 2024:** the Japanese yen rose 7% as the global yen carry trade unwound.

Being able to explain every flag is what makes the data trustworthy.

---

## Architecture

```
                 GitHub Actions: weekdays 17:23 UTC (after the ECB publishes)
┌──────────────────────────────────────────────────────────────────────────────────────┐
│                                                                                      │
│  Frankfurter API ──► EXTRACT ──► BRONZE ──► LOAD ──► SILVER ──► QUALITY ──► GOLD      │
│  (ECB reference     watermark    raw JSON    idempotent  clean      9 checks    DuckDB SQL │
│   rates, 9 pairs)   + 7-day      per year    merge on    history    error =     models     │
│                     look-back    (replay)    date+ccy    (CSV)      stop        (CSV)      │
│                                                                                      │
│                            every run ──► run log (status, rows, timings, errors)     │
└──────────────────────────────────────────────────────────────────────────────────────┘
                                         │
                     ┌───────────────────┴───────────────────┐
                     ▼                                       ▼
          Live dashboard (GitHub Pages)              Power BI report (PBIP)
```

### Data layers

| Layer | Location | What it holds | Why it exists |
|---|---|---|---|
| **Bronze** | `data/bronze/year=YYYY/` | Raw API responses, saved exactly as received, one file per year of data | Any run can be audited or replayed. Closed years are replayed from here instead of downloaded again. |
| **Silver** | `data/silver/fx_rates.csv` | One clean row per currency per trading day, with the run that loaded it | The single source of truth. Every gold table is rebuilt from it. |
| **Gold** | `data/gold/` | Analysis tables built by the SQL models | What the dashboard and Power BI read. |
| **Quality** | `data/quality/` | Check results for the latest run, and flagged moves | Shows whether the data can be trusted. |
| **Logs** | `data/logs/pipeline_runs.csv` | One row per run: status, rows in, rows updated, duration, error | Operational history, including failures. |

---

## Data-engineering features

### Incremental loading with a watermark
The pipeline reads the newest date already in silver and only asks the API for what came after it. On the first run there is no watermark, so it back-fills from 2010, one calendar year per request. Each run also re-reads the **last 7 days**, so any late correction from the source is picked up.

### Idempotent merge
Rows are matched on `(rate_date, currency)`. New rows are inserted, changed rates are updated, and identical rows are left untouched, keeping their original load stamp. Running the same batch twice changes nothing. A test proves this.

### Data-quality gates
| Check | Severity | What it catches |
|---|---|---|
| `no_missing_values` | error | A row without a date, currency or rate |
| `rates_are_positive` | error | Zero or negative rates |
| `currencies_are_known` | error | A currency that is not in `seeds/currencies.csv` |
| `one_rate_per_currency_per_day` | error | Duplicates (would double-count in every average) |
| `no_rows_lost` | error | Silver shrinking between runs, a sign of a bad merge |
| `all_currencies_every_day` | warning | A trading day that is missing some currencies |
| `no_unexpected_gaps` | warning | A gap longer than a holiday weekend |
| `data_is_fresh` | warning | The source has stopped publishing |
| `large_daily_moves_reviewed` | warning | Daily moves above 5%, listed in `anomalies.csv` |

**Errors stop the run before anything is written.** Warnings are recorded and shown on the dashboard.

### Resilience
- **Rate limits:** on HTTP 429 the extractor waits for the time the API asks for (`Retry-After`), then retries. Network errors and server errors use exponential back-off.
- **Polite back-fill:** requests are spaced out, and years that are already in bronze are replayed instead of downloaded again.
- **Failure is visible:** a failed run is still logged and committed, then the GitHub job is marked as failed.
- **No overlapping runs:** a concurrency group stops two runs from writing at the same time.

This was tested for real. The first back-fill was rate-limited after ten years of data. The run failed safely and published nothing. The fix added `Retry-After` handling and bronze replay, and the next run finished in 25 seconds by replaying the saved years and downloading only the rest. Both runs are visible in the run log.

### SQL models (DuckDB)
| Model | Output |
|---|---|
| `01_dim_currency.sql` | Currency reference table from the seed file |
| `02_fx_daily.sql` | Daily rate, daily % change, 50- and 200-day moving averages, annualised 30-day volatility (window functions) |
| `03_fx_monthly.sql` | Monthly average, open, close, high, low and month-on-month change |
| `04_fx_basket.sql` | Rand basket index: equal-weighted geometric average of USD, EUR, GBP, CNY and JPY, rebased to 100 |
| `05_fx_latest.sql` | Latest rate with 1-day, 1-month, year-to-date and 1-year changes, and the 52-week high and low |

### Tests
Ten `pytest` tests run offline against a simulated API before every pipeline run. They cover date windows, the watermark and look-back, rate inversion, idempotent merging, update detection, each quality check, bronze replay, rate-limit retry, a full back-fill followed by an incremental run, and a bad batch being blocked from publishing.

---

## Dashboard

The [live dashboard](https://khoro2001.github.io/sa-rand-fx-pipeline/) is a single static page that reads the gold tables straight from this repository.

- Cards for the rand against the dollar, euro, pound and yuan, the basket index, and the status of the last run
- Rate history for any of the nine currencies with 50- and 200-day averages, over 1 month to the full history
- Year-to-date change against every currency, and rolling volatility
- Basket index since 2010 and a 12-month summary table
- **Pipeline health:** row counts, every quality check with its result, the run history and the flagged moves

![Full dashboard](docs/images/dashboard_full.png)

---

## Power BI report

The report is stored as a **Power BI Project (PBIP)**. The semantic model (TMDL) and the report pages (PBIR) are plain text in `powerbi/`, so changes can be reviewed like code. Every table loads from this repository, so refreshing in Power BI pulls the pipeline's latest output.

| Page | Contents |
|---|---|
| **Overview** | Currency slicer; cards for USD, EUR, GBP, CNY and the basket; rate with moving averages; year-to-date change by currency with red/green colouring |
| **Volatility** | 30-day volatility and the monthly summary table |
| **Basket index** | The rand basket since 2010 |
| **Pipeline health** | Checks passed, run success rate, rows in silver; check results (colour-coded) and the run log |

The model is a star schema: `fx_daily`, `fx_monthly` and `fx_latest` link to `dim_currency`, so one currency slicer filters every visual.

---

## Tech stack

| Area | Tools |
|---|---|
| Data source | European Central Bank reference rates via the Frankfurter API |
| Language | Python 3.12 |
| Data processing | pandas, requests |
| Warehouse and SQL | DuckDB (window functions, moving averages, volatility, basket index) |
| Storage layers | Bronze (raw JSON), silver (CSV), gold (CSV) |
| Testing | pytest (offline, against a simulated API) |
| Automation | GitHub Actions (weekday schedule, concurrency control, run logging) |
| Dashboard | HTML, CSS and JavaScript with Chart.js and PapaParse, hosted on GitHub Pages |
| BI | Power BI Project (PBIP): star schema in TMDL, PBIR report, DAX measures |

---

## Repository structure

```
sa-rand-fx-pipeline/
├── src/
│   ├── config.py        # paths, currencies, thresholds
│   ├── extract.py       # watermark, year windows, API calls with retry, bronze save/replay
│   ├── load.py          # idempotent merge into silver
│   ├── quality.py       # nine data-quality checks
│   ├── transform.py     # runs the SQL models in DuckDB, exports gold
│   └── pipeline.py      # orchestration and run logging
├── sql/                 # DuckDB SQL models (run in file-name order)
├── seeds/currencies.csv # currency reference data
├── tests/               # offline pytest suite
├── data/                # bronze, silver, gold, quality, logs (refreshed by the pipeline)
├── docs/                # dashboard, methodology, data dictionary, screenshots
├── powerbi/             # Power BI project (TMDL + PBIR), generator and theme
└── .github/workflows/pipeline.yml
```

More detail: [methodology](docs/methodology.md) · [data dictionary](docs/data_dictionary.md)

---

## Skills demonstrated

- **Pipeline design:** extract, load and transform with bronze, silver and gold layers
- **Incremental processing:** watermarks, look-back windows and idempotent upserts
- **Data quality:** blocking and non-blocking checks, anomaly flagging, freshness monitoring
- **Reliability:** retries, rate-limit handling, replay from raw data, safe failure, run logging
- **SQL:** window functions, moving averages, volatility, geometric index construction in DuckDB
- **Orchestration:** a scheduled GitHub Actions workflow with tests, concurrency control and automatic commits
- **Analytics delivery:** a live dashboard and a version-controlled Power BI report

---

## Source and licence

Rates: European Central Bank euro foreign exchange reference rates, via the [Frankfurter API](https://frankfurter.dev). The ECB publishes one rate a day for each currency against the euro. Rand rates for other currencies are cross rates through the euro. Reference rates are for information and are not trading prices.

Code: MIT licence. See [LICENSE](LICENSE).
