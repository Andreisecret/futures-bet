"""Archive BVB's public end-of-day displays. The date guards against stale pages.

This is not a historical query or a synchronized market feed. Panel times are
local exchange wall times. The fetch times and filename use UTC.
"""

import argparse
from datetime import date, datetime, time, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen


DETAILS = "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s={}"
DAY = "https://bvb.ro/TradingAndStatistics/Trading/CurrentTradingDay?i=5&t=0"
HEADER = ("simbol", "piata", "pret", "var. (%)", "ora", "desch.", "max.", "min.",
          "mediu", "valoare", "volum", "nr. tranz.", "pozitii deschise", "pret de decontare")


def _clean(text):
    plain = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).split())


class Tables(HTMLParser):
    """Keep empty cells and nested ASP.NET grids. Ignore scripts and styles."""

    def __init__(self, html):
        super().__init__()
        self.stack, self.rows, self.text = [], [], []
        self.skip = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip = True
        elif tag == "tr":
            self.stack.append([])
        elif tag in ("th", "td") and self.stack:
            self.stack[-1].append([])

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)
            if self.stack and self.stack[-1]:
                self.stack[-1][-1].append(data)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = False
        elif tag == "tr" and self.stack:
            self.rows.append([_clean(" ".join(cell)) for cell in self.stack.pop()])


def _number(s, *, integer=False):
    s = s.strip()
    if s in ("", "-", "–", "—"):
        return None
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?", s):
        raise ValueError(f"Bad Romanian number: {s!r}")
    raw = s.replace(".", "").replace(",", ".")
    return int(raw) if integer else float(raw)


def _pair(s, integer=False):
    if "/" not in s and _number(s, integer=integer) is None:
        return None, None
    a, b = s.split("/")
    return _number(a, integer=integer), _number(b, integer=integer)


def _stamp(s):
    return datetime.strptime(s, "%d.%m.%Y %H:%M:%S")


def _symbol(value):
    if not re.fullmatch(r"BET[0-9]{2}(?:MAR|JUN|SEP|DEC)", value):
        raise ValueError("Expected a quarterly BET futures symbol such as BET26DEC")
    return value


def parse(symbol, session, detail_html, daily_html):
    """Parse two Romanian pages. Do not assign a previous trade to today's volume."""
    _symbol(symbol)
    info, daily = Tables(detail_html), Tables(daily_html)
    fields = {}
    for row in info.rows:
        if len(row) >= 2:
            fields.setdefault(row[0].lower().rstrip(":"), []).append(row[1])

    def field(name):
        values = fields.get(name, [])
        if len(values) != 1:
            raise ValueError(f"Missing or ambiguous BVB field: {name}")
        return values[0]

    if field("simbol") != symbol or field("activ suport") != "BET":
        raise ValueError("Unexpected symbol or underlying")
    start = datetime.strptime(field("data start tranzactionare"), "%d.%m.%Y").date()
    expiry = datetime.strptime(field("data scadentei"), "%d.%m.%Y").date()
    month = {"MAR": 3, "JUN": 6, "SEP": 9, "DEC": 12}[symbol[-3:]]
    if (expiry.year, expiry.month) != (2000 + int(symbol[3:5]), month):
        raise ValueError("Expiry and symbol do not match")
    if session.weekday() >= 5 or not start <= session <= expiry:
        raise ValueError("Outside the series' trading period")
    panel, last = fields.get("data/ora", [])
    quote_at = _stamp(panel)
    last_at = None if last in ("", "-", "–", "—") else _stamp(last)
    updates = re.findall(r"Ultima actualizare\s*:?\s*(\d{2}\.\d{2}\.\d{4} \d{1,2}:\d{2}:\d{2})",
                         _clean(" ".join(daily.text)), re.I)
    if len(set(updates)) != 1:
        raise ValueError("Missing or ambiguous daily update time")
    daily_at = _stamp(updates[0])
    for stamp in (quote_at, daily_at):
        if stamp.date() != session or stamp.time() < time(18):
            raise ValueError(f"Expected {session} at or after 18:00 in Bucharest, got {stamp}")
    if last_at and (last_at.date() < start or last_at > quote_at):
        raise ValueError("Invalid last trade time")
    spot = _number(field("valoare activ suport"))
    if not spot:
        raise ValueError("Missing BET level")
    bid, ask = _pair(field("bid / ask"))
    bsize, asize = _pair(field("bid / ask vol."), integer=True)
    price = _number(field("ultimul pret"))
    if bool(price) != bool(last_at):
        raise ValueError("Last trade time and price disagree")
    oi = _number(field("pozitii deschise"), integer=True)
    settlement = _number(field("pret de decontare"))
    if not any(tuple(c.lower() for c in row[:14]) == HEADER for row in daily.rows):
        raise ValueError("Unrecognized futures summary header")
    rows = [r for r in daily.rows if r and r[0] == symbol]
    if len(rows) > 1:
        raise ValueError("Ambiguous futures summary")
    count = volume = turnover = None
    if rows:
        row = rows[0]
        if len(row) < 14 or row[1] != "REGF":
            raise ValueError("Unexpected futures summary row")
        turnover = _number(row[9])
        volume, count = (_number(x, integer=True) for x in row[10:12])
        for label, x, y in (("open interest", oi, _number(row[12], integer=True)),
                            ("settlement", settlement, _number(row[13]))):
            if x is not None and y is not None and x != y:
                raise ValueError(f"BVB panels disagree on {label}")
        if count is not None and volume is not None and count > volume:
            raise ValueError("Trade count exceeds contracts")
        traded = bool(last_at and last_at.date() == session)
        if any(bool(x) != traded for x in (count, volume, turnover) if x is not None):
            raise ValueError("Daily activity conflicts with last trade date")
        if traded and (_number(row[2]) != price or time.fromisoformat(row[4]) != last_at.time()):
            raise ValueError("Daily and instrument pages disagree on last trade")
    return {
        "symbol": symbol, "session": session.isoformat(), "expiry": expiry.isoformat(),
        "timezone": "Europe/Bucharest", "synchronized": False, "spot": spot,
        "quote_at": quote_at.isoformat(), "bid": bid, "ask": ask,
        "bid_size": bsize, "ask_size": asize,
        "last_price": price, "last_at": last_at.isoformat() if last_at else None,
        "reference": _number(field("pret referinta")), "settlement": settlement,
        "open_interest": oi, "summary_at": daily_at.isoformat(),
        "summary_row_present": bool(rows), "trades": count, "contracts": volume,
        "turnover_ron": turnover,
    }


def _fetch(url):
    request = Request(url, headers={"Accept-Language": "ro-RO,ro", "User-Agent": "BET-research/1.0"})
    with urlopen(request, timeout=30) as response:
        body = response.read()
        encoding = response.headers.get_content_charset() or "utf-8"
        return body.decode(encoding), {
            "url": url, "retrieved_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": hashlib.sha256(body).hexdigest(),
        }


def capture(symbol, session, out):
    detail, source = _fetch(DETAILS.format(_symbol(symbol)))
    daily, summary = _fetch(DAY)
    record = parse(symbol, session, detail, daily)
    record["sources"] = {"instrument": source, "summary": summary}
    folder = Path(out) / session.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / f"{symbol}_{stamp}.json"
    with path.open("x", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, allow_nan=False)
        handle.write("\n")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbol")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="Expected session, YYYY-MM-DD")
    parser.add_argument("--out", type=Path, default=Path("captures"))
    args = parser.parse_args()
    try:
        print(capture(args.symbol, args.date, args.out))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
