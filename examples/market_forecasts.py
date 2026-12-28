"""How far the market's forecast of Brazil's inflation, made each January, was from what happened.

Set FULLMERE_API_KEY, then: python examples/market_forecasts.py
"""
import pandas as pd

import fullmere as flm

# What happened: twelve monthly rates, compounded. A year still running is left out.
monthly = flm.data("economic", "IPCA", start="2000-01-01", limit=None)["value"]
year = monthly.index.year
happened = (((1 + monthly / 100).groupby(year).prod() - 1) * 100)[monthly.groupby(year).size() == 12]


def expected_in_january(year):
    """The median answer of the year's first weekly survey."""
    survey = flm.data(
        "focus_expectation",
        where={"kind": "annual", "indicator": "IPCA", "reference": year, "calculationBasis": 0},
        fields=["median"],
        start=f"{year}-01-01", sort="surveyDate", order="asc", limit=1,
    )
    return survey["median"].iloc[0]


table = pd.DataFrame({"expected": {y: expected_in_january(y) for y in happened.index}, "happened": happened})
table["error"] = table["happened"] - table["expected"]
print(table.round(2).to_string())

missed = table[table["error"].abs() > 1]
print(f"\nMore than 1 point away in {len(missed)} of {len(table)} years, above the forecast in {(missed['error'] > 0).sum()} of them.")
