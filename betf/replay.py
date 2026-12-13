"""Screen a JSONL of synchronous books. Use only samples from joint continuous trading."""
import argparse
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta, time
from itertools import groupby
import json
from pathlib import Path
import re

from . import bounds, leadlag
from .study import write


def _instant(snapshot):
    t = datetime.fromisoformat(snapshot["ts"])
    if t.utcoffset() is None:
        raise ValueError("Exchange timestamp needs a UTC offset")
    return t


def _check(x):
    t = _instant(x)
    if x.get("phase") != "continuous" or x.get("clock") != "exchange":
        raise ValueError("Cannot replay wall-clock panels or non-continuous books")
    if t.weekday() >= 5 or not time(10) <= t.time() < time(17, 45):
        raise ValueError("Outside the ordinary continuous equity window")
    if not re.fullmatch(r"[A-Z0-9]{1,16}", x["symbol"]):
        raise ValueError("Invalid contract symbol")
    if x["symbol"].startswith("BET") and len(x["universe"]) != 20:
        raise ValueError("Provide the complete BET composition")
    if "last_at" in x and x["last_at"] is not None:
        if datetime.fromisoformat(x["last_at"]) > t:
            raise ValueError("Future trade in snapshot")


def _episode_rows(day, side, step):
    run = []
    for row in day + [None]:
        if run and (not row or not row[side + "_qty"] or
                    (_instant(row) - _instant(run[-1])).total_seconds() != step):
            yield dict(symbol=run[0]["symbol"], side=side, start=run[0]["ts"], end=run[-1]["ts"],
                       samples=len(run), observed_span_s=(len(run) - 1) * step,
                       max_edge_points=max(r[side + "_edge"] for r in run),
                       min_qty=min(r[side + "_qty"] for r in run))
            run = []
        if row and row[side + "_qty"]:
            run.append(row)


def _screen(rows, side):
    priced = [r for r in rows if r[side + "_edge"] is not None]
    fresh = [r for r in priced if r["fresh"]]
    signals = [r for r in fresh if r[side + "_edge"] > 0]
    depth = [r for r in signals if r[side + "_depth"] > 0]
    loan = [r for r in depth if side == "sell" or (r["buy_borrow"] or 0) > 0]
    lots = [r for r in loan if r[side + "_qty"] > 0]
    checked = [r for r in lots if r["delay_s"] is not None]
    return dict(symbol=rows[0]["symbol"], side=side, snapshots=len(rows), priced=len(priced),
                fresh=len(fresh), deviations=len(signals),
                fraction_of_fresh=len(signals) / len(fresh) if fresh else None,
                depth=len(depth), loan=len(loan), exact_lots=len(lots),
                fraction_satisfying_all=len(lots) / len(fresh) if fresh else None,
                delayed_observed=len(checked), delayed_positive=sum(
                    r[side + "_delayed_qty"] > 0 for r in checked))


def replay(books, step=60, delay=1, tolerance=0, age=5, skew=2):
    if not 0 < step < 86400 or delay <= 0 or tolerance < 0:
        raise ValueError("Use a positive step and delay, and non-negative tolerance")
    groups = defaultdict(list)
    for book in books:
        _check(book)
        groups[book["symbol"]].append(book)
    if not groups:
        raise ValueError("No books supplied")
    details, episodes, screens, observations = [], [], [], []
    for symbol, points in sorted(groups.items()):
        points.sort(key=_instant)
        results = []
        if len({x["expiry"] for x in points}) != 1 or len({float(x["multiplier"]) for x in points}) != 1:
            raise ValueError("A symbol must designate a single contract")
        for _, seq in groupby(points, key=lambda x: _instant(x).date()):
            books_day = list(seq)
            stamps = [_instant(b) for b in books_day]
            if len(set(stamps)) != len(stamps):
                raise ValueError("Duplicate contract timestamp")
            day = []
            for t, book in zip(stamps, books_day):
                r = bounds.evaluate(book, age, skew)
                r.update(last=book.get("last"), last_at=book.get("last_at"),
                         delay_s=None, sell_delayed_qty=None, buy_delayed_qty=None,
                         sell_delayed_edge=None, buy_delayed_edge=None)
                target = t + timedelta(seconds=delay)
                j = bisect_left(stamps, target)
                if j < len(stamps) and stamps[j] <= target + timedelta(seconds=tolerance):
                    lag = bounds.delayed(book, books_day[j], delay, tolerance, age, skew)
                    r["delay_s"] = lag["delay_s"]
                    for side in ("sell", "buy"):
                        r[side + "_delayed_qty"] = lag[side + "_qty"]
                        r[side + "_delayed_edge"] = lag[side + "_edge"]
                day.append(r)
                # Select exact wall-clock marks for the forecast test, even in a dense feed.
                seconds = 3600 * t.hour + 60 * t.minute + t.second
                if (r["fresh"] and not t.microsecond and (seconds - 36000) % step == 0
                        and all(float(x[k]) > 0 for x in [book["future"], *book["stocks"]]
                                for k in ("bid_size", "ask_size"))):
                    observations.append(leadlag.Observation(t, symbol, (r["bid"] + r["ask"]) / 2,
                                                           r["basket_mid"], r["max_stock_age_s"]))
            for side in ("sell", "buy"):
                episodes.extend(_episode_rows(day, side, step))
            results.extend(day)
        screens.extend(_screen(results, side) for side in ("sell", "buy"))
        details.extend(results)
    forecasts = leadlag.evaluate(observations, step_seconds=step)
    return details, screens, episodes, forecasts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, default=Path("replay"))
    for name, default in [("step", 60), ("delay", 1), ("tolerance", 0), ("age", 5), ("skew", 2)]:
        parser.add_argument("--" + name, type=int, default=default, help="seconds")
    parser.add_argument("--figures", action="store_true")
    args = parser.parse_args()
    with args.input.open(encoding="utf-8-sig") as f:
        rows, screens, runs, tests = replay((json.loads(l) for l in f if l.strip()),
                                           args.step, args.delay, args.tolerance, args.age, args.skew)
    write(args.out / "books.csv", rows)
    write(args.out / "filters.csv", screens)
    (args.out / "episodes.json").write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")
    (args.out / "leadlag.json").write_text(json.dumps(tests, indent=2) + "\n", encoding="utf-8")
    if args.figures:
        from .figures import plot_replay
        plot_replay(rows, args.out)
    print(f"{len(rows)} books, {len(runs)} observed runs, {len(tests)} forecast specifications")


if __name__ == "__main__":
    main()
