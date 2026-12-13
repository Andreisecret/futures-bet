"""Synthetic two-stock books. No observations from the BET sample."""

import unittest
from math import exp

from betf.bounds import delayed, evaluate


def book(second=0, bid=105):
    ts = f"2026-12-01T10:00:{second:02d}+02:00"
    return {
        "symbol": "TEST", "ts": ts, "expiry": "2026-12-11T10:00:00+02:00",
        "multiplier": 2, "funding_rate": 0, "reinvestment_rate": 0,
        "stock_fee_bps": 0, "future_fee": 0,
        "future": {"ts": ts, "bid": bid, "ask": bid + 1, "bid_size": 9, "ask_size": 8},
        "universe": ["A", "B"],
        "stocks": [
            {"symbol": "A", "ts": ts, "shares": 4, "bid": 20, "ask": 21,
             "bid_size": 32, "ask_size": 20, "borrow_rate": 0, "borrow_qty": 12},
            {"symbol": "B", "ts": ts, "shares": 2, "bid": 60, "ask": 61,
             "bid_size": 9, "ask_size": 12, "borrow_rate": 0, "borrow_qty": 10},
        ],
    }


class BoundsTests(unittest.TestCase):
    def test_sell_futures_at_bid_buy_each_stock_at_ask(self):
        x = book()
        x["future"]["last"] = 150
        out = evaluate(x)
        self.assertEqual((out["lower"], out["basket_mid"], out["upper"]), (100, 101.5, 103))
        self.assertEqual((out["sell_edge"], out["sell_edge_ron"]), (2, 4))
        self.assertEqual((out["sell_depth"], out["sell_qty"], out["buy_qty"]), (5, 5, 0))
        x["future"]["bid_size"] = 1
        self.assertEqual(evaluate(x)["sell_qty"], 1)

    def test_buy_futures_at_ask_sell_each_stock_at_bid(self):
        x = book(bid=98)
        out = evaluate(x)
        self.assertEqual((out["buy_edge"], out["buy_edge_ron"]), (1, 2))
        self.assertEqual((out["buy_depth"], out["buy_borrow"], out["buy_qty"]), (4, 3, 3))
        x["stocks"][0]["borrow_qty"] = 0
        self.assertEqual(evaluate(x)["buy_qty"], 0)

    def test_unknown_loan_terms_are_distinct_from_unprofitable_quotes(self):
        x = book(bid=98)
        del x["stocks"][0]["borrow_qty"]
        out = evaluate(x)
        self.assertIsNone(out["buy_borrow"])
        self.assertEqual((out["buy_edge"], out["buy_qty"]), (1, 0))
        del x["stocks"][1]["borrow_rate"]
        out = evaluate(x)
        self.assertIsNone(out["lower"])
        self.assertIsNone(out["buy_edge"])
        self.assertEqual(out["upper"], 103)

    def test_directional_carry_fees_and_loan(self):
        x = book()
        x.update(funding_rate=.08, reinvestment_rate=.04, stock_fee_bps=10, future_fee=2)
        x["stocks"][0]["borrow_rate"] = .1
        out = evaluate(x)
        t = 10 / 365
        self.assertAlmostEqual(out["upper"], (206 * exp(.08 * t) + .206 + 2) / 2)
        self.assertAlmostEqual(out["lower"], (200 * exp(.04 * t) - 80 * .1 * t - .2 - 2) / 2)

    def test_dividend_cutoffs_and_payment_after_expiry(self):
        x = book()
        x.update(funding_rate=.1, reinvestment_rate=.05)
        d = {"known": x["ts"], "ex": "2026-12-03T10:00:00+02:00",
             "pay": "2026-12-16T10:00:00+02:00", "amount": 1}
        x["stocks"][0]["dividends"] = [
            d, dict(d, pay="2026-12-05T10:00:00+02:00"), dict(d, ex=x["ts"]),
            dict(d, known=book(1)["ts"]), dict(d, ex="2026-12-12T10:00:00+02:00"),
        ]
        out = evaluate(x)
        for field, price, rate in [("upper", 103, .1), ("lower", 100, .05)]:
            expected = price * exp(rate * 10 / 365) - 2 * (exp(-5*rate/365) + exp(6*rate/365))
            self.assertAlmostEqual(out[field], expected)

    def test_lot_constraints_use_exact_arithmetic(self):
        x = book()
        x["stocks"][0].update(shares="1.5", lot=2)
        x["stocks"][1].update(shares="1/3")
        out = evaluate(x)
        self.assertEqual((out["lot_contracts"], out["sell_depth"], out["sell_qty"]), (12, 9, 0))
        x["stocks"][0]["lot"] = 1
        self.assertEqual(evaluate(x)["sell_qty"], 6)

    def test_skew_and_age_apply_independently(self):
        x = book(4)
        x["stocks"][1]["ts"] = "2026-12-01T08:00:01Z"
        out = evaluate(x)
        self.assertEqual((out["mean_stock_age_s"], out["skew_s"]), (1.5, 3))
        self.assertFalse(out["fresh"])
        self.assertEqual(out["sell_qty"], 0)
        self.assertTrue(evaluate(x, max_skew_s=3)["fresh"])
        x = book()
        x["ts"] = book(6)["ts"]
        self.assertEqual(evaluate(x)["skew_s"], 0)
        self.assertFalse(evaluate(x)["fresh"])

    def test_bad_books_and_future_information(self):
        for patch in ({"symbol": "A"}, {"ts": book(1)["ts"]}, {"ts": "2026-12-01"},
                      {"bid": 62}, {"ask_size": -1}, {"bid_size": .5}, {"shares": 0},
                      {"bid": float("nan")}, {"borrow_rate": -1}):
            x = book()
            x["stocks"][1].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                evaluate(x)
        x = book()
        x["stocks"].pop()
        with self.assertRaises(ValueError):
            evaluate(x)

    def test_delay_reprices_both_legs_and_limits_quantity(self):
        x, y = book(), book(1)
        x["future"]["bid_size"] = 2
        self.assertEqual(delayed(x, y, 1)["sell_qty"], 2)
        y["stocks"][0]["ask_size"] = 4
        self.assertEqual(delayed(x, y, 1)["sell_qty"], 1)
        y["stocks"][0]["ask"] = 22
        self.assertEqual(delayed(x, y, 1)["sell_qty"], 0)
        out = delayed(x, book(1, bid=98), 1)
        self.assertEqual((out["sell_qty"], out["buy_qty"]), (0, 0))

    def test_delay_checks_time_contract_and_freshness(self):
        for y in [book(), book(3), dict(book(1), symbol="OTHER")]:
            with self.assertRaises(ValueError):
                delayed(book(), y, 1)
        stale = book()
        stale["ts"] = book(6)["ts"]
        self.assertEqual(delayed(book(), stale, 6)["sell_qty"], 0)


if __name__ == "__main__":
    unittest.main()
