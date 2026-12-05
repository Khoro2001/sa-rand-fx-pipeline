-- One row per currency per trading day, with returns, moving averages and volatility.
-- zar_per_unit: how many rand one unit of the foreign currency costs. Higher = weaker rand.
CREATE OR REPLACE TABLE fx_daily AS
WITH base AS (
    SELECT rate_date, currency, zar_per_unit,
           ln(zar_per_unit / lag(zar_per_unit) OVER w) AS log_return
    FROM silver
    WINDOW w AS (PARTITION BY currency ORDER BY rate_date)
)
SELECT
    rate_date,
    currency,
    round(zar_per_unit, 6)                                                             AS zar_per_unit,
    round((exp(log_return) - 1) * 100, 4)                                              AS pct_change_1d,
    round(avg(zar_per_unit) OVER (PARTITION BY currency ORDER BY rate_date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW), 6)  AS ma_50,
    round(avg(zar_per_unit) OVER (PARTITION BY currency ORDER BY rate_date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW), 6) AS ma_200,
    -- annualised 30-day volatility, in %, from daily log returns (252 trading days a year)
    round(stddev_samp(log_return) OVER (PARTITION BY currency ORDER BY rate_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
          * sqrt(252) * 100, 2)                                                        AS volatility_30d_pct
FROM base
ORDER BY currency, rate_date;
