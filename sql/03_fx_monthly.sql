-- Month-level summary per currency: average, open, close, high, low and change on the previous month's close.
CREATE OR REPLACE TABLE fx_monthly AS
WITH m AS (
    SELECT
        currency,
        date_trunc('month', rate_date)::DATE                   AS month,
        avg(zar_per_unit)                                       AS avg_rate,
        arg_min(zar_per_unit, rate_date)                        AS open_rate,
        arg_max(zar_per_unit, rate_date)                        AS close_rate,
        max(zar_per_unit)                                       AS high_rate,
        min(zar_per_unit)                                       AS low_rate,
        count(*)                                                AS trading_days
    FROM silver
    GROUP BY ALL
)
SELECT currency, month,
       round(avg_rate, 6) AS avg_rate, round(open_rate, 6) AS open_rate, round(close_rate, 6) AS close_rate,
       round(high_rate, 6) AS high_rate, round(low_rate, 6) AS low_rate, trading_days,
       round((close_rate / lag(close_rate) OVER (PARTITION BY currency ORDER BY month) - 1) * 100, 2) AS pct_change_mom
FROM m
ORDER BY currency, month;
