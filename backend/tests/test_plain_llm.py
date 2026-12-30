from pathlib import Path

import pytest

from satweather import plain_llm as pl
from satweather.emwin import normalize, parse_name

FIX = Path(__file__).parent / "fixtures" / "emwin"


def _text(glob: str) -> str:
    f = next(FIX.glob(glob))
    return normalize(f.read_bytes(), parse_name(f.name))


def _answer(text: str, glossary: list | None = None) -> dict:
    return {"sections": [{"title": "What's happening", "text": text}], "glossary": glossary or []}


SRC = """* WHAT...Moderate flooding. Gusts of 80 to 90 mph, hail up to 1.00 inch.
* WHEN...Until 115 AM PST Wednesday, worst between 9 and 11 PM.
* ADDITIONAL DETAILS...
  - The river will rise to 11.0 feet. Wind chills to 20 below zero. One half inch of ice.
"""


@pytest.mark.parametrize("glob", ["*-FFWEPZTX.txt", "*-SVREPZTX.txt", "*-TOREPZTX.txt", "*-NPWJAXFL.txt",
                                  "*-FLSEPZTX.txt", "*-MWWSJUPR.txt", "*-CFWALUAK.txt"])
def test_clean_strips_codes_and_keeps_the_text(glob):
    raw = _text(glob)
    s = pl.clean(raw)
    assert "LAT...LON" not in s and "TIME...MOT" not in s and "$$" not in s
    assert not pl._VTEC.search(s) and not pl._UGC.search(s)
    assert "National Weather Service" in s and len(s) > 300
    # The bulletin itself always passes its own check.
    assert pl.validate(_answer(s), s) is None


def test_clean_spells_out_utc():
    assert pl.clean("Valid 300234Z - 300919Z") == "Valid 02:34 UTC on the 30th - 09:19 UTC on the 30th"


@pytest.mark.parametrize("ok", [
    "Until 1:15 a.m. PST Wednesday, with gusts of 80 to 90 mph.",
    "Worst from 9 PM to 11 PM. Hail up to 1 inch across.",
    "The river will reach 11 feet. It could feel like -20. 0.5 inches of ice. One of the worst floods.",
])
def test_faithful_rewordings_pass(ok):
    assert pl.validate(_answer(ok), SRC) is None


@pytest.mark.parametrize("bad,figure", [
    ("Until 1:15 PM Wednesday.", "1:15 PM"),
    ("Until 2:15 AM Wednesday.", "2:15 AM"),
    ("The river will reach 11.5 feet.", "11.5"),
    ("Gusts of 129 to 145 km/h.", "129"),
    ("It could feel like 20 or -11.", "-11"),
    ("Water could be twelve feet deep.", "12"),
])
def test_figures_not_in_the_bulletin_are_rejected(bad, figure):
    assert figure in pl.validate(_answer(bad), SRC)
    assert figure in pl.validate(_answer("Flooding.", [{"term": "t", "meaning": bad}]), SRC)


def test_list_numbers_are_not_figures():
    assert pl.validate(_answer("Affected:\n1. The river\n2. Gusts of 90 mph"), SRC) is None
    assert pl.validate(_answer("In all four coastal areas."), SRC) is None
    assert pl.validate(_answer("Four feet deep."), SRC) == 'figures not in the bulletin: 4 (in "What\'s happening")'
    assert pl.validate(_answer("Call 511."), "Roads: dial 5 1 1.") is None


def test_utc_spellings_match():
    src = "Rain through 09z, then 1200Z to 1800 UTC."
    assert pl.validate(_answer("Rain until 09:00 UTC, then 12:00 to 18:00 UTC."), src) is None
    assert pl.validate(_answer("Rain until 10:00 UTC."), src)


@pytest.mark.parametrize("bad", [[], {"sections": []}, {"sections": [{"title": "x", "text": " "}]},
                                 {"sections": [{"text": "x"}]}, {**_answer("x"), "glossary": ["term"]}])
def test_bad_shapes_are_rejected(bad):
    assert pl.validate(bad, SRC).startswith("invalid")


def test_offered():
    assert pl.offered("FLS", "FLSMTR", "Flood Statement")
    assert pl.offered("FFG", "FFGMPD", "x") and not pl.offered("FFG", "FFGJGA", "x")
    assert not pl.offered("SAH", "SAHOURLY", "x")
    assert not pl.offered("MWW", "MWWAFC", "word " * 3000)
