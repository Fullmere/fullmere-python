"""Rows of the API into days of a calendar: what `Fullmere.calendar` puts together."""
from __future__ import annotations

from typing import Any, Iterable, Iterator, Mapping

KINDS = ("statistics", "results", "dividends", "holidays")
COMPANY_MARKETS = {"BR": "BR", "US": "NA"}       # the countries with company dates, and the market their rows are under
PAID_WITHIN = 400                                # days: a payout still to be paid may have gone ex this long ago
COLUMNS = ["date", "event", "country", "ticker", "title", "statistic", "time", "timeZone", "period", "status", "amount", "currency"]
# the order of a day
EVENTS = ("holiday", "release", "results", "record", "ex", "payment")

Row = Mapping[str, Any]


def _day(value: Any) -> str | None:
    return value[:10] if isinstance(value, str) and len(value) >= 10 else None


def payments(amount: float | None, attributes: Row) -> list[tuple[str, float | None, str | None]]:
    """(day, amount, type) of each day a payout is paid on. One paid in parts names each part, and a day is paid the sum of
    its own. The parts are read as shares of `amount`, so an amount adjusted for splits stays right."""
    kind = attributes.get("dividendType")
    parts = attributes.get("components") or []
    whole = sum(p.get("rate") or 0 for p in parts)
    if amount is not None and whole > 0 and all(p.get("rate") is not None and _day(p.get("paymentDate")) for p in parts):
        by: dict[str, list] = {}
        for p in parts:
            by.setdefault(_day(p["paymentDate"]) or "", []).append(p)
        out = []
        for day, paid in sorted(by.items()):
            kinds = {p.get("dividendType") for p in paid}
            out.append((day, round(amount * sum(p["rate"] for p in paid) / whole, 8), kinds.pop() if len(kinds) == 1 else "mixed"))
        return out
    day = _day(attributes.get("paymentDate"))
    return [(day, amount, kind)] if day else []


def dividend_days(rows: Iterable[Row], country: str) -> Iterator[dict]:
    """Up to three kinds of day a payout has: the record date (the last day to hold the share), the ex-date (the first day a
    buyer no longer gets it) and each day it is paid."""
    for r in rows:
        a, amount = r.get("attributes") or {}, r.get("cashPerShare")
        base = {"country": country, "ticker": r["entity"], "currency": a.get("currency")}
        projected = "estimated" if a.get("status") == "announced" else None
        for event, day, status in (("record", _day(a.get("recordDate")), None), ("ex", _day(r["date"]), projected)):
            if day:
                yield {**base, "date": day, "event": event, "title": a.get("dividendType"), "amount": amount, "status": status}
        for day, paid, kind in payments(amount, a):
            yield {**base, "date": day, "event": "payment", "title": kind, "amount": paid}


def result_days(rows: Iterable[Row], country: str, ticker: str | None) -> Iterator[dict]:
    """The day a company reports. `status`: confirmed (the company announced the day), estimated (our estimate from its usual
    timing) or released (the results are out). A row without one is an estimate."""
    for r in rows:
        a = r.get("attributes") or {}
        yield {"date": _day(r["date"]), "event": "results", "country": country, "ticker": ticker or a.get("tickerSymbol"),
               "title": a.get("document") or a.get("documentType"), "status": a.get("status") or "estimated",
               "period": a.get("periodEndDate") or a.get("nextPeriodEndDate")}


def release_days(rows: Iterable[Row]) -> Iterator[dict]:
    for r in rows:
        a = r.get("attributes") or {}
        yield {"date": _day(r["date"]), "event": "release", "country": a.get("country"), "title": a.get("name"),
               "statistic": a.get("statistic"), "time": a.get("releaseTime"), "timeZone": a.get("timeZone"), "period": a.get("referencePeriod"),
               "status": a.get("dateStatus")}


def holiday_days(rows: Iterable[Row]) -> Iterator[dict]:
    for r in rows:
        a = r.get("attributes") or {}
        yield {"date": _day(r["date"]), "event": "holiday", "country": a.get("country"), "title": a.get("name"), "status": a.get("kind")}
