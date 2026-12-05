# Methodology

## Source

The European Central Bank publishes one reference rate per currency against the euro each working day, at about 16:00 CET. The pipeline requests these rates from the Frankfurter API, pinned to the ECB as provider (`providers=ECB`), with the rand as the base currency.

The API returns how much foreign currency one rand buys. The pipeline inverts this to **rand per unit of foreign currency** (`zar_per_unit = 1 / rate`), which is how South Africans usually quote exchange rates. The raw value is kept in silver as `source_rate`.

Because the ECB quotes everything against the euro, the rand price of a non-euro currency is a cross rate. It can differ slightly from the rate the SARB or a bank quotes at another time of day.

## Trading days

The ECB does not publish on weekends or on TARGET holidays: New Year's Day, Good Friday, Easter Monday, 1 May, and 25 and 26 December. South African public holidays have no effect, because the rates are set in Frankfurt.

## Extraction windows

- **First run:** back-fill from 1 January 2010, one calendar year per request, with a 3-second pause between requests.
- **Later runs:** start 7 days before the newest date in silver (the look-back), and request up to today.
- The API also returns the last rate before each requested start date. These extra rows are removed before loading, so they never count as new data.
- A year that ended more than 7 days ago is replayed from its bronze file if one exists. Published reference rates for those days do not change.

## Merge rules

The key is `(rate_date, currency)`.

| Case | Action |
|---|---|
| Key not in silver | Insert |
| Key in silver, rate different | Update, and stamp the row with the new run |
| Key in silver, rate identical | Leave it, and keep its original load stamp |

## Calculations

| Measure | Formula |
|---|---|
| Daily change | `rate_t / rate_(t-1) − 1`, on the previous trading day |
| Moving averages | Mean of the last 50 / 200 trading days, including today |
| 30-day volatility | Sample standard deviation of the last 30 daily log returns × √252 × 100 |
| Month-on-month change | Month-end rate / previous month-end rate − 1 |
| Year-to-date change | Latest rate / last rate of the previous year − 1 |
| 1-month and 1-year change | Against the last rate on or before the same day one month / one year earlier |
| Basket index | `100 × exp(mean(ln(rate_t / rate_base)))` over USD, EUR, GBP, CNY and JPY. Base = first day all five have a rate (4 January 2010). |

A geometric average is used for the basket so that a 10% rise in one currency and a 10% fall in another cancel out. Equal weights keep the index simple and transparent. It is not the SARB's trade-weighted index.

## Quality thresholds

| Setting | Value | Reason |
|---|---|---|
| Large daily move | 5% | Well above normal daily rand moves (typically under 1.5%), and low enough to catch real shocks |
| Longest normal gap | 6 days | Easter (Thursday to Tuesday) is the longest regular break, at 5 days |
| Stale data | 6 days | Covers a holiday weekend plus a delayed run |

Error-level failures stop the run before silver or gold are written. The run is logged as `failed`, the log is committed, and the GitHub job is marked as failed.

## Limitations

- Reference rates are a daily snapshot, not intraday highs and lows. Monthly high and low figures are the highest and lowest daily reference rates.
- Cross rates through the euro can differ by a few cents from direct USD/ZAR quotes.
- The basket weights are equal, not based on trade.
