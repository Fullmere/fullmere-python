"""The client against canned answers: no network, no key."""
import json
import os
import re
from datetime import date
from pathlib import Path

import pytest

import fullmere
from fullmere import (AuthError, EmbargoWarning, Fullmere, FullmereError, NotFoundError, PlanError, RateLimitError, RequestError)
from fullmere import client as module

KEY = "flm_test0000_secret"


class Response:
    def __init__(self, body, status=200, headers=None):
        self.status_code, self.headers, self._body = status, headers or {}, body

    def json(self):
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


class Session:
    """Answers in order, and keeps what was asked."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def get(self, url, params, headers, timeout):
        self.calls.append((url, params, headers))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    waits = []
    monkeypatch.setattr(module.time, "sleep", waits.append)
    monkeypatch.delenv(module.KEY_ENV, raising=False)
    monkeypatch.delenv(module.URL_ENV, raising=False)
    return waits


def fm(*answers, **kw):
    s = Session(*answers)
    return Fullmere(KEY, session=s, **kw), s


def rows(*r, **more):
    return Response({"data": list(r), "next": None, **more})


def test_one_ticker_is_a_row_a_day_oldest_first():
    c, s = fm(rows({"date": "2026-12-18", "closingPrice": 40.69}, {"date": "2026-12-17", "closingPrice": 40.09}, currency="BRL"))
    df = c.prices("PETR4", start=date(2026, 12, 17), end="2026-12-18", adjust="none")
    assert df.attrs["currency"] == "BRL"
    assert list(df["closingPrice"]) == [40.09, 40.69] and df.index.name == "date"
    url, params, headers = s.calls[0]
    assert url == "https://api.fullmere.com/v1/prices/PETR4/close"
    assert (params["startDate"], params["endDate"], params["adjustment"]) == ("2026-12-17", "2026-12-18", "none")
    assert "market" not in params and headers["Authorization"] == f"Bearer {KEY}"


def test_several_tickers_are_a_column_each_and_the_missing_ones_are_named():
    c, s = fm(rows({"date": "2026-12-18", "closingPrice": {"PETR4": 40.69, "VALE3": 55.02}}, missing=["NOPE3"],
                   currencies={"PETR4": "BRL", "VALE3": "BRL"}))
    with pytest.warns(UserWarning, match="NOPE3"):
        df = c.prices(["PETR4", "VALE3", "NOPE3"])
    assert df.attrs["currency"] == {"PETR4": "BRL", "VALE3": "BRL"}
    assert list(df.columns) == ["PETR4", "VALE3"] and s.calls[0][1]["tickerSymbols"] == "PETR4,VALE3,NOPE3"


def test_pages_are_followed_until_the_limit(monkeypatch):
    monkeypatch.setattr(module, "PAGE", 2)
    page = lambda a, b, n: Response({"data": [{"date": a, "value": 1}, {"date": b, "value": 2}], "next": n})
    c, s = fm(page("2026-01-01", "2026-01-02", 2), page("2026-01-03", "2026-01-04", 4))
    assert len(c.data("dividend", "PETR4", kind="event", limit=4)) == 4
    assert [(p["limit"], p["offset"]) for _, p, _ in s.calls] == [(2, 0), (2, 2)]
    c, s = fm(page("2026-01-01", "2026-01-02", 2), rows())          # every row: until an empty page
    assert len(c.data("dividend", "PETR4", kind="event", limit=None)) == 2 and len(s.calls) == 2


def test_attributes_become_columns_and_a_ranking_keeps_its_order():
    a = {"date": "2026-05-31", "entity": "1", "tags": ["x"], "value": None, "attributes": {"fundName": "A", "finalMarketValue": 9}}
    b = {"date": "2026-02-28", "entity": "2", "tags": ["x"], "attributes": {"fundName": "B", "finalMarketValue": 5}}
    c, s = fm(Response({"role": "lake"}), rows(a, b, source=["Registry"]), rows(a))
    df = c.data("fund_portfolio", where={"year": 2026, "assetCode": ["VALE3", "PETR4"]}, sort="finalMarketValue")
    assert list(df["fundName"]) == ["A", "B"] and "tags" not in df and "value" not in df and df.attrs["source"] == ["Registry"]
    assert s.calls[1][1]["attribute"] == "year:2026,assetCode:VALE3|PETR4" and s.calls[1][1]["kind"] == "lake"
    c.data("fund_portfolio")                                          # its kind is asked once
    assert len(s.calls) == 3


def test_a_delayed_dataset_says_so():
    c, _ = fm(rows({"date": "2026-06-01", "value": 1}, embargo={"applies": True, "availableUntilDate": "2026-06-22"}))
    with pytest.warns(EmbargoWarning, match="up to 2026-06-22"):
        df = c.data("economic", "IPCA", kind="context")
    assert df.attrs["available_until"] == "2026-06-22"


def test_a_history_cut_by_the_plan_says_where_it_starts():
    c, _ = fm(rows({"date": "2026-06-01", "value": 1}, embargo={"applies": True, "availableFromDate": "2025-12-30", "availableUntilDate": "2026-12-30"}))
    with pytest.warns(EmbargoWarning, match="from 2025-12-30 on"):
        df = c.data("dividend", kind="event")
    assert (df.attrs["available_from"], df.attrs["available_until"]) == ("2025-12-30", "2026-12-30")


@pytest.mark.parametrize("status,kind", [(400, RequestError), (401, AuthError), (403, PlanError), (404, NotFoundError), (500, FullmereError)])
def test_an_error_carries_what_the_api_said(status, kind):
    c, _ = fm(Response({"error": "what happened", "status": status}, status))
    with pytest.raises(kind, match="what happened") as e:
        c.prices("PETR4")
    assert e.value.status == status and KEY not in str(e.value) and KEY not in repr(c)


def test_without_a_key_the_error_says_how_to_give_one():
    with pytest.raises(AuthError, match="FULLMERE_API_KEY"):
        Fullmere(session=Session(Response({"error": "missing"}, 401))).prices("PETR4")


def test_a_minute_limit_is_waited_out_and_the_daily_one_is_not(no_waiting):
    c, _ = fm(Response({"error": "minute"}, 429, {"Retry-After": "12"}), rows({"date": "2026-12-18", "closingPrice": 1}))
    assert len(c.prices("PETR4")) == 1 and no_waiting == [12]
    c, _ = fm(Response({"error": "daily quota used up"}, 429, {"Retry-After": "40000"}))
    with pytest.raises(RateLimitError, match="daily") as e:
        c.prices("PETR4")
    assert e.value.retry_after == 40000 and no_waiting == [12]


def test_a_passing_failure_is_retried_and_a_lasting_one_reported():
    down = module.requests.ConnectionError(f"host … {KEY}")
    c, _ = fm(down, Response(None, 503), rows({"date": "2026-12-18", "closingPrice": 1}))
    assert len(c.prices("PETR4")) == 1
    c, _ = fm(down, down, retries=1)
    with pytest.raises(FullmereError, match="not reached") as e:
        c.prices("PETR4")
    assert KEY not in str(e.value)


def test_wrong_arguments_are_refused_before_asking():
    c, s = fm()
    for call in (lambda: c.prices("PETR4", start="soon"), lambda: c.fundamentals("PETR4", "weekly"),
                 lambda: c.data("x", kind="lake", where={"a": "1,2"}), lambda: c.prices(["PETR4"], ohlcv=True)):
        with pytest.raises(RequestError):
            call()
    assert not s.calls


def test_an_empty_answer_is_an_empty_frame():
    c, _ = fm(rows(), rows(), rows())
    assert c.prices("PETR4").empty and c.search("zzz").empty and c.dividends("PETR4").empty


def test_the_module_shares_one_client(monkeypatch):
    monkeypatch.setattr(fullmere, "_shared", None)
    assert fullmere.prices.__self__ is fullmere.latest.__self__ and "prices" in dir(fullmere)
    with pytest.raises(AttributeError):
        fullmere.nothing


SPEC = Path(os.environ.get("FULLMERE_OPENAPI", ""))


@pytest.mark.skipif(not SPEC.is_file(), reason="FULLMERE_OPENAPI: the path of the API's OpenAPI document")
def test_every_parameter_sent_is_one_the_api_takes():
    paths = json.loads(SPEC.read_text(encoding="utf-8"))["paths"]
    known = lambda p: {q["name"] for q in paths[p]["get"]["parameters"]}
    empty = lambda: rows(missing=[])
    c, s = fm(*[empty() for _ in range(7)])
    c.prices("PETR4", "2026-01-01", "2026-01-02", market="BR"); c.prices("PETR4", ohlcv=True); c.prices(["PETR4"], market="BR")
    c.index("IBOV", "2026-01-01"); c.search("x"); c.latest("PETR4")
    c.data("dividend", "PETR4", "2026-01-01", "2026-01-02", kind="event", where={"a": 1}, fields=["a"], sort="a", order="asc", latest=True, market="BR")
    for url, params, _ in s.calls:
        path = re.sub(r"^/prices/(?!batch)[^/]+", "/prices/{tickerSymbol}", url.split("/v1")[1])
        path = re.sub(r"^/indexes/[^/]+", "/indexes/{index}", path)
        assert set(params) <= known(path), (path, set(params) - known(path))


@pytest.mark.skipif(not SPEC.is_file(), reason="FULLMERE_OPENAPI: the path of the API's OpenAPI document")
def test_every_dataset_a_shortcut_asks_for_is_one_the_api_names():
    text = SPEC.read_text(encoding="utf-8")
    c, s = fm(*[rows(missing=[]) for _ in range(3)])
    c.fundamentals("PETR4"); c.fundamentals("PETR4", "annual"); c.dividends("PETR4")
    asked = {params["tags"] for _, params, _ in s.calls}
    assert len(asked) == 3 and all(re.search(rf"\b{tag}\b", text) for tag in asked), asked


def test_where_keeps_a_comma_followed_by_a_space():
    from fullmere.client import _where

    assert _where({"sector": "Oil, Gas and Biofuels"}) == "sector:Oil, Gas and Biofuels"
    assert _where({"sector": ["Oil, Gas and Biofuels", "Utilities"]}) == "sector:Oil, Gas and Biofuels|Utilities"


def test_where_refuses_a_comma_that_would_start_a_filter():
    import pytest
    from fullmere.client import RequestError, _where

    with pytest.raises(RequestError):
        _where({"sector": "a,b:c"})
