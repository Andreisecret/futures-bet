"""Extend the frozen launch sample to market session 100, keeping maturities separate.

Supply a CSV headed 'date' listing every subsequent exchange session through the
cutoff, oldest first. A capture date is never used to infer a calendar date.
"""

import argparse
from datetime import date, datetime
import json
from math import isfinite
from pathlib import Path

from .capture import _symbol
from .study import DATA, bp, read, write


DISPLAY = ("bid", "ask", "bid_size", "ask_size", "quote_at", "summary_at", "last_at", "last_price")


def _session(day):
    d = date.fromisoformat(day)
    if d.isoformat() != day or d.weekday() > 4:
        raise ValueError(f"Invalid exchange date: {day}")
    return day


def _capture(c):
    """Derive session-specific fields separately from potentially stale display data."""
    symbol, day, expiry = _symbol(c["symbol"]), _session(c["session"]), _session(c["expiry"])
    month = {"MAR": "03", "JUN": "06", "SEP": "09", "DEC": "12"}[symbol[-3:]]
    if day > expiry or expiry[:7] != "20" + symbol[3:5] + "-" + month:
        raise ValueError(f"Bad expiry: {symbol} {day}")
    if c["timezone"] != "Europe/Bucharest" or c["synchronized"] is not False:
        raise ValueError("Expected public end-of-day capture")
    for key in ("quote_at", "summary_at"):
        t = datetime.fromisoformat(c[key])
        if t.tzinfo or t.date().isoformat() != day or t.hour < 18:
            raise ValueError(f"Invalid {key} for {day}")
    for key in ("spot", "last_price", "reference", "settlement", "open_interest",
                "trades", "contracts", "turnover_ron", "bid", "ask", "bid_size", "ask_size"):
        x = c[key]
        if x is not None and (type(x) not in (int, float) or not isfinite(x) or x < 0):
            raise ValueError(f"Invalid {key}")
        if key in ("trades", "contracts", "open_interest", "bid_size", "ask_size") and x is not None and type(x) is not int:
            raise ValueError(f"Expected whole units: {key}")
    if not c["spot"] or (c["bid"] and c["ask"] and c["bid"] > c["ask"]):
        raise ValueError("Invalid close or crossed quote")
    last = datetime.fromisoformat(c["last_at"]) if c["last_at"] else None
    if bool(last) != bool(c["last_price"]) or (last and last > datetime.fromisoformat(c["quote_at"])):
        raise ValueError("Invalid last trade")
    today = bool(last and last.date().isoformat() == day)
    activity = [c[k] for k in ("trades", "contracts", "turnover_ron") if c[k] is not None]
    if any(bool(x) != today for x in activity) or (activity and not c["summary_row_present"]):
        raise ValueError("Last trade and summary disagree")
    if c["trades"] is not None and c["contracts"] is not None and c["trades"] > c["contracts"]:
        raise ValueError("More trades than contracts")
    return dict(date=day, symbol=symbol, expiry=expiry, close=c["spot"],
                traded=1 if today else (0 if activity else None),
                last=c["last_price"] if today else None,
                last_time=last.time().isoformat() if today else None,
                trades=c["trades"], volume=c["contracts"], value_ron=c["turnover_ron"],
                reference=c["reference"], settlement=c["settlement"],
                open_interest=c["open_interest"], summary_row_present=int(c["summary_row_present"]),
                **{k: c[k] for k in DISPLAY})


def _merge(row, data):
    for name, value in data.items():
        if value in ("", None):
            continue
        old = row.get(name)
        if old not in ("", None):
            if name in ("last_time", "quote_at", "last_at"):
                agree = str(value).startswith(old) or old.startswith(str(value))
            elif name in ("date", "symbol", "expiry"):
                agree = value == old
            else:
                agree = float(value) == float(old)
            if not agree:
                raise ValueError(f"Conflict for {row['symbol']} {row['date']} in {name}")
        row[name] = value


def history(captures, calendar=None, data=DATA):
    frozen = read(data / "sessions.csv")
    dates = sorted({_session(r["date"]) for r in frozen})
    if calendar:
        for r in read(calendar):
            if list(r) != ["date"] or _session(r["date"]) <= dates[-1]:
                raise ValueError("Calendar must list subsequent sessions in strictly increasing order")
            dates.append(r["date"])
    intervals = {}
    for r in read(data / "series.csv"):
        symbol = _symbol(r["symbol"])
        if symbol in intervals or _session(r["start"]) > _session(r["expiry"]):
            raise ValueError(f"Invalid series: {symbol}")
        intervals[symbol] = r["start"], r["expiry"]
    registered = set(intervals)
    observations = {}
    for r in frozen:
        key = day, symbol = r["date"], r["symbol"]
        start, expiry = intervals[symbol]
        if key in observations or not start <= day <= expiry:
            raise ValueError(f"Invalid frozen observation: {key}")
        observations[key] = dict(r, status="frozen", expiry=expiry)
    if (data / "panels.csv").exists():
        for p in read(data / "panels.csv"):
            if p["phase"] == "close":
                row = observations[p["date"], p["symbol"]]
                _merge(row, {k: p[k] for k in DISPLAY[:4]})
                if p["time"]:
                    row["quote_at"] = p["date"] + "T" + p["time"]
                codes = (row["evidence"] + "+" + p["source"]).split("+")
                row["evidence"] = "+".join(dict.fromkeys(codes))

    unique = {}
    if not captures.is_dir():
        raise ValueError(f"Missing capture directory: {captures}")
    for path in sorted(captures.rglob("*.json")):
        record = _capture(json.loads(path.read_text(encoding="utf-8")))
        day, symbol, expiry = record["date"], record["symbol"], record["expiry"]
        key = day, symbol
        if day not in dates:
            raise ValueError(f"{day} absent from exchange calendar. Check --calendar.")
        if key in unique:
            if unique[key] != record:
                raise ValueError(f"Conflicting captures: {key}")
            continue
        unique[key] = record
        start, end = intervals.get(symbol, (day, expiry))
        if end != expiry or (symbol in registered and day < start):
            raise ValueError(f"Capture conflicts with series: {key}")
        intervals[symbol] = min(start, day), expiry
        row = observations.setdefault(key, dict(date=day, symbol=symbol, status="captured"))
        _merge(row, record)
        row["capture"] = path.relative_to(captures).as_posix()

    columns = ["session_no", "status", "first_seen", "expiry", *frozen[0], *DISPLAY,
               "summary_row_present", "capture"]
    seen = set()
    result = []
    for i, day in enumerate(dates[:100], 1):
        active = sorted(s for s, (start, end) in intervals.items() if start <= day <= end)
        close = None
        for symbol in active or [""]:
            row = dict.fromkeys(columns, "")
            row.update(session_no=i, date=day, symbol=symbol, status="missing",
                       expiry=intervals[symbol][1] if symbol else "")
            if (day, symbol) in observations:
                row.update(observations[day, symbol])
                row["first_seen"] = int(symbol not in seen)
                seen.add(symbol)
                if close is not None and close != float(row["close"]):
                    raise ValueError(f"Conflicting spot closes: {day}")
                close = float(row["close"])
            row.update(last_close_bp=None, settlement_close_bp=None, spread_bp_mid=None,
                       quote_last_age_min=None, days_to_expiry=None)
            if row["expiry"]:
                row["days_to_expiry"] = (date.fromisoformat(row["expiry"]) - date.fromisoformat(day)).days
            for key in ("last", "settlement"):
                if row[key] and row["close"]:
                    row[key + "_close_bp"] = bp(float(row[key]), float(row["close"]))
            if row["bid"] and row["ask"]:
                b, a = float(row["bid"]), float(row["ask"])
                row["spread_bp_mid"] = 20000 * (a - b) / (a + b)
            last_at = row["last_at"] or (day + "T" + row["last_time"] if row["last_time"] else "")
            if row["quote_at"] and last_at:
                dt = datetime.fromisoformat(row["quote_at"]) - datetime.fromisoformat(last_at)
                row["quote_last_age_min"] = dt.total_seconds() / 60
            result.append(row)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=Path("captures"))
    parser.add_argument("--calendar", type=Path, help="One date column, YYYY-MM-DD")
    parser.add_argument("--out", type=Path, required=True, help="Destination CSV file")
    args = parser.parse_args()
    try:
        if args.out.suffix.lower() != ".csv" or args.out.resolve().is_relative_to(DATA.resolve()) or (
                args.calendar and args.out.resolve() == args.calendar.resolve()):
            raise ValueError("Choose an output CSV separate from the inputs")
        write(args.out, history(args.captures, args.calendar))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
