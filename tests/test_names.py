from datetime import date

import pandas as pd

from earnings_signal import names, prices


def pages(*rows):
    table = pd.DataFrame(rows, columns=["ticker", "name", "cik", "listed_on"])
    return table.astype({"listed_on": "datetime64[us]"})


def signs(table, known, first=date(2010, 1, 1), last=date(2020, 1, 1)):
    ranges = dict.fromkeys(table["ticker"], (first, last))
    found = names.differences(table, known, ranges)
    return list(zip(found["ticker"], found["sign"], strict=True))


def test_same_company_written_differently():
    assert names.same_name("Bard (C.R.) Inc.", "C.R. Bard Inc")
    assert names.same_name("Abiomed|ABIOMED Inc", "Abiomed Inc")
    assert not names.same_name("LSI Corporation", "Life Storage Inc")
    # Words such as "American" or "Energy" prove nothing.
    assert not names.same_name("American Energy Corp", "American Resources Corp")
    assert names.same_name("United Technologies", "United Technologies Corp")
    assert not names.same_name("Coach Inc.", "")


def test_another_name_is_reported_only_when_its_prices_are_used():
    table = pages(("XYZ", "Old Motors", None, "2012-01-01"))
    assert signs(table, {"XYZ": ["Young Biotech"]}) == [("XYZ", "name")]
    # The later company was not listed yet: the member simply has no price.
    assert signs(table, {"XYZ": ["Young Biotech"]}, first=date(2015, 1, 1)) == []


def test_every_holder_of_a_ticker_must_match():
    table = pages(("XYZ", "Old Motors", None, "2012-01-01"))
    assert signs(table, {"XYZ": ["Old Motors Inc", "Young Biotech"]}) == [("XYZ", "name")]


def test_buyer_that_takes_the_name_it_bought_is_reported():
    table = pages(
        ("XYZ", "Old Motors", "0000000001", "2015-01-01"),
        ("XYZ", "Old Motors", "0000000002", "2016-01-01"),
    )
    assert signs(table, {"XYZ": ["Old Motors Ltd"]}) == [("XYZ", "identifier")]


def test_prices_already_dropped_are_not_reported(monkeypatch):
    monkeypatch.setattr(prices, "WRONG_COMPANY", {"XYZ": None, "ABC": "2015-06-01"})
    table = pages(
        ("XYZ", "Old Motors", None, "2012-01-01"),
        ("ABC", "Old Foods", None, "2015-07-01"),
        ("ABC", "New Foods", None, "2016-01-01"),
    )
    assert signs(table, {"XYZ": ["Young Biotech"], "ABC": ["New Foods Inc"]}) == []
