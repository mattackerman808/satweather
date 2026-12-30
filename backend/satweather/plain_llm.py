"""Warnings, watches, advisories and mesoscale discussions in plain English
(run through llm.cached, like the AFD rewrite in forecast_llm.py).

People act on these, so the check is stricter than the forecast's: every
figure and clock time in the answer must be in the bulletin (`figures`), or
the answer is thrown away. The codes around the text (zone numbers, VTEC,
polygon coordinates) are removed first (`clean`): the reader doesn't need
them, and a wrong number must not pass because it matches one of them.
"""

from __future__ import annotations

import re

# Part of every cache key: bump it when the prompt changes.
PROMPT_VERSION = 1

# Prose bulletins about a hazard. Tables and coded products are not here.
_NNN = frozenset("""TOR SVR SVS FFW FFS FLW FLS SMW MWS EWW SQW DSW TSU WCN SEL FFA
                    WSW NPW CFW MWW RFW FWW AWW SPS HWO AQA""".split())
_AWIPS = ("SWOMCD", "FFGMPD")
# Longer ones (a marine bulletin for 20-odd zones) don't fit in one answer.
MAX_CHARS = 10_000

_UGC = re.compile(r"^[A-Z]{2}[CZ](?:\d{3}|ALL)[A-Z0-9>\-\n]*?\d{6}-[ ]*$", re.M)
_VTEC = re.compile(r"^/[A-Z0-9.\-]+/[ ]*$", re.M)
_COORDS = re.compile(r"^(?:LAT\.\.\.LON|TIME\.\.\.MOT\.\.\.LOC)[^\n]*(?:\n[ ]*\d[\d ]*$)*", re.M)
_DDHHMMZ = re.compile(r"\b(\d\d)([01]\d|2[0-3])([0-5]\d)Z\b")


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def clean(raw: str) -> str:
    """The bulletin without its codes: WMO header, AWIPS id, UGC and VTEC
    lines, polygon and storm-motion coordinates, segment separators."""
    s = re.sub(r"\A\s*(?:\d{3}\s*\n)?[A-Z]{4}\d\d [A-Z]{4} \d{6}[^\n]*\n(?:[A-Z0-9]{4,6}[ ]*\n)?", "", raw)
    for rx in (_UGC, _VTEC, _COORDS):
        s = rx.sub("", s)
    s = _DDHHMMZ.sub(lambda m: f"{m[2]}:{m[3]} UTC on the {_ordinal(int(m[1]))}", s)
    s = re.sub(r"^(?:&&|\$\$)[ ]*$", "", s, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def offered(nnn: str, awips: str, raw: str) -> bool:
    return (nnn in _NNN or awips in _AWIPS) and len(clean(raw)) <= MAX_CHARS


SYSTEM = """You rewrite a National Weather Service bulletin in plain English for the public, on a weather website.
People decide what to do from it, so it must say exactly what the bulletin says:
- Add nothing: no advice, places, causes, times or certainty that the bulletin doesn't contain. Leave out nothing that
  matters: the hazard, where, when, the impacts, and every instruction for staying safe.
- Keep the strength of the wording. "Life-threatening", "destructive", "is occurring" and "is possible" stay as strong,
  or as uncertain, as written. Never confuse a warning, a watch and an advisory.
- Copy every number, date and clock time from the bulletin, as digits, with its unit. Never convert units or time zones,
  never do arithmetic. Write clock times like "1:15 AM PST", and times marked Z as UTC ("09Z" is "09:00 UTC").
- Never count things yourself ("four areas") and don't number lists; start list lines with "- ".
- Use short sentences and everyday words, in normal capitalization. Explain or replace jargon and abbreviations.
- If the bulletin has separate parts for different areas, say which area each hazard, time and instruction is for.
- Leave out web addresses, office signatures and notes about when the next statement comes.
Give each section a short plain title, in this order, skipping any the bulletin has nothing for: "What's happening",
"Where", "When", "What it could do", "What to do", "More detail".
A "Mesoscale Discussion" or "Mesoscale Precipitation Discussion" is forecasters writing to each other. Say what each
point means for the weather people will see, not how the atmosphere does it: "a fast-moving disturbance is coming ashore",
never "a shortwave in quasi-zonal flow"; "there is little energy for thunderstorms", never "CAPE is 100 J/kg". Leave out
technical measurements (CAPE, precipitable water, pressure levels, upper winds) and say what they add up to. Technical
terms belong only in the glossary, never in the sections. Never say how sure the forecasters are unless they say so
themselves: agreement between computer models is not confidence.
Put technical terms the bulletin uses in the glossary, explained in words only: no digits, no temperatures (an empty list if there are none).
Answer with one JSON object and nothing else:
{"sections": [{"title": "...", "text": "..."}], "glossary": [{"term": "...", "meaning": "..."}]}"""


_WORDS = {w: n for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), 1)} | {
    "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90}
_WORD = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.I)
_CLOCK = r"(\d{1,2}?):?([0-5]\d)?"
_RANGE_TIME = re.compile(rf"(?<![\d.]){_CLOCK}\s*(?:to|and|or|until|through|-)\s*(?=\d{{1,2}}:?(?:[0-5]\d)?\s*[AP]\.?M\b)",
                         re.I)
_TIME = re.compile(rf"(?<![\d.]){_CLOCK}\s*([AP])\.?M\b\.?", re.I)
_BELOW = re.compile(r"(?:(\d+)\s*(?:to|-)\s*)?(\d+)(?:\s*degrees)?\s+below(?:\s+zero)?\b", re.I)
_FRACTION = re.compile(r"(?:(\d+)[ -])?\b([1-9])/([248])\b(?!/)")
_AREA_COUNT = re.compile(r"\b(?:" + "|".join(_WORDS) + r")\s+(?:[a-z]+\s+){0,2}(?:areas|zones|regions|parts)\b", re.I)
_LIST_NO = re.compile(r"^\s*\d{1,2}[.)]\s+", re.M)
_NUMBER = re.compile(r"((?<![\w.)])-)?(\d[\d,]*(?:\.\d+)?|\.\d+)")


def figures(s: str, source: bool = False) -> set[str]:
    """Every figure in `s` in one spelling, so "115 AM" and "1:15 a.m.", or
    "1.00 inch" and "1 inch", compare equal. Clock times keep their AM/PM.
    `source` also takes in what a faithful rewrite may write differently
    (number words, the first time of "9 to 11 PM")."""
    out: set[str] = set()
    s = re.sub(r"\b\d(?: \d){2}\b", lambda m: m[0].replace(" ", ""), s)  # "dial 5 1 1"
    if not source:  # "for these four areas": counting the bulletin's parts, not weather
        s = _AREA_COUNT.sub(" ", s)

    def clock(h: str, m: str | None, ap: str) -> None:
        out.add(f"{int(h)}:{m or '00'} {ap.upper()}M")

    def num(x: str, neg: bool = False) -> None:
        out.add(("-" if neg else "") + f"{float(x.replace(',', '') or 0):g}")

    if re.search(r"\bnoon\b", s, re.I):
        clock("12", None, "P")
    if re.search(r"\bmidnight\b", s, re.I):
        clock("12", None, "A")
    if source:
        for m in _RANGE_TIME.finditer(s):
            clock(m[1], m[2], "A")
            clock(m[1], m[2], "P")
    for m in _TIME.finditer(s):
        clock(m[1], m[2], m[3])
    s = _TIME.sub(" ", s)
    # 24-hour UTC times: "0600Z", "06z" and "06:00 UTC" are the same.
    s = re.sub(r"\b(\d\d)(\d\d)(?=\s?(?:Z|UTC)\b)", r"\1:\2", s, flags=re.I)
    s = re.sub(r"(?<=\d):00\b", "", s).replace(":", " ")
    for m in _BELOW.finditer(s):
        for x in filter(None, m.groups()):
            num(x, neg=True)
    s = _BELOW.sub(" ", s)
    for m in _FRACTION.finditer(s):
        num(str(int(m[1] or 0) + int(m[2]) / int(m[3])))
    if source:
        if re.search(r"\bhalf\b", s, re.I):
            num("0.5")
        if re.search(r"\bquarter\b", s, re.I):
            num("0.25")
    else:
        s = _FRACTION.sub(" ", s)
    for m in _WORD.finditer(s):
        # "one of the", "two rivers": everyday words, not measurements.
        if source or _WORDS[m[1].lower()] > 2:
            num(str(_WORDS[m[1].lower()]))
    for m in _NUMBER.finditer(s):
        num(m[2].rstrip(","), neg=bool(m[1]))
    return out


def validate(content, source: str) -> str | None:
    """Why the answer can't be used, or None. `source` is clean(raw)."""
    if not isinstance(content, dict) or not isinstance(content.get("sections"), list) or not content["sections"]:
        return "invalid: no sections"
    if any(not isinstance(s, dict) or not isinstance(s.get("text"), str) or not s["text"].strip()
           or not isinstance(s.get("title"), str) for s in content["sections"]):
        return "invalid: a section without a title or text"
    gl = content.get("glossary", [])
    if not isinstance(gl, list) or any(
            not isinstance(g, dict) or not isinstance(g.get("term"), str) or not isinstance(g.get("meaning"), str)
            for g in gl):
        return "invalid: glossary"
    # Say where, so the retry (llm.cached passes this on) can fix it.
    known = figures(source, source=True)
    bad = []
    for name, said in ([(s["title"], s["text"]) for s in content["sections"]]
                       + [(f"glossary: {g['term']}", g["meaning"]) for g in gl]):
        extra = figures(name + "\n" + _LIST_NO.sub("", said)) - known
        if extra:
            bad.append(f"{', '.join(sorted(extra))} (in \"{name}\")")
    return f"figures not in the bulletin: {'; '.join(bad)}" if bad else None
