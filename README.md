# fullmere

Brazil's market, economic and public data as pandas DataFrames: the Python client of the [Fullmere](https://fullmere.com) API.
The full documentation is at [fullmere.com/docs](https://fullmere.com/docs/python).

```python
import fullmere as flm

flm.prices("PETR4", start="2026-12-14")[["closingPrice", "volume"]]
```

```
            closingPrice      volume
date
2026-12-14         39.55  50763900.0
2026-12-15         39.04  63693800.0
2026-12-16         38.91  89183500.0
2026-12-17         40.09  53023400.0
2026-12-18         40.69  88519800.0
```

## Install

Python 3.10 or later.

```bash
pip install fullmere
```

The API is not open yet. Leave your contact at [fullmere.com](https://fullmere.com) and we let you know when your key is ready. Keep it in the environment, never in the code:

```bash
export FULLMERE_API_KEY=YOUR_FULLMERE_KEY   # macOS, Linux
setx FULLMERE_API_KEY YOUR_FULLMERE_KEY     # Windows (open a new terminal afterwards)
```

## What it does

```python
flm.prices(["PETR4", "VALE3", "ITUB4"], start="2025-12-18")   # a column per ticker, splits and dividends applied
flm.prices("PETR4", adjust="none", ohlcv=True)                # as traded, with open, high and low
flm.latest(["PETR4", "VALE3"])                                # the last close
flm.index("IBOV", start="2020-01-01")                         # a market index

flm.calendar()                                                # what happens in the next 30 days
flm.dividends("ITUB4")
flm.fundamentals("WEGE3")                                     # statement figures and ratios, last twelve months
flm.search("weg")                                             # find a ticker by name

flm.datasets()                                                # everything your key can read
flm.describe("insider_trade")                                 # what one dataset holds
flm.data("insider_trade", "PETR4", start="2026-06-01")        # any dataset, by company and date
```

### The calendar

`calendar` answers "what is coming?": a row for each thing that happens on a day, read from the API on every call, so a date that moves is
right the next time you ask. It is part of the paid plans.

```python
flm.calendar(ticker="PETR4")                                                    # one company, a year ahead
flm.calendar("2027-01-01", "2027-01-31", kind="statistics", country=["BR", "US"])   # inflation, GDP, jobs, interest rates
flm.calendar(kind="dividends").query("event == 'payment'")                      # who pays in the next 30 days
```

What the first one answered on 30 December 2026 (six of its columns):

```
              event   title      period     status    amount currency
date
2027-02-22  payment     jcp                         0.593664      BRL
2027-03-04  results  annual  2026-12-31  confirmed
2027-03-22  payment   mixed                         0.593664      BRL
2027-05-13  results      Q1  2027-03-31  confirmed
2027-08-05  results      Q2  2027-06-30  confirmed
2027-11-09  results      Q3  2027-09-30  confirmed
```

| `event` | The day |
|---|---|
| `release` | an official statistic comes out: `title`, `time` with its `timeZone`, the `period` it is about; Brazil, the US, the euro area (`EU`) and the UK (`GB`) |
| `results` | a company reports. `status` says who set the day: `confirmed` (the company), `estimated` (us) or `released` (it is out) |
| `record` | the last day to hold the share to get the payout |
| `ex` | the first day a buyer no longer gets it |
| `payment` | the money arrives: `amount` per share on that day, one row per day when it is paid in parts |
| `holiday` | a public or bank holiday |

`data` reads every dataset, with filters on its attributes. The five funds holding the most of one stock:

```python
flm.data(
    "fund_portfolio",
    where={"year": 2026, "assetCode": "VALE3",
           "investmentType": ["Ações", "Ações e outros TVM cedidos em empréstimo"]},
    start="2026-05-01", end="2026-05-31",
    group="fundName", sum="finalMarketValue", sort="finalMarketValue", limit=5,
)
```

`investmentType` keeps what a fund owns: its shares, and the ones it has lent out. Shares it borrowed and owes are rows too.

| `where` value | Means |
|---|---|
| `{"year": 2026}` | equal |
| `{"assetCode": ["VALE3", "PETR4"]}` | any of them |
| `{"finalMarketValue": ">=1000000"}` | at least; `<=` for at most |
| `{"fundName": "~previdência"}` | contains the text (large file datasets only) |

## Examples

Three questions answered from start to finish, with what each script prints: [examples](examples).

- [How far was the January forecast of inflation from what happened?](examples/market_forecasts.py)
- [What did a real estate fund (FII) pay each year?](examples/fii_income.py)
- [What do a company's statements since 2010 say, and what was public on a given day?](examples/company_statements.py)

## Good to know

- **Columns are the API's own names** (`closingPrice`, `paymentDate`), so its documentation describes the frames too.
- **Every price says its currency:** `df.attrs["currency"]` of `prices` (`"BRL"`, or one per ticker), a `currency` column of
  `latest`. Statements carry the one the company reports in.
- **Dates are the index**, oldest first. A ranking (`sort=`) keeps its own order instead, with the date as a column.
- **`data` reads 1,000 rows** unless told otherwise; `limit=None` reads them all.
- **What the free plan gives:** prices, dividends and company basics of the last 12 months, up to date, and every dataset of PETR4, ITUB4
  and HGLG11 up to 30 days ago. An answer cut by the plan comes with an `EmbargoWarning`, and with its first and last day in
  `df.attrs["available_from"]` and `df.attrs["available_until"]`. A dataset outside the plan raises `PlanError`.
- **Limits:** a per-minute limit is waited out. The daily one raises `RateLimitError`, with `retry_after` in seconds.

Every error is a `FullmereError`:

```python
try:
    flm.prices("NOPE3")
except flm.NotFoundError as err:
    print(err)                    # ticker 'NOPE3' not found
```

| Error | What to do |
|---|---|
| `AuthError` | check the key: missing, wrong, revoked or expired |
| `PlanError` | the plan does not include this |
| `NotFoundError` | no such ticker, index or dataset; try `flm.search` or `flm.datasets` |
| `RequestError` | an argument is wrong; the message says which |
| `RateLimitError` | the daily limit is used up |

To use more than one key, make a client of your own. It has the same methods:

```python
client = flm.Fullmere("YOUR_FULLMERE_KEY", timeout=30)
client.prices("PETR4")
```

## Development

```bash
pip install -e . pytest
python -m pytest
```

The tests run offline and need no key.

## Licence

The code is under the [MIT licence](LICENSE). The data is not: your plan and the terms at
[fullmere.com](https://fullmere.com/terms) say how you may use it. Nothing here is investment advice.
