-- Latest rate per currency with changes over standard horizons.
CREATE OR REPLACE TABLE fx_latest AS
WITH latest AS (
    SELECT currency, max(rate_date) AS rate_date FROM silver GROUP BY currency
),
rate_on_or_before AS (
    -- rate on the last trading day on or before a target date
    SELECT l.currency, l.rate_date,
        (SELECT zar_per_unit FROM silver s WHERE s.currency = l.currency AND s.rate_date = l.rate_date)                          AS rate_now,
        (SELECT zar_per_unit FROM silver s WHERE s.currency = l.currency AND s.rate_date < l.rate_date ORDER BY rate_date DESC LIMIT 1) AS rate_prev_day,
        (SELECT zar_per_unit FROM silver s WHERE s.currency = l.currency AND s.rate_date <= l.rate_date - INTERVAL 1 MONTH ORDER BY rate_date DESC LIMIT 1) AS rate_1m,
        (SELECT zar_per_unit FROM silver s WHERE s.currency = l.currency AND s.rate_date < date_trunc('year', l.rate_date) ORDER BY rate_date DESC LIMIT 1) AS rate_ytd_base,
        (SELECT zar_per_unit FROM silver s WHERE s.currency = l.currency AND s.rate_date <= l.rate_date - INTERVAL 1 YEAR ORDER BY rate_date DESC LIMIT 1) AS rate_1y,
        (SELECT max(zar_per_unit) FROM silver s WHERE s.currency = l.currency AND s.rate_date > l.rate_date - INTERVAL 1 YEAR) AS high_52w,
        (SELECT min(zar_per_unit) FROM silver s WHERE s.currency = l.currency AND s.rate_date > l.rate_date - INTERVAL 1 YEAR) AS low_52w
    FROM latest l
)
SELECT r.currency, d.currency_name, r.rate_date, round(rate_now, 4) AS zar_per_unit,
       round((rate_now / rate_prev_day - 1) * 100, 2) AS pct_change_1d,
       round((rate_now / rate_1m - 1) * 100, 2)       AS pct_change_1m,
       round((rate_now / rate_ytd_base - 1) * 100, 2) AS pct_change_ytd,
       round((rate_now / rate_1y - 1) * 100, 2)       AS pct_change_1y,
       round(high_52w, 4) AS high_52w, round(low_52w, 4) AS low_52w,
       f.volatility_30d_pct
FROM rate_on_or_before r
JOIN dim_currency d USING (currency)
LEFT JOIN fx_daily f ON f.currency = r.currency AND f.rate_date = r.rate_date
ORDER BY r.currency;
