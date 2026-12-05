-- Reference list of currencies, loaded from seeds/currencies.csv
CREATE OR REPLACE TABLE dim_currency AS
SELECT currency, currency_name, country_or_region, region, CAST(in_basket AS BOOLEAN) AS in_basket, why_it_matters
FROM read_csv_auto('{seeds}/currencies.csv', header = true);
