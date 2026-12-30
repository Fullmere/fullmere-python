"""The calendar against canned answers: no network, no key."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest

from fullmere import EmbargoWarning, RequestError
from test_client import SPEC, fm, no_waiting, rows  # noqa: F401 (no_waiting is a fixture)

PARTS = [{"dividendType": "jcp", "rate": 0.4, "paymentDate": "2027-02-22"},
         {"dividendType": "jcp", "rate": 0.1, "paymentDate": "2027-03-22"},
         {"dividendType": "dividend", "rate": 0.3, "paymentDate": "2027-03-22"}]


def payout(**attributes):
    return {"date": "2026-12-22", "entity": "PETR4", "cashPerShare": 0.8,
            "attributes": {"recordDate": "2026-12-21", "paymentDate": "2027-02-22", "dividendType": "mixed", "currency": "BRL", **attributes}}


def report(status=None, day="2027-03-04", code="PETR3"):
    return {"date": day, "entity": "x", "attributes": {"tickerSymbol": code, "document": "annual", "periodEndDate": "2026-12-31",
                                                       **({"status": status} if status else {})}}


def test_a_payout_has_a_record_date_an_ex_date_and_each_day_it_is_paid():
    c, s = fm(rows(payout(components=PARTS)))
    df = c.calendar("2026-12-01", "2027-12-31", kind="dividends", ticker="PETR4")
    assert [(str(d.date()), e, a, t) for d, e, a, t in zip(df.index, df["event"], df["amount"], df["title"])] == [
        ("2026-12-21", "record", 0.8, "mixed"), ("2026-12-22", "ex", 0.8, "mixed"),
        ("2027-02-22", "payment", 0.4, "jcp"), ("2027-03-22", "payment", 0.4, "mixed")]


def test_a_payment_ahead_is_found_long_after_its_ex_date():
    c, s = fm(rows(payout(components=PARTS)))
    df = c.calendar("2027-03-01", "2027-03-31", kind="dividends")
    assert list(df["event"]) == ["payment"] and df["amount"].iloc[0] == 0.4
    assert s.calls[0][1]["startDate"] < "2026-03-01" and s.calls[0][1]["endDate"] > "2027-03-31"


def test_a_payout_with_no_day_set_yet_has_no_payment_row_and_an_expected_ex_date_says_so():
    c, _ = fm(rows(payout(paymentDate=None, status="announced")))
    df = c.calendar("2026-12-01", "2026-12-31", kind="dividends")
    assert list(df["event"]) == ["record", "ex"] and pd.isna(df["status"].iloc[0]) and df["status"].iloc[1] == "estimated"


def test_results_say_who_set_the_day_and_a_row_that_does_not_is_an_estimate():
    c, _ = fm(rows(report("confirmed"), report(day="2027-03-05", code="VALE3")))
    df = c.calendar("2027-03-01", "2027-03-31", kind="results")
    assert list(df["status"]) == ["confirmed", "estimated"] and list(df["ticker"]) == ["PETR3", "VALE3"]


def test_one_company_is_asked_by_its_code_and_answers_with_it():
    c, s = fm(rows(report("confirmed")), rows())
    df = c.calendar(ticker="PETR4", start="2027-03-01")
    assert list(df["ticker"]) == ["PETR4"] and [p["tags"] for _, p, _ in s.calls] == ["earnings_calendar", "dividend"]
    assert all(p["entity"] == "PETR4" for _, p, _ in s.calls) and s.calls[0][1]["endDate"] == "2028-02-29"


def test_statistics_of_several_countries_come_in_one_question_with_their_hour():
    cpi = {"date": "2027-01-12", "attributes": {"country": "BR", "name": "Consumer price index (IPCA)", "statistic": "ipca",
                                                "releaseTime": "09:00", "timeZone": "America/Sao_Paulo", "referencePeriod": "2026-12"}}
    c, s = fm(rows(cpi))
    df = c.calendar("2027-01-01", "2027-01-31", kind="statistics", country=["br", "US", "GB"])
    assert s.calls[0][1]["attribute"] == "country:BR|US|GB" and len(s.calls) == 1
    assert (df["statistic"].iloc[0], df["time"].iloc[0], df["period"].iloc[0]) == ("ipca", "09:00", "2026-12")


def test_the_days_ahead_are_the_next_thirty_and_every_kind():
    c, s = fm(*[rows() for _ in range(4)])
    df = c.calendar()
    assert [p["tags"] for _, p, _ in s.calls] == ["holiday", "statistics_release", "earnings_calendar", "dividend"]
    assert s.calls[0][1]["startDate"] == date.today().isoformat() and s.calls[0][1]["endDate"] == (date.today() + timedelta(days=30)).isoformat()
    assert df.empty and "event" in df and df.index.name == "date"


def test_an_estimate_of_a_day_gone_by_is_never_asked_for():
    c, s = fm()
    assert c.calendar("2020-01-01", "2020-01-31", kind="results", country="US").empty and not s.calls


def test_a_country_without_company_dates_asks_for_none():
    c, s = fm(rows(), rows())
    c.calendar(country="GB")
    assert [p["tags"] for _, p, _ in s.calls] == ["holiday", "statistics_release"]


def test_a_plan_without_the_dates_ahead_is_told():
    c, _ = fm(rows(embargo={"applies": True, "availableUntilDate": "2026-06-30"}))
    with pytest.warns(EmbargoWarning, match="2026-06-30"):
        df = c.calendar(kind="statistics")
    assert df.attrs["available_until"] == {"statistics_release": "2026-06-30"}


def test_wrong_arguments_are_named_before_anything_is_asked():
    c, s = fm()
    with pytest.raises(RequestError, match="earnings"):
        c.calendar(kind="earnings")
    with pytest.raises(RequestError, match="before start"):
        c.calendar("2027-02-01", "2027-01-01")
    assert not s.calls


@pytest.mark.skipif(not SPEC.is_file(), reason="FULLMERE_OPENAPI: the path of the API's OpenAPI document")
def test_every_parameter_is_one_the_api_takes():
    known = {q["name"] for q in json.loads(SPEC.read_text(encoding="utf-8"))["paths"]["/data"]["get"]["parameters"]}
    c, s = fm(*[rows() for _ in range(6)])
    c.calendar(country=["BR", "US"])
    for _, params, _ in s.calls:
        assert set(params) <= known, set(params) - known
