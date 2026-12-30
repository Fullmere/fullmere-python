# Changelog

## 0.2.0

- `calendar`: the days ahead in one table. When inflation, GDP, jobs and interest rate decisions come out in Brazil, the US, the euro
  area and the UK; when companies report; the record date, ex-date and payment dates of dividends; holidays.
- The columns the API renamed: `dividends` gives `cashPerShare` (it was `value`), and `latest` no longer repeats the reference of the adjustment.
- The warning about what a plan holds back says the first day served when the history is cut, also in `df.attrs["available_from"]`.
- `where` takes a value with a comma followed by a space, like the sector `"Oil, Gas and Biofuels"`.

## 0.1.1

The page on PyPI: the API is not open yet, and the examples show the key as `YOUR_FULLMERE_KEY`. The code is the same as 0.1.0.

## 0.1.0

First version: prices, indexes, dividends, fundamentals, search, and every dataset of the API as pandas DataFrames.
