# Examples

Three questions about Brazil, each answered by one short script. Below each one is what it printed on 27 December 2026, so you can read the answer without
running anything.

To run them, [install the library](../README.md#install) and ask for an API key at [fullmere.com](https://fullmere.com). Then:

```bash
export FULLMERE_API_KEY=YOUR_FULLMERE_KEY   # Windows: setx FULLMERE_API_KEY YOUR_FULLMERE_KEY and open a new terminal
python examples/market_forecasts.py
```

## How far was the January forecast of inflation from what happened?

[`market_forecasts.py`](market_forecasts.py) takes the median answer of each year's first weekly survey and compares it with the inflation of that year.

```
      expected  happened  error
2000      7.00      5.97  -1.03
2001      4.30      7.67   3.37
2002      4.75     12.53   7.78
 ...
2021      3.32     10.06   6.74
2022      5.03      5.78   0.76
2023      5.30      4.62  -0.68
2024      3.90      4.83   0.93
2025      4.99      4.26  -0.73

More than 1 point away in 12 of 26 years, above the forecast in 8 of them.
```

Two details change the result. Monthly rates are compounded, not added: in 2021 the sum gives 9.63%, the real figure is 10.06%. And the survey publishes two
medians for the same day, over the answers of the last 30 days (`calculationBasis` 0) or only of the last few (1): on 28 March 2022 they were 6.88% and 7.10%.

With charts and the policy rate too: [How accurate is Brazil's Focus survey?](https://fullmere.com/guides/market-forecasts)

## What did a real estate fund pay each year?

[`fii_income.py`](fii_income.py) adds up what the fund reports every month, as a share of its net assets and in reais per unit.

```
      percent   reais
date
2017      9.4  104.75
2018      8.0   30.40
2019      7.4    9.21
 ...
2024      8.4   13.23
2025      8.0   13.08

Times as many units as the month before
2018-03-01     2.3
2018-04-01    10.0
2019-07-01     1.5
2020-08-01     1.6
```

In reais the payout seems to collapse after 2017. It did not: in April 2018 each unit became ten. The percentage compares one year with another; the reais do not.

More on reading it: [How much did a Brazilian real estate fund pay each year?](https://fullmere.com/guides/fii-income-history)

## What do a company's statements say, and what was public on a given day?

[`company_statements.py`](company_statements.py) prints revenue, profit, operating cash flow and net debt since 2010, in billions of reais.

```
      revenue  profit   cash   debt  debt / cash
date
2010    213.3    35.2   53.4   87.6          1.6
 ...
2014    337.3   -21.6   62.2  306.8          4.9
2015    321.6   -34.8   86.4  395.0          4.6
 ...
2025    497.5   110.1  200.3  348.4          1.7

On 2026-01-31 the newest annual statement was the one of 2024.
```

The last line is the one a backtest needs. Of the 665 annual statements for December 2025, the median one was filed 78 days after the year ended, and
11% were filed again later with corrections. Each row carries the day its version was filed (`filingDate`): filter by it, never by the end of the year.

With charts: [What do 16 years of financial statements say about a company?](https://fullmere.com/guides/company-financials)

---

The tickers are examples, not recommendations, and nothing here is investment advice. The code is under the [MIT licence](../LICENSE); the data is not.
