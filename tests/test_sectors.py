import pandas as pd

from earnings_signal import sectors

OLD_PAGE = """Intro
{|  class="wikitable sortable"
! [[Ticker symbol]] !! Company !! [[SEC filing]]s !! GICS Sector
|-
|\t{{NyseSymbol|MMM}}\t||\t[[3M Co]]\t||\t[http://www.sec.gov/x?CIK=MMM reports]\t||\tIndustrials     || [[Maplewood]]
|-
|\t{{NyseSymbol|BRKb}}\t||\t[[Berkshire Hathaway ]]\t||\t[http://www.sec.gov/x reports]\t||\tFinancials || [[Omaha]]
|-
|\t{{NasdaqSymbol|CMG}}\t||\t[[Chipotle]]\t||\t[http://www.sec.gov/x reports]\t||\tConsumer Services|| [[Denver]]
|}
{| other table
|-
|{{NyseSymbol|ZZZ}} || Energy
|}"""
NEW_PAGE = """{| class="wikitable sortable" id="constituents"
|- class="is-sticky"
![[Ticker symbol|Symbol]]
! Security !! GICS Sector
|-
|{{NyseSymbol|BRK.B}}
|[[Berkshire Hathaway]]|| Financials || Multi-Sector Holdings || [[Omaha]] || 2010-02-16 || 0001067983 || 1839
|}"""


def test_pages_of_all_ages_are_read():
    # An unknown sector name is left out rather than guessed.
    assert sectors.parse_page(OLD_PAGE) == {
        "MMM": ("Industrials", None, "3M Co"),
        "BRK-B": ("Financials", None, "Berkshire Hathaway"),
    }
    assert sectors.parse_page(NEW_PAGE) == {
        "BRK-B": ("Financials", "0001067983", "Berkshire Hathaway")
    }


def listed(*rows):
    table = pd.DataFrame(rows, columns=["ticker", "sector", "cik", "listed_on"])
    return table.astype({"listed_on": "datetime64[us]"})


def test_sector_is_the_one_known_on_the_day_of_the_call():
    table = listed(
        ("GOOGL", "Information Technology", None, "2018-07-01"),
        ("GOOGL", "Communication Services", None, "2018-10-01"),
        ("NEW", "Energy", None, "2018-10-01"),
    )
    calls = pd.DataFrame(
        {
            "ticker": ["GOOGL", "GOOGL", "NEW", "NEW", "GOOGL"],
            "session": pd.to_datetime(
                ["2018-10-25", "2018-09-30", "2018-08-01", "2017-01-01", "2020-06-01"]
            ),
        },
        index=[7, 3, 5, 1, 9],
    )
    found = sectors.assign(calls, table)
    assert found.loc[[7, 3, 5]].tolist() == [
        "Communication Services",
        "Information Technology",
        "Energy",
    ]
    assert found.loc[[1, 9]].isna().all()  # too far from any version


def test_renamed_company_is_found_under_its_later_ticker():
    table = listed(
        ("BLL", "Materials", None, "2012-01-01"),
        ("BLL", "Materials", "0000009389", "2015-01-01"),
        ("BALL", "Materials", "0000009389", "2022-07-01"),
    )
    named = sectors.add_other_names(table)
    assert ((named["ticker"] == "BALL") & (named["listed_on"] == "2012-01-01")).any()
