"""What a Brazilian real estate fund (FII) paid each year, in a measure that survives a unit split.

Set FULLMERE_API_KEY, then: python examples/fii_income.py HGLG11
"""
import sys

import fullmere as flm

ticker = sys.argv[1] if len(sys.argv) > 1 else "HGLG11"
months = flm.data("fii_monthly", ticker, fields=["dividendYieldMonth", "netAssetValuePerUnit", "unitsIssued"], limit=None)

# Each month's payout: the fund reports it over its net assets, so reais per unit are that share of the unit's value.
months["percent"] = months["dividendYieldMonth"] * 100
months["reais"] = months["dividendYieldMonth"] * months["netAssetValuePerUnit"]

years = months.groupby(months.index.year).agg(months=("percent", "size"), percent=("percent", "sum"), reais=("reais", "sum"))
print(years[years["months"] == 12].drop(columns="months").round({"percent": 1, "reais": 2}).to_string())

# A jump in the number of units is a split or a large issue: reais per unit before and after it do not compare.
growth = months["unitsIssued"] / months["unitsIssued"].shift()
print("\nTimes as many units as the month before")
print(growth[growth > 1.5].round(1).to_string(header=False))
