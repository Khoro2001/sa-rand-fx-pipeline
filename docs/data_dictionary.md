# Data dictionary

All files are in `data/` and are rewritten by the pipeline on every run.


## `silver/fx_rates.csv`

39,015 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `rate_date` | str | ECB reference date (trading day) |
| `currency` | str | ISO currency code |
| `zar_per_unit` | float64 | Rand per one unit of the currency |
| `source_rate` | float64 | Rate as returned by the API: units of the currency per one rand |
| `loaded_at_utc` | str | When this row was first loaded or last changed |
| `run_id` | str | Pipeline run that loaded the row |

## `gold/dim_currency.csv`

9 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `currency` | str | ISO currency code |
| `currency_name` | str | Currency name |
| `country_or_region` | str | Issuing country or region |
| `region` | str | World region |
| `in_basket` | bool | Included in the rand basket index |
| `why_it_matters` | str | Why the currency matters to South Africa |

## `gold/fx_daily.csv`

39,015 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `rate_date` | str | ECB reference date (trading day) |
| `currency` | str | ISO currency code |
| `zar_per_unit` | float64 | Rand per one unit of the currency |
| `pct_change_1d` | float64 | Change on the previous trading day (%) |
| `ma_50` | float64 | 50-trading-day moving average |
| `ma_200` | float64 | 200-trading-day moving average |
| `volatility_30d_pct` | float64 | Annualised 30-day volatility of daily log returns (%) |

## `gold/fx_monthly.csv`

1,836 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `currency` | str | ISO currency code |
| `month` | str | First day of the month |
| `avg_rate` | float64 | Average daily rate in the month |
| `open_rate` | float64 | First rate of the month |
| `close_rate` | float64 | Last rate of the month |
| `high_rate` | float64 | Highest daily rate in the month |
| `low_rate` | float64 | Lowest daily rate in the month |
| `trading_days` | int64 | Number of rates in the month |
| `pct_change_mom` | float64 | Month-end rate vs previous month-end (%) |

## `gold/fx_basket.csv`

4,335 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `rate_date` | str | ECB reference date (trading day) |
| `basket_index` | float64 | Rand basket index (first day = 100; higher = weaker rand) |

## `gold/fx_latest.csv`

9 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `currency` | str | ISO currency code |
| `currency_name` | str | Currency name |
| `rate_date` | str | ECB reference date (trading day) |
| `zar_per_unit` | float64 | Rand per one unit of the currency |
| `pct_change_1d` | float64 | Change on the previous trading day (%) |
| `pct_change_1m` | float64 | Change vs one month earlier (%) |
| `pct_change_ytd` | float64 | Change since the last rate of the previous year (%) |
| `pct_change_1y` | float64 | Change vs one year earlier (%) |
| `high_52w` | float64 | Highest rate in the past year |
| `low_52w` | float64 | Lowest rate in the past year |
| `volatility_30d_pct` | float64 | Annualised 30-day volatility of daily log returns (%) |

## `quality/dq_results.csv`

9 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `check` | str | Name of the quality check |
| `severity` | str | error (blocks publishing) or warning |
| `passed` | bool | True if the check passed |
| `failing_rows` | int64 | Number of rows or items that failed |
| `detail` | str | Plain-language result |
| `run_id` | str | Pipeline run that loaded the row |

## `quality/anomalies.csv`

22 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `rate_date` | str | ECB reference date (trading day) |
| `currency` | str | ISO currency code |
| `zar_per_unit` | float64 | Rand per one unit of the currency |
| `pct_change` | float64 | Daily move (%) |

## `logs/pipeline_runs.csv`

2 rows at the time of writing.

| Column | Type | Description |
|---|---|---|
| `run_id` | str | Pipeline run that loaded the row |
| `started_at_utc` | str | Run start time (UTC) |
| `finished_at_utc` | str | Run end time (UTC) |
| `duration_s` | float64 | Run duration in seconds |
| `status` | str | success or failed |
| `extract_from` | str | First date requested from the API |
| `rows_extracted` | float64 | Rows returned by the API |
| `rows_inserted` | float64 | New rows added to silver |
| `rows_updated` | float64 | Existing rows whose rate changed |
| `rows_unchanged` | float64 | Rows re-read with no change |
| `total_rows` | float64 | Rows in silver after the run |
| `latest_rate_date` | str | Newest rate date after the run |
| `checks_passed` | float64 | Quality checks passed |
| `checks_total` | float64 | Quality checks run |
| `warnings` | float64 | Warning-level checks that did not pass |
| `error` | str | Error message for failed runs |

## `gold/fx_summary.json`

Headline figures for the latest date and a summary of the last run, used by the dashboard cards.


## `bronze/year=YYYY/*.json`

Raw API responses: `run_id`, requested date range, provider, base currency and the untouched `records` list.

