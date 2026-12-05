-- Rand basket index: equal-weighted geometric average of the five basket currencies,
-- rebased to 100 on the first day every basket currency has a rate.
-- Above 100 = the rand is weaker than on the base date; below 100 = stronger.
CREATE OR REPLACE TABLE fx_basket AS
WITH basket AS (
    SELECT s.rate_date, s.currency, s.zar_per_unit
    FROM silver s JOIN dim_currency d USING (currency)
    WHERE d.in_basket
),
complete_days AS (
    SELECT rate_date FROM basket GROUP BY rate_date
    HAVING count(*) = (SELECT count(*) FROM dim_currency WHERE in_basket)
),
base AS (
    SELECT currency, zar_per_unit AS base_rate
    FROM basket WHERE rate_date = (SELECT min(rate_date) FROM complete_days)
)
SELECT b.rate_date,
       round(exp(avg(ln(b.zar_per_unit / base.base_rate))) * 100, 3) AS basket_index
FROM basket b
JOIN base USING (currency)
JOIN complete_days USING (rate_date)
GROUP BY b.rate_date
ORDER BY b.rate_date;
