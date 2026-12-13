"""Synthetic paths check the estimator. They never enter the market sample."""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from math import exp
from random import Random

from betf.leadlag import Observation, evaluate


START = datetime(2026, 11, 26, 10, tzinfo=timezone(timedelta(hours=2)))


def path(days, flip_day=None, symbol="A"):
    """The basket follows the prior futures return with small independent noise."""
    rng = Random(31)
    for day in range(days):
        f, b, last = 33_400, 33_200, 0
        sign = -1 if flip_day is not None and day >= flip_day else 1
        for i in range(40):
            change = rng.gauss(0, 1)
            f *= exp(change / 10000)
            b *= exp((sign * last + rng.gauss(0, 0.1)) / 10000)
            last = change
            yield Observation(START + timedelta(days=day, minutes=i), symbol, f, b, 0.5)


class LeadLagTests(unittest.TestCase):
    def test_leader_recovered_with_constant_age(self):
        rows = list(path(30))
        forward, reverse = evaluate(reversed(rows))
        self.assertEqual(forward["direction"], "futures_to_basket")
        self.assertEqual(reverse["direction"], "basket_to_futures")
        self.assertEqual(forward["train_sessions"], 10)
        self.assertEqual(forward["test_rows"], 20 * 38)
        self.assertGreater(forward["oos_r2"], 0.98)
        self.assertGreater(forward["ci_low"], 0.97)
        self.assertLess(abs(reverse["oos_r2"]), 0.05)
        self.assertEqual(evaluate(rows), [forward, reverse])

    def test_session_forecast_precedes_a_sign_reversal(self):
        # A fit using the current day's labels would adapt to the reversal.
        score = evaluate(path(2, flip_day=1), min_train_sessions=1,
                         min_test_sessions=1, min_train_rows=20, min_test_rows=20)[0]
        self.assertLess(score["oos_r2"], -2)
        self.assertIsNone(score["ci_low"])

    def test_contracts_and_missing_intervals(self):
        points = list(path(1))
        data = points[:3] + points[4:8] + list(path(1, symbol="B"))
        results = evaluate(data)
        self.assertEqual([r["rows"] for r in results], [3, 3, 38, 38])
        self.assertTrue(all(r["status"] == "insufficient_data" for r in results))
        self.assertTrue(all(r["oos_r2"] is None for r in results))

    def test_no_return_across_midnight(self):
        start = START.replace(hour=23, minute=58)
        points = [replace(p, timestamp=start + timedelta(minutes=i))
                  for i, p in enumerate(list(path(1))[:4])]
        self.assertEqual(evaluate(points)[0]["rows"], 0)

    def test_a_frozen_quote_or_redundant_predictor(self):
        points = list(path(15))
        flat = [replace(p, futures_mid=33_400) for p in points]
        self.assertTrue(all(r["status"] == "insufficient_data" for r in evaluate(flat)))
        same = [replace(p, futures_mid=p.basket_mid) for p in points]
        self.assertTrue(all(r["status"] == "collinear" for r in evaluate(same)))

    def test_age_is_in_the_baseline(self):
        # A futures return explained entirely by age supplies no extra regressor.
        points = []
        for i, p in enumerate(path(15)):
            age = i % 4
            if i % 40 == 0:
                f = 33_400
            f *= exp((age - 1.5) / 10000)
            points.append(replace(p, futures_mid=f, max_age_s=age))
        self.assertEqual(evaluate(points)[0]["status"], "collinear")

    def test_invalid_inputs(self):
        p = next(path(1))
        with self.assertRaises(ValueError):
            evaluate([p, p])
        with self.assertRaises(ValueError):
            evaluate([p], step_seconds=0)
        for fields in (dict(timestamp=START.replace(tzinfo=None)), dict(max_age_s=-0.1),
                       dict(basket_mid=0), dict(futures_mid=float("nan"))):
            with self.assertRaises(ValueError):
                replace(p, **fields)
