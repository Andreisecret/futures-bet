"""Screen two-sided level-one books for deviations from cash-and-carry bounds.

The input basket must reproduce one contract. Each share count is the point-in-time
index coefficient times the RON/point multiplier. Supply exact decimal strings or
fractions for the lot test. The model holds this basket fixed to cash settlement.
"""

from datetime import datetime, timezone
from fractions import Fraction
from math import exp, fsum, isfinite, lcm

YEAR_S = 365 * 86400


def _time(value):
    t = datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError(f"Timestamp needs an offset: {value}")
    return t.astimezone(timezone.utc)


def _number(value, minimum=None):
    x = float(value)
    if isinstance(value, bool) or not isfinite(x) or (minimum is not None and x < minimum):
        raise ValueError(f"Invalid numeric input: {value}")
    return x


def _units(value):
    n = _number(value, 0)
    if not n.is_integer():
        raise ValueError(f"Expected whole units: {value}")
    return int(n)


def _quote(row, now):
    age = (now - _time(row["ts"])).total_seconds()
    bid, ask = _number(row["bid"]), _number(row["ask"])
    if age < 0 or not 0 < bid <= ask:
        raise ValueError("Invalid book or a quote dated after the observation")
    return bid, ask, _units(row["bid_size"]), _units(row["ask_size"]), age


def _basket(snapshot):
    expected = snapshot["universe"]
    stocks = snapshot["stocks"]
    names = {s["symbol"] for s in stocks}
    if (not names or names != set(expected) or len(names) != len(expected)
            or len(names) != len(stocks)):
        raise ValueError("Each constituent in the declared universe must appear once")
    result = {}
    for stock in stocks:
        shares = Fraction(str(stock["shares"]))
        lot = _units(stock.get("lot", 1))
        if shares <= 0 or lot == 0:
            raise ValueError("Shares per contract and lot sizes must be positive")
        result[stock["symbol"]] = (shares, lot)
    return result


def _dividends(stock, now, expiry):
    for payment in stock.get("dividends", []):
        if _time(payment["known"]) > now:
            continue
        ex = _time(payment["ex"])
        if now < ex <= expiry:
            pay = _time(payment["pay"])
            if pay < ex:
                raise ValueError("Dividend payment precedes the ex-date")
            # A receivable paid after expiry has a negative holding period.
            yield _number(payment["amount"], 0), (expiry - pay).total_seconds() / YEAR_S


def _edge(points):
    # Do not let round-off at equality create a signal.
    return 0.0 if abs(points) < 1e-9 else points


def evaluate(snapshot, max_age_s=5, max_skew_s=2):
    """Return point-valued bounds, net edges and contract counts for one snapshot.

    Sell means short futures and buy stocks. Buy means long futures and short
    stocks. Depth ignores indivisible lots. Final quantities apply all filters.
    Missing loan rates leave the lower bound unknown. Missing availability
    blocks the reverse trade even when its price can be calculated.

    Carry uses continuous ACT/365, stock loans use simple ACT/365 on opening
    bid value. Fees are round-trip costs at expiry in bps of the cash leg and
    RON per futures contract. Dividend amounts are cash per share.
    """
    now, expiry = _time(snapshot["ts"]), _time(snapshot["expiry"])
    years = (expiry - now).total_seconds() / YEAR_S
    m = _number(snapshot["multiplier"])
    if years <= 0 or m <= 0:
        raise ValueError("Expiry must be in the future and multiplier must be positive")
    funding = _number(snapshot["funding_rate"])
    reinvest = _number(snapshot["reinvestment_rate"])
    cash_fee = _number(snapshot["stock_fee_bps"], 0) / 10000
    future_fee = _number(snapshot["future_fee"], 0)
    bid, ask, sell_depth, buy_depth, f_age = _quote(snapshot["future"], now)
    basket = _basket(snapshot)
    lot_contracts = 1
    ages, asks, bids, dividends, loans, locates = [], [], [], [], [], []
    for stock in snapshot["stocks"]:
        q, lot = basket[stock["symbol"]]
        b, a, nb, na, age = _quote(stock, now)
        ages.append(age)
        bids.append(b * float(q))
        asks.append(a * float(q))
        sell_depth = min(sell_depth, na // q)
        buy_depth = min(buy_depth, nb // q)
        # Smallest k for which k*q is divisible by lot for every constituent.
        lot_contracts = lcm(lot_contracts, (q / lot).denominator)
        if stock.get("borrow_qty") is not None:
            locates.append(_units(stock["borrow_qty"]) // q)
        if stock.get("borrow_rate") is not None:
            loans.append(b * float(q) * _number(stock["borrow_rate"], 0) * years)
        for amount, term in _dividends(stock, now, expiry):
            dividends.append((float(q) * amount, term))

    max_age = max(f_age, max(ages))
    skew = max_age - min(f_age, min(ages))
    fresh = max_age <= _number(max_age_s, 0) and skew <= _number(max_skew_s, 0)
    cash_bid, cash_ask = fsum(bids), fsum(asks)

    def carry(value, rate):
        return value * exp(rate * years) - fsum(d * exp(rate * t) for d, t in dividends)

    upper = (carry(cash_ask, funding) + cash_fee * cash_ask + future_fee) / m
    sell_edge = _edge(bid - upper)
    lower = buy_edge = None
    if len(loans) == len(basket):
        lower = (carry(cash_bid, reinvest) - fsum(loans) - cash_fee * cash_bid - future_fee) / m
        buy_edge = _edge(lower - ask)
    buy_borrow = min(locates) if len(locates) == len(basket) else None

    def eligible(edge, capacity):
        if not fresh or edge is None or edge <= 0:
            return 0
        return capacity - capacity % lot_contracts

    return {
        "symbol": snapshot["symbol"], "ts": snapshot["ts"], "bid": bid, "ask": ask,
        "basket_mid": (cash_ask + cash_bid) / (2 * m),
        "basket_bid": cash_bid / m, "basket_ask": cash_ask / m,
        "max_age_s": max_age, "skew_s": skew, "fresh": fresh, "future_age_s": f_age,
        "max_stock_age_s": max(ages), "mean_stock_age_s": fsum(ages) / len(ages),
        "upper": upper, "lower": lower, "sell_edge": sell_edge, "buy_edge": buy_edge,
        "sell_edge_ron": sell_edge * m, "buy_edge_ron": None if buy_edge is None else buy_edge * m,
        "sell_depth": sell_depth, "buy_depth": buy_depth, "buy_borrow": buy_borrow,
        "lot_contracts": lot_contracts, "sell_qty": eligible(sell_edge, sell_depth),
        "buy_qty": eligible(buy_edge, min(buy_depth, buy_borrow or 0)),
    }


def delayed(signal, execution, delay_s, tolerance_s=1, max_age_s=5, max_skew_s=2):
    """Reprice a signal at a later book and cap size at the initial quantity.

    Supply the first snapshot at or after the target time. Reject observations
    beyond tolerance. Checking endpoints does not establish a continuous quote
    or a simultaneous fill.
    """
    lag = (_time(execution["ts"]) - _time(signal["ts"])).total_seconds()
    target, tolerance = _number(delay_s, 0), _number(tolerance_s, 0)
    if not target <= lag <= target + tolerance:
        raise ValueError("Execution snapshot outside the specified time window")
    if (signal["symbol"] != execution["symbol"]
            or _time(signal["expiry"]) != _time(execution["expiry"])
            or _number(signal["multiplier"]) != _number(execution["multiplier"])
            or _basket(signal) != _basket(execution)):
        raise ValueError("Execution requires the same contract and replicating basket")
    start = evaluate(signal, max_age_s, max_skew_s)
    end = evaluate(execution, max_age_s, max_skew_s)
    result = {"delay_s": lag}
    for side in ("sell", "buy"):
        qty = side + "_qty"
        result[qty] = min(start[qty], end[qty])
        result[side + "_edge"] = end[side + "_edge"]
    return result
