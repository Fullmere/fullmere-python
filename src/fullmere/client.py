"""The client: one method per kind of question, every answer a pandas DataFrame.

Column names are the API's own (`closingPrice`, `dividendFactor`…), so the documentation of the API is the documentation
of the frames. What an answer says about itself (sources, the last day the plan is served) is in `df.attrs`.
"""
from __future__ import annotations

import os
import time
import warnings
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Iterator, Mapping, Sequence
from urllib.parse import quote

import pandas as pd
import requests

from . import _calendar as cal
from .errors import AuthError, EmbargoWarning, FullmereError, NotFoundError, PlanError, RateLimitError, RequestError

DEFAULT_BASE_URL = "https://api.fullmere.com"
KEY_ENV = "FULLMERE_API_KEY"
URL_ENV = "FULLMERE_BASE_URL"
PAGE = 5_000            # rows asked per request (the API takes up to 10,000)
MAX_WAIT = 65           # a per-minute limit is waited out; a longer wait (the daily quota) is the caller's to decide
RETRY_STATUS = {502, 503, 504}

Day = str | date | datetime | None


def _day(value: Day, name: str) -> str | None:
    """`YYYY-MM-DD` of a date, or of text pandas reads as one."""
    if value is None:
        return None
    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    except (ValueError, TypeError) as err:
        raise RequestError(f"{name}: {value!r} is not a date (use YYYY-MM-DD)") from err


def _list(value: str | Iterable[str] | None) -> str | None:
    if value is None:
        return None
    return value if isinstance(value, str) else ",".join(str(v) for v in value)


def _where(where: Mapping[str, Any] | None) -> str | None:
    """{"year": 2026, "amount": ">=1000", "status": ["a", "b"]} as the API's `attribute` filter."""
    if not where:
        return None
    parts = []
    for key, value in where.items():
        text = "|".join(str(v) for v in value) if isinstance(value, (list, tuple, set)) else str(value)
        if "," in text:
            # The API reads a comma followed by a space and no colon as part of the value ("Oil, Gas and Biofuels").
            for piece in text.split(",")[1:]:
                if not piece.startswith(" ") or ":" in piece or not piece.strip():
                    raise RequestError(f"where[{key!r}]: a comma in a value must be followed by a space (\"Oil, Gas\"), not start a new filter")
        parts.append(f"{key}:{text}")
    return ",".join(parts)


class Fullmere:
    """The Fullmere API.

    >>> client = Fullmere()                   # the key comes from the FULLMERE_API_KEY environment variable
    >>> client.prices("PETR4", start="2026-01-01")
    """

    def __init__(self, api_key: str | None = None, *, base_url: str | None = None, timeout: float = 60, retries: int = 3,
                 session: requests.Session | None = None):
        self._key = api_key or os.environ.get(KEY_ENV) or None
        self.base_url = (base_url or os.environ.get(URL_ENV) or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self._session = session or requests.Session()
        self._kinds: dict[str, str] = {}      # dataset -> its kind, so it is asked once

    def __repr__(self) -> str:                      # never the key
        return f"Fullmere(base_url={self.base_url!r}, key={'set' if self._key else 'missing'})"

    # ── requests ───────────────────────────────────────────────────────────────────────────────────────────────────────

    def get(self, path: str, **params: Any) -> dict:
        """The JSON of any route, e.g. `get("/tags/dividend")`: for what has no method of its own."""
        url = f"{self.base_url}/v1/{path.strip('/')}"
        params = {k: v for k, v in params.items() if v is not None}
        headers = {"Accept": "application/json", "User-Agent": "fullmere-python"}
        if self._key:
            headers["Authorization"] = f"Bearer {self._key}"
        for attempt in range(self.retries + 1):
            last = attempt == self.retries
            try:
                res = self._session.get(url, params=params, headers=headers, timeout=self.timeout)
            except requests.RequestException as err:
                if last:
                    raise FullmereError(f"the API was not reached: {type(err).__name__}") from None
                time.sleep(2 ** attempt)
                continue
            if res.status_code == 429:
                wait = int(res.headers["Retry-After"]) if res.headers.get("Retry-After", "").isdigit() else 2 ** attempt
                if last or wait > MAX_WAIT:
                    raise RateLimitError(self._message(res), 429, wait)
                time.sleep(wait)
                continue
            if res.status_code in RETRY_STATUS and not last:
                time.sleep(2 ** attempt)
                continue
            if res.status_code >= 400:
                raise self._error(res)
            return res.json()
        raise FullmereError("no answer")            # unreachable: the last attempt returns or raises

    @staticmethod
    def _message(res: requests.Response) -> str:
        try:
            return str(res.json()["error"])
        except (ValueError, KeyError, TypeError):
            return f"HTTP {res.status_code}"

    def _error(self, res: requests.Response) -> FullmereError:
        text = self._message(res)
        if res.status_code == 401:
            return AuthError(text if self._key else f"no API key: pass Fullmere(\"…\") or set {KEY_ENV}", 401)
        kind = {400: RequestError, 403: PlanError, 404: NotFoundError}.get(res.status_code, FullmereError)
        return kind(text, res.status_code)

    def _pages(self, path: str, limit: int | None, params: dict) -> Iterator[dict]:
        """The pages of a list route, until `limit` rows (None: all of them)."""
        left, offset = limit, 0
        while left is None or left > 0:
            size = PAGE if left is None else min(PAGE, left)
            page = self.get(path, **params, limit=size, offset=offset)
            yield page
            got = len(page.get("data") or [])
            following = page.get("next")
            if not got or following is None or got < size:
                return
            offset = following
            left = None if left is None else left - got

    # ── answers ────────────────────────────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _frame(rows: list[dict], page: Mapping[str, Any], *, by_date: bool = True) -> pd.DataFrame:
        df = pd.DataFrame(rows)
        if "date" in df:
            df["date"] = pd.to_datetime(df["date"])
            if by_date:
                df = df.set_index("date").sort_index(kind="stable")
        if page.get("source"):
            df.attrs["source"] = page["source"]
        currency = page.get("currency") or page.get("currencies")      # of a price; {ticker: currency} of several
        if currency:
            df.attrs["currency"] = currency
        embargo = page.get("embargo") or {}
        if embargo.get("applies"):
            first, last = embargo.get("availableFromDate"), embargo.get("availableUntilDate")
            df.attrs.update({k: v for k, v in (("available_from", first), ("available_until", last)) if v})
            warnings.warn(f"your plan is served this dataset {f'from {first} on' if first else f'up to {last}'}", EmbargoWarning, stacklevel=3)
        return df

    def prices(self, ticker: str | Sequence[str], start: Day = None, end: Day = None, *, adjust: str = "total",
               ohlcv: bool = False, market: str | None = None, limit: int | None = None) -> pd.DataFrame:
        """Daily closes, oldest first. One ticker: a row a day, every column. Several: a column per ticker.

        adjust: "total" (splits and dividends), "splits", or "none" (as traded).
        """
        params = {"startDate": _day(start, "start"), "endDate": _day(end, "end"), "adjustment": adjust, "market": market}
        if isinstance(ticker, str):
            pages = list(self._pages(f"prices/{quote(ticker, safe='')}/{'ohlcv' if ohlcv else 'close'}", limit, params))
            return self._frame([r for p in pages for r in p["data"]], pages[0] if pages else {})
        if ohlcv:
            raise RequestError("ohlcv: ask one ticker at a time")
        pages = list(self._pages("prices/batch/close", limit, {**params, "tickerSymbols": _list(ticker)}))
        df = self._frame([{"date": r["date"], **r["closingPrice"]} for p in pages for r in p["data"]], pages[0] if pages else {})
        missing = pages[0].get("missing") if pages else None
        if missing:
            warnings.warn(f"no prices for {', '.join(missing)}", stacklevel=2)
        return df

    def latest(self, ticker: str | Sequence[str], *, market: str | None = None) -> pd.DataFrame:
        """The last close of one or more tickers, a row each."""
        page = self.get("prices/batch/latest", tickerSymbols=_list(ticker), market=market)
        df = self._frame([{k: v for k, v in r.items() if k not in ("adjustmentReference", "_links")} for r in page["data"]], page, by_date=False)
        return df.set_index("tickerSymbol") if len(df) else df

    def index(self, code: str, start: Day = None, end: Day = None, *, limit: int | None = None) -> pd.DataFrame:
        """Daily closes of a market index (IBOV, IFIX…), oldest first."""
        pages = list(self._pages(f"indexes/{quote(code, safe='')}/close", limit, {"startDate": _day(start, "start"), "endDate": _day(end, "end")}))
        return self._frame([r for p in pages for r in p["data"]], pages[0] if pages else {})

    def data(self, dataset: str | Sequence[str], entity: str | Sequence[str] | None = None, start: Day = None, end: Day = None, *,
             kind: str | None = None, where: Mapping[str, Any] | None = None, fields: Sequence[str] | None = None,
             sort: str | None = None, order: str | None = None, latest: bool | None = None, market: str | None = None,
             limit: int | None = 1_000, **params: Any) -> pd.DataFrame:
        """Rows of any dataset (`datasets()` lists them). The attributes of a row are columns of the frame.

        kind    what the dataset is; found out from its description when left out
        where   filters on attributes: {"year": 2026}, {"amount": ">=1000"}, {"assetCode": ["VALE3", "PETR4"]}
        limit   the most rows to read, newest first unless order="asc"; None reads every row
        """
        first = (dataset if isinstance(dataset, str) else dataset[0]).split(",")[0]
        if kind is None:
            if first not in self._kinds:
                self._kinds[first] = self.describe(first)["role"]
            kind = self._kinds[first]
        query = {"tags": _list(dataset), "kind": kind, "entity": _list(entity), "startDate": _day(start, "start"),
                 "endDate": _day(end, "end"), "attribute": _where(where), "fields": _list(fields), "sort": sort, "order": order,
                 "latest": "true" if latest else None, "market": market, **params}
        pages = list(self._pages("data", limit, query))
        rows = []
        for page in pages:
            for r in page["data"]:
                attributes = r.get("attributes") or {}
                row = {k: v for k, v in r.items() if k not in ("attributes", "tags", "_links") and k not in attributes and v is not None}
                rows.append({**row, **attributes})
        # an explicit order is the answer (a ranking): it is kept, with the date as a column
        return self._frame(rows, pages[0] if pages else {}, by_date=not (sort or order))

    def dividends(self, ticker: str, start: Day = None, end: Day = None) -> pd.DataFrame:
        """Dividends and interest on equity by ex-date: `cashPerShare` is the cash per share."""
        return self.data("dividend", ticker, start, end, kind="event", limit=None)

    def calendar(self, start: Day = None, end: Day = None, *, country: str | Sequence[str] = "BR",
                 kind: str | Sequence[str] | None = None, ticker: str | None = None) -> pd.DataFrame:
        """The days ahead, oldest first, a row for each thing that happens on one. Read from the API on every call, so a date
        that moves is right the next time you ask.

        start, end  today and 30 days later when left out (a year later with a ticker); past days work too
        country     "BR", "US", "EU" (the euro area), "GB", or several. Companies' dates are of Brazil and the US
        kind        "statistics" (inflation, GDP, jobs, interest rates), "results", "dividends", "holidays", or several; all of
                    them when left out
        ticker      only the results and dividends of this company or fund

        `event` says what the day is: release, results, record (the last day to hold the share), ex (the first day without the
        payout), payment, or holiday. `statistic` is a short code that does not change (ipca, gdp). `status` of results is confirmed (the company set the day), estimated (by us) or released.
        """
        kinds = [k.strip() for k in (_list(kind) or ("results,dividends" if ticker else ",".join(cal.KINDS))).split(",")]
        if wrong := [k for k in kinds if k not in cal.KINDS]:
            raise RequestError(f"kind: {wrong[0]!r} is not one of {', '.join(cal.KINDS)}")
        countries = [c.strip().upper() for c in (_list(country) or "BR").split(",")]
        today = date.today()
        first = _day(start, "start") or today.isoformat()
        last = _day(end, "end") or (date.fromisoformat(first) + timedelta(days=365 if ticker else 30)).isoformat()
        if last < first:
            raise RequestError(f"end: {last} is before start ({first})")
        held: dict[str, str] = {}

        def read(dataset: str, begin: str = first, stop: str = last, **query: Any) -> list[dict]:
            pages = list(self._pages("data", None, {"kind": "event", "tags": dataset, "startDate": begin, "endDate": stop,
                                                    "order": "asc", **query}))
            embargo = (pages[0].get("embargo") if pages else None) or {}
            if embargo.get("applies"):
                held[dataset] = str(embargo.get("availableUntilDate"))
            return [r for p in pages for r in p["data"]]

        days: list[dict] = []
        places = "|".join(countries)
        if "holidays" in kinds:
            days += cal.holiday_days(read("holiday", attribute=f"country:{places}"))
        if "statistics" in kinds:
            days += cal.release_days(read("statistics_release", attribute=f"country:{places}"))
        for place in countries:
            market = cal.COMPANY_MARKETS.get(place)
            if market and "results" in kinds:
                if place == "BR":
                    results = read("earnings_calendar", market=market, entity=ticker)
                else:                   # only estimates, and one whose day has passed says nothing
                    ahead = max(first, today.isoformat())
                    results = read("earnings_estimate", ahead, market=market, entity=ticker) if ahead <= last else []
                days += cal.result_days(results, place, ticker)
            if market and "dividends" in kinds:
                back = (date.fromisoformat(first) - timedelta(days=cal.PAID_WITHIN)).isoformat()
                on = (date.fromisoformat(last) + timedelta(days=10)).isoformat()      # a record date comes before its ex-date
                days += cal.dividend_days(read("dividend", back, on, market=market, entity=ticker,
                                               fields="recordDate,paymentDate,dividendType,components,currency,status"), place)
        days = [d for d in days if d["date"] and first <= d["date"] <= last]
        days.sort(key=lambda d: (d["date"], cal.EVENTS.index(d["event"]), d.get("time") or "", d.get("ticker") or ""))
        df = pd.DataFrame(days, columns=cal.COLUMNS)
        df["date"] = pd.to_datetime(df["date"])
        if held:
            df.attrs["available_until"] = held
            warnings.warn(f"your plan does not have every date of this calendar: {', '.join(f'{k} up to {v}' for k, v in held.items())}",
                          EmbargoWarning, stacklevel=2)
        return df.set_index("date")

    def fundamentals(self, ticker: str, period: str = "ltm", *, limit: int | None = None) -> pd.DataFrame:
        """Statement figures and ratios of a company. period: "ltm" (last twelve months) or "annual"."""
        datasets = {"ltm": "indicators_last_twelve_months", "annual": "indicators_annual"}
        if period not in datasets:
            raise RequestError('period: "ltm" or "annual"')
        return self.data(datasets[period], ticker, kind="context", limit=limit)

    def search(self, text: str, *, limit: int = 20) -> pd.DataFrame:
        """Tickers by code, name, former name or former code."""
        return pd.DataFrame([{k: v for k, v in r.items() if k != "_links"} for r in self.get("search", query=text, limit=limit)["data"]])

    def datasets(self) -> pd.DataFrame:
        """Every dataset the key can read: its name and what it holds."""
        rows = [r for p in self._pages("tags", None, {}) for r in p["data"] if r["role"] in ("context", "event", "record", "lake")]
        return pd.DataFrame(rows)[["name", "role", "description"]].sort_values("name", ignore_index=True)

    def describe(self, dataset: str) -> dict:
        """What a dataset holds: its attributes, what each value means, an example query."""
        return self.get(f"tags/{quote(dataset, safe='')}")
