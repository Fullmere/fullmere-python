"""A company's annual statements since 2010, and what was already public on a given day.

Set FULLMERE_API_KEY, then: python examples/company_statements.py PETR4
"""
import sys

import fullmere as flm

ticker = sys.argv[1] if len(sys.argv) > 1 else "PETR4"
names = {"netRevenue": "revenue", "netIncomeAttributableToOwners": "profit", "operatingCashFlow": "cash", "netDebt": "debt"}
filed = flm.data("statement_annual", ticker, fields=[*names, "filingDate"], limit=None)

# In billions. A bank reports no net debt: that column stays empty.
table = (filed.reindex(columns=list(names)) / 1e9).rename(columns=names)
table["debt / cash"] = table["debt"] / table["cash"]
table.index = table.index.year
print(table.round(1).to_string())


def known_on(day):
    """The statements already filed on a day. A test on past data that ignores this uses numbers nobody had."""
    return filed[filed["filingDate"] <= day]


day = "2026-01-31"
print(f"\nOn {day} the newest annual statement was the one of {known_on(day).index[-1].year}.")
