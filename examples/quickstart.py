"""A first look at the data. Set FULLMERE_API_KEY, then: python examples/quickstart.py"""
import fullmere as flm

print("\nThe last closes\n", flm.latest(["PETR4", "VALE3", "ITUB4", "WEGE3"])[["date", "closingPrice"]])

closes = flm.prices(["PETR4", "VALE3", "ITUB4", "WEGE3"], start="2026-01-01")
print("\nReturn this year, dividends included\n", (closes.iloc[-1] / closes.iloc[0] - 1).sort_values(ascending=False).round(3))

print("\nWhat PETR4 paid this year\n", flm.dividends("PETR4", start="2026-01-01")["cashPerShare"].round(4))

print("\nWhat PETR4 has ahead\n", flm.calendar(ticker="PETR4")[["event", "title", "status", "amount"]].to_string(na_rep=""))
