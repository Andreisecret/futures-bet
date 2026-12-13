"""Does the other market's last return improve a one-step forecast?

Supply synchronized midpoint observations during continuous trading, with
exchange-local timestamps. A missing grid point breaks the sequence. Each
contract has its own expanding window and the models refit once per session.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import groupby
from math import fsum, isfinite, log
from random import Random
from statistics import quantiles


@dataclass(frozen=True)
class Observation:
    timestamp: datetime
    symbol: str
    futures_mid: float
    basket_mid: float
    max_age_s: float

    def __post_init__(self):
        if self.timestamp.utcoffset() is None or not self.symbol.strip():
            raise ValueError("Provide a contract and an exchange-local timestamp with offset")
        if any(not isfinite(p) or p <= 0 for p in (self.futures_mid, self.basket_mid)):
            raise ValueError("Midpoints must be finite and positive")
        if not isfinite(self.max_age_s) or self.max_age_s < 0:
            raise ValueError("Invalid component quote age")


def _session_rows(points, step):
    """Keep the current and next pair of log returns, in basis points."""
    for a, b, c in zip(points, points[1:], points[2:]):
        if b.timestamp - a.timestamp == c.timestamp - b.timestamp == step:
            yield (1e4 * log(b.futures_mid / a.futures_mid),
                   1e4 * log(b.basket_mid / a.basket_mid),
                   b.max_age_s,
                   1e4 * log(c.futures_mid / b.futures_mid),
                   1e4 * log(c.basket_mid / b.basket_mid))


def _fit(gram, k):
    """Solve the first k normal equations. Drop redundant columns in order.

    The intercept has priority over a constant age. A redundant cross-market
    return cannot displace an own return. The last column contains X'y.
    """
    a = [row[:k] + [row[-1]] for row in gram[:k]]
    used = []
    for j in range(k):
        pivot = a[j][j]
        if pivot <= 1e-10 * gram[j][j]:
            continue
        used.append(j)
        a[j] = [x / pivot for x in a[j]]
        for i in range(k):
            if i != j:
                w = a[i][j]
                a[i] = [v - w * x for v, x in zip(a[i], a[j])]
    return [a[i][-1] if i in used else 0.0 for i in range(k)], used


def _sse(rows, beta):
    return fsum((r[-1] - fsum(b * x for b, x in zip(beta, r))) ** 2 for r in rows)


def _interval(losses):
    """Resample paired daily losses in circular five-session blocks.

    This descriptive interval conditions on the fitted forecasts. Refitting
    uncertainty and corrections for testing many contracts are outside its scope.
    """
    n = len(losses)
    if n < 20:
        return None, None
    rng = Random(26062026)
    draws = []
    for _ in range(2000):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(losses[(start + i) % n] for i in range(5))
        base, full = zip(*sample[:n])
        if not fsum(base):
            return None, None
        draws.append(1 - fsum(full) / fsum(base))
    cuts = quantiles(draws, n=40, method="inclusive")
    return cuts[0], cuts[-1]


def _score(symbol, days, target, min_train_sessions, min_test_sessions,
           min_train_rows, min_test_rows, min_moves):
    # Each row holds intercept, own return, age, other return, next own return.
    gram = [[0.0] * 5 for _ in range(4)]
    train_days = train_n = test_n = independent_days = 0
    train_moves = [0, 0]
    test_moves = [0, 0]
    losses = []
    for day in days:
        rows = [(1.0, x[target], x[2], x[1 - target], x[target + 3]) for x in day]
        moves = [sum(r[j] != 0 for r in rows) for j in (3, 4)]
        if (train_days >= min_train_sessions and train_n >= min_train_rows
                and min(train_moves) >= min_moves):
            base, _ = _fit(gram, 3)
            full, used = _fit(gram, 4)
            independent_days += int(3 in used)
            losses.append((_sse(rows, base), _sse(rows, full)))
            test_n += len(rows)
            test_moves = [a + b for a, b in zip(test_moves, moves)]
        else:
            train_days += 1
            train_n += len(rows)
            train_moves = [a + b for a, b in zip(train_moves, moves)]

        # Add labels only after forecasting the entire session.
        for i in range(4):
            for j in range(5):
                gram[i][j] += fsum(r[i] * r[j] for r in rows)

    result = dict(symbol=symbol,
                  direction="futures_to_basket" if target else "basket_to_futures",
                  status="insufficient_data", sessions=len(days), rows=train_n + test_n,
                  train_sessions=train_days, train_rows=train_n, test_sessions=len(losses),
                  test_rows=test_n, mse_base_bp2=None, mse_full_bp2=None,
                  oos_r2=None, ci_low=None, ci_high=None)
    if len(losses) < min_test_sessions or test_n < min_test_rows or min(test_moves) < min_moves:
        return result
    if not independent_days:
        result.update(status="collinear")
        return result
    base, full = map(fsum, zip(*losses))
    if not base:
        result.update(status="zero_benchmark_loss")
        return result
    low, high = _interval(losses)
    result.update(status="ok", mse_base_bp2=base / test_n, mse_full_bp2=full / test_n,
                  oos_r2=1 - full / base, ci_low=low, ci_high=high)
    return result


def evaluate(observations, step_seconds=60, *, min_train_sessions=10, min_test_sessions=5,
             min_train_rows=200, min_test_rows=100, min_moves=20):
    """Return one row per contract and direction. Positive OOS R² means lower MSE.

    Count only sessions with at least one complete triple. The initial training
    window expands until each market moves at least min_moves times and the row
    and session gates pass. Apply the same move gate to the held-out period.
    """
    gates = (min_train_sessions, min_test_sessions, min_train_rows, min_test_rows, min_moves)
    if any(type(n) is not int or n < 1 for n in gates) or min_train_rows < 5:
        raise ValueError("Use positive integer thresholds and at least five training rows")
    step = timedelta(seconds=step_seconds)
    if not timedelta(0) < step < timedelta(days=1):
        raise ValueError("The sampling interval must be positive and intraday")
    contracts = defaultdict(list)
    for obs in observations:
        contracts[obs.symbol].append(obs)
    results = []
    for symbol, points in sorted(contracts.items()):
        points.sort(key=lambda p: p.timestamp)
        if any(a.timestamp == b.timestamp for a, b in zip(points, points[1:])):
            raise ValueError(f"Duplicate timestamp for {symbol}")
        days = []
        for _, group in groupby(points, key=lambda p: p.timestamp.date()):
            day = list(_session_rows(list(group), step))
            if day:
                days.append(day)
        for target in (1, 0):
            results.append(_score(symbol, days, target, *gates))
    return results
