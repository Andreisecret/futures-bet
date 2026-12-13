import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from betf.study import daily, read, run, DATA
from betf.replay import replay


class StudyTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.stats = run(self.out)

    def test_mark_and_transaction_have_different_comparators(self):
        self.assertEqual(self.stats["final_last_vs_previous_trade_bp"], 0)
        self.assertAlmostEqual(self.stats["final_last_vs_reference_bp"], -215.82734, places=4)

    def test_partial_identification(self):
        proof = self.stats["launch"]
        self.assertEqual(proof["compatible_ordered_price_vectors"], 884)
        self.assertEqual(proof["intermediate_ceiling"], 33160)
        self.assertEqual(proof["discount_contracts"], 10)
        self.assertAlmostEqual(proof["min_basis_jump_points"], 351.76)
        self.assertEqual(proof["vwap_ex_last"], 33007)

    def test_five_trade_days_no_forward_fill(self):
        days = read(self.out / "daily.csv")
        self.assertEqual([r["sign"] for r in days if r["last"]],
                         ["premium", "ambiguous", "ambiguous", "discount", "discount"])
        self.assertEqual(len([d for d in days if d["sign"] == "no_trade"]), 5)
        self.assertEqual(days[-2]["last_close_bp"], "")
        self.assertGreater(float(days[-2]["mark_close_bp"]), 0)
        self.assertEqual(self.stats["min_contracts"], 17)
        days[-2]["last"] = "34000"
        with self.assertRaises(ValueError):
            list(daily(days, {r["symbol"]: r for r in read(DATA / "series.csv")}))

    def test_capitalization_and_capacity(self):
        self.assertAlmostEqual(self.stats["reconstructed_index"], 34226.48, places=5)
        stocks = read(self.out / "components.csv")
        for side, expected in zip(("bid", "ask"), ({"M", "ONE"}, {"TRP"})):
            self.assertEqual({s["symbol"] for s in stocks if float(s[side + "_capacity"]) < 1}, expected)
        raw = read(self.out / "replication.csv")[0]
        self.assertAlmostEqual(float(raw["lower"]), 34138.52221, places=4)
        self.assertAlmostEqual(float(raw["upper"]), 34298.94855, places=4)
        self.assertEqual(raw["buy_depth"], "0")
        self.assertEqual(raw["sell_depth"], "0")
        self.assertEqual(read(self.out / "filters.csv")[0]["executable_frequency"], "")

    def test_clocks(self):
        quotes = read(self.out / "quotes.csv")
        self.assertEqual(float(quotes[1]["age_minutes"]), 90)
        self.assertEqual(quotes[2]["age_minutes"], "")
        self.assertAlmostEqual(float(quotes[-1]["age_minutes"]), 69 + 47/60)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        path = DATA.parent / "examples" / "synthetic.jsonl"
        self.books = [json.loads(l) for l in path.read_text().splitlines()]

    def test_delay_and_missing_target(self):
        rows, screens, runs, tests = replay(self.books, step=1)
        self.assertEqual(rows[0]["sell_delayed_qty"], 5)
        self.assertEqual(rows[1]["sell_delayed_qty"], 0)
        self.assertIsNone(rows[-1]["sell_delayed_qty"])
        self.assertEqual(screens[0]["delayed_positive"], 1)
        self.assertEqual(runs[0]["observed_span_s"], 1)
        self.assertEqual(tests[0]["status"], "insufficient_data")

    def test_reject_panel_and_duplicate(self):
        with self.assertRaises(ValueError):
            replay([dict(self.books[0], phase="closed")])
        with self.assertRaises(ValueError):
            replay(self.books * 2)

    def test_contract_boundary(self):
        other = dict(self.books[1], symbol="OTHER")
        rows, _, _, _ = replay([self.books[0], other])
        self.assertTrue(all(r["delay_s"] is None for r in rows))
