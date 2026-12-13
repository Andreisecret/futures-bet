"""Frozen launch sample. The daily trade, the closing quote and the mark are distinct."""
import csv
import json
from datetime import datetime
from fractions import Fraction as Q
from itertools import product
from math import floor
from pathlib import Path

from . import bounds

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or any(None in r or None in r.values() for r in rows):
        raise ValueError(f"Empty or malformed CSV: {path}")
    return rows


def write(path, rows):
    if not rows:
        raise ValueError(f"No data to write: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow({k: round(v, 8) if isinstance(v, float) else v for k, v in row.items()})


def bp(price, base):
    return 10000 * (price / base - 1)


def daily(rows, specs):
    seen = set()
    for r in rows:
        d, symbol = r["date"], r["symbol"]
        spec = specs[symbol]
        lo, hi, close = (float(r[k]) for k in ("low", "high", "close"))
        if not (spec["start"] <= d <= spec["expiry"] and 0 < lo <= close <= hi):
            raise ValueError(f"Bad session {d}")
        if (d, symbol) in seen or r["traded"] not in ("0", "1"):
            raise ValueError(f"Duplicate or invalid session {d}")
        seen.add((d, symbol))
        out = dict(r, last_close_bp=None, min_basis_bp=None, max_basis_bp=None,
                   sign="no_trade", mark_close_bp=None)
        if r["settlement"]:
            out["mark_close_bp"] = bp(float(r["settlement"]), close)
        if r["traded"] == "1":
            f = float(r["last"])
            if f <= 0 or f % float(spec["tick"]) or r["volume"] == "0" or r["trades"] == "0":
                raise ValueError(f"Bad trade {d}")
            out.update(last_close_bp=bp(f, close), min_basis_bp=bp(f, hi),
                       max_basis_bp=bp(f, lo),
                       sign="premium" if f > hi else "discount" if f < lo else "ambiguous")
        elif r["last"] or r["last_time"] or r["volume"] != "0" or r["trades"] != "0":
            raise ValueError(f"A stale trade must not enter {d}")
        yield out


def reconstruct(rows, launch, spec):
    """Bound unobserved trades without imposing a price process or interpolating time."""
    day = rows[0]
    am = launch["through_1022"]
    mult, tick = Q(spec["multiplier"]), int(spec["tick"])
    if day["date"] != launch["session"] or day["symbol"] != launch["symbol"]:
        raise ValueError("Wrong launch session")
    for key, total in launch["november"].items():
        if sum(int(r[key]) for r in rows if r["date"].startswith("2026-11")) != total:
            raise ValueError("November totals disagree")
    count = int(day["volume"]) - am["volume"]
    if count != int(day["trades"]) - am["trades"] or count != 5:
        raise ValueError("Cannot infer five single-contract prints")
    low, last = launch["low"], int(day["last"])
    if not low < am["low"] <= am["high"] < last == launch["high"]:
        raise ValueError("Inconsistent daily extrema")
    remaining_sum = (int(day["value_ron"]) - am["value_ron"]) / mult
    residual = remaining_sum - last - (count - 1) * low
    if residual < 0 or residual % tick:
        raise ValueError("Turnover disagrees with tick grid")
    # Four intermediate one-contract trades. At least one attained the day's low.
    max_ticks = int(residual / tick)
    paths = []
    for offsets in product(range(max_ticks + 1), repeat=count - 2):
        fourth = max_ticks - sum(offsets)
        steps = (*offsets, fourth)
        if min(steps) == 0 and low + max(steps) * tick <= last:
            paths.append(tuple(low + s * tick for s in steps))
    if not paths:
        raise ValueError("No compatible trade prices")
    cap = max(max(p) for p in paths)
    if not max(cap, am["high"]) < float(day["low"]) <= float(day["high"]) < last:
        raise ValueError("The launch sign split is not identified")
    return dict(first_vs_reference_bp=bp(launch["first"], float(day["reference"])),
                early_volume=am["volume"], late_volume=count, late_sum_points=int(remaining_sum),
                intermediate_sum_points=int(remaining_sum - last), intermediate_ceiling=cap,
                compatible_ordered_price_vectors=len(paths), discount_contracts=int(day["volume"]) - 1,
                premium_contracts=1, discount_trades=int(day["trades"]) - 1, premium_trades=1,
                full_vwap=float(int(day["value_ron"]) / mult / int(day["volume"])),
                vwap_ex_last=float((int(day["value_ron"]) / mult - last) / (int(day["volume"]) - 1)),
                min_basis_jump_points=round(last - cap - (float(day["high"]) - float(day["low"])), 4))


def panels(rows, specs, sessions):
    ranges = {(r["date"], r["symbol"]): r for r in sessions}
    for r in rows:
        s = specs[r["symbol"]]
        day = ranges[r["date"], r["symbol"]]
        bid, ask = float(r["bid"]), float(r["ask"])
        if not 0 < bid <= ask or r["last_date"] > r["date"]:
            raise ValueError("Invalid panel")
        spread = ask - bid
        age = None
        if r["time"] and r["last_time"]:
            now = datetime.fromisoformat(r["date"] + "T" + r["time"])
            then = datetime.fromisoformat(r["last_date"] + "T" + r["last_time"])
            age = (now - then).total_seconds() / 60
            if age < 0:
                raise ValueError("A trade must precede observation")
        out = dict(r, spread_bp_mid=20000 * spread / (bid + ask),
                   spread_ron=spread * float(s["multiplier"]), age_minutes=age,
                   bid_bp=None, ask_bp=None, last_bp=None,
                   covers_daily_range=bid <= float(day["low"]) and ask >= float(day["high"]))
        if r["spot"]:
            spot = float(r["spot"])
            if not float(day["low"]) <= spot <= float(day["high"]):
                raise ValueError("Spot outside daily range")
            for key in ("bid", "ask", "last"):
                out[key + "_bp"] = bp(float(r[key]), spot)
        yield out


def basket(rows, launch, spec, close):
    if len(rows) != 20 or len({r["symbol"] for r in rows}) != 20:
        raise ValueError("Incomplete BET basket")
    div, m = Q(launch["divisor"]), Q(spec["multiplier"])
    cap = Q(0)
    enriched, stocks = [], []
    for r in rows:
        shares = Q(r["index_shares"]) * Q(r["ff"]) * Q(r["fr"]) * Q(r["fc"])
        q = m * shares / div
        cap += shares * Q(r["close"])
        stamp = launch["composition_date"] + "T" + r["panel_time"] + "+02:00"
        stocks.append(dict(symbol=r["symbol"], ts=stamp, shares=str(q),
                           **{k: r[k] for k in ("bid", "ask", "bid_size", "ask_size")}))
        enriched.append(dict(symbol=r["symbol"], target_shares=float(q), nearest=floor(q + Q(1, 2)),
                             close_ron=float(r["close"]), bid_capacity=float(int(r["bid_size"]) / q),
                             ask_capacity=float(int(r["ask_size"]) / q),
                             last_trade_age_s=(datetime.fromisoformat(stamp[:11] + r["panel_time"]) -
                                               datetime.fromisoformat(stamp[:11] + r["last_time"])).seconds))
    if abs(cap - Q(launch["capitalization"])) > Q("0.005") or abs(cap/div - Q(close)) > Q("0.005"):
        raise ValueError("Index replication or capitalization mismatch")
    return stocks, enriched, float(cap / div)


def tracking(stocks, sizes, multiplier, spot):
    """Minimum gross notional mismatch with integer shares, cash left unrestricted."""
    for k in range(1, 101):
        target = float(multiplier) * spot * k
        out = dict(contracts=k, target_ron=target)
        for side in ("unconstrained", "ask", "bid"):
            diffs = []
            for s, row in zip(stocks, sizes):
                q = Q(s["shares"]) * k
                n = floor(q + Q(1, 2))
                if side != "unconstrained":
                    n = min(n, int(s[side + "_size"]))
                diffs.append(float(n - q) * row["close_ron"])
            out[side + "_gross_ron"] = sum(map(abs, diffs))
            out[side + "_gross_pct"] = 100 * sum(map(abs, diffs)) / target
            out[side + "_net_ron"] = sum(diffs)
        yield out


def scenarios(stocks, panel, spec):
    """Counterfactual diagnostics. Panel timestamps cannot establish live quote ages."""
    ts = panel["date"] + "T" + panel["time"] + "+02:00"
    future = dict(ts=ts, **{k: panel[k] for k in ("bid", "ask", "bid_size", "ask_size")})
    # Seven whole calendar days, using the same clock time at each endpoint.
    expiry = spec["expiry"] + ts[10:]
    for name, fund, reinvest, loan, bps, fee in [
        ("raw", 0, 0, 0, 0, 0), ("carry_4", .04, .04, 0, 0, 0),
        ("carry_6", .06, .06, 0, 0, 0), ("carry_8", .08, .08, 0, 0, 0),
        ("frictions", .08, .04, .03, 20, 4), ("unknown_loan", .08, .04, None, 20, 4)
    ]:
        inputs = dict(symbol=panel["symbol"], ts=ts, expiry=expiry,
                      multiplier=spec["multiplier"], future=future,
                      stocks=[dict(s, borrow_rate=loan) for s in stocks],
                      universe=[s["symbol"] for s in stocks], funding_rate=fund,
                      reinvestment_rate=reinvest, stock_fee_bps=bps, future_fee=fee)
        x = bounds.evaluate(inputs)
        yield dict(scenario=name, phase="after_close", symbol=panel["symbol"], date=panel["date"],
                   funding=fund, reinvestment=reinvest, loan=loan, stock_fee_bps=bps, future_fee_ron=fee,
                   bid=x["bid"], ask=x["ask"], lower=x["lower"], upper=x["upper"],
                   sell_edge=x["sell_edge"], buy_edge=x["buy_edge"],
                   sell_depth=x["sell_depth"], buy_depth=x["buy_depth"])


def run(out=ROOT / "outputs"):
    specs = {r["symbol"]: r for r in read(DATA / "series.csv")}
    launch = json.loads((DATA / "launch.json").read_text(encoding="utf-8-sig"))
    spec = specs[launch["symbol"]]
    days = list(daily(read(DATA / "sessions.csv"), specs))
    quotes = list(panels(read(DATA / "panels.csv"), specs, days))
    study_days = [r for r in days if r["symbol"] == launch["symbol"]]
    proof = reconstruct(study_days, launch, spec)
    closing = next(r for r in quotes if (r["date"], r["phase"], r["symbol"]) ==
                   (launch["composition_date"], "close", launch["symbol"]))
    stocks, sizes, spot = basket(read(DATA / "basket_20261211.csv"), launch, spec, closing["spot"])
    prices = list(scenarios(stocks, closing, spec))
    errors = list(tracking(stocks, sizes, spec["multiplier"], spot))
    filters = []
    for side in ("sell", "buy"):
        key = side + "_edge"
        filters.append(dict(side=side, futures_panels=len(quotes),
                            panels_with_spot=sum(bool(q["spot"]) for q in quotes),
                            panels_with_full_basket=1, raw_breaches=int(prices[0][key] > 0),
                            carry6_breaches=int(prices[2][key] > 0),
                            friction_breaches=int(prices[4][key] > 0),
                            depth_survivors=int(prices[4][key] > 0 and prices[4][side + "_depth"] > 0),
                            synchronized_in_session=0, verified_loan_terms=None,
                            delayed_observations=0, executable_frequency=None))
    prior_trade = next(r for r in reversed(study_days)
                       if r["date"] < closing["date"] and r["last"])
    final_day = next(r for r in study_days if r["date"] == closing["date"])
    stats = dict(symbol=launch["symbol"], sessions=len(study_days),
                 traded_sessions=sum(int(r["traded"]) for r in study_days),
                 min_contracts=sum(int(r["volume"] or r["trades"]) for r in study_days),
                 min_trades=sum(int(r["trades"] or 1) for r in study_days),
                 max_trades=sum(int(r["trades"] or r["volume"]) for r in study_days),
                 launch=proof, reconstructed_index=spot,
                 final_last_vs_previous_trade_bp=bp(float(closing["last"]), float(prior_trade["last"])),
                 final_last_vs_reference_bp=bp(float(closing["last"]), float(final_day["reference"])),
                 synchronized_observations=0, lead_lag="insufficient_data")
    for name, rows in [("daily", days), ("quotes", quotes), ("components", sizes),
                       ("replication", prices), ("tracking", errors), ("filters", filters)]:
        write(out / (name + ".csv"), rows)
    (out / "summary.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return stats
