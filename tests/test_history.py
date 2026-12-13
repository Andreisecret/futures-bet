"""Fixture captures are synthetic, with no external reads beyond the launch data."""

from datetime import date, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from betf.history import history


def fixture(day="2026-12-15", **changes):
    row = dict(symbol="BET26DEC", session=day, expiry="2026-12-18",
               timezone="Europe/Bucharest", synchronized=False, spot=34226.48,
               quote_at=day + "T18:00:02", summary_at=day + "T18:00:00",
               bid=34000, ask=35500, bid_size=1, ask_size=70,
               last_at=day + "T16:50:15", last_price=34000, reference=34750,
               settlement=34000, open_interest=6, summary_row_present=True,
               trades=1, contracts=2, turnover_ron=6800)
    return dict(row, **changes)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.calendar = self.directory / "calendar.csv"
        self.calendar.write_text("date\n2026-12-14\n2026-12-15\n2026-12-16\n", encoding="utf-8")

    def save(self, name, data):
        (self.directory / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")

    def test_calendar_and_basis_from_launch_sample(self):
        rows = history(self.directory)
        self.assertAlmostEqual(rows[-1]["last_close_bp"], -66.17, places=2)
        self.assertIsNone(rows[-2]["last_close_bp"])
        self.assertAlmostEqual(rows[-2]["settlement_close_bp"], 66.42, places=2)
        self.assertAlmostEqual(rows[-1]["spread_bp_mid"], 431.65, places=2)
        self.assertEqual(rows[1]["quote_last_age_min"], 90)
        self.assertEqual(rows[-1]["evidence"], "PM+REGF")

    def test_calendar_required_for_new_sessions(self):
        self.assertEqual(len(history(self.directory)), 10)
        self.save("new", fixture())
        with self.assertRaisesRegex(ValueError, "calendar"):
            history(self.directory)
        for days in ("2026-12-15\n2026-12-15", "2026-12-15\n2026-12-14", "2026-12-13"):
            self.calendar.write_text("date\n" + days, encoding="utf-8")
            with self.assertRaises(ValueError):
                history(self.directory, self.calendar)

    def test_missing_and_multiple_series(self):
        self.save("new", fixture())
        self.save("mar", fixture(symbol="BET27MAR", expiry="2027-03-19", ask=36500))
        rows = history(self.directory, self.calendar)
        self.assertEqual([x["session_no"] for x in rows[10:]], [11, 12, 12, 13, 13])
        self.assertEqual(rows[10]["status"], "missing")
        self.assertEqual(rows[10]["trades"], "")
        self.assertEqual(rows[11]["first_seen"], 0)
        self.assertEqual(rows[12]["first_seen"], 1)
        self.assertEqual(rows[12]["symbol"], "BET27MAR")
        self.assertEqual(rows[12]["ask"], 36500)
        self.assertEqual(rows[-1]["status"], "missing")
        self.assertEqual(rows[-1]["volume"], "")

    def test_stale_trade_and_missing_counts(self):
        self.save("stale", fixture(last_at="2026-12-11T16:50:15", trades=0, contracts=0, turnover_ron=0))
        self.save("missing", fixture(day="2026-12-16", last_at="2026-12-11T16:50:15",
                                     summary_row_present=False, trades=None, contracts=None, turnover_ron=None))
        stale, missing = history(self.directory, self.calendar)[-2:]
        self.assertEqual((stale["traded"], stale["volume"], stale["last"]), (0, 0, ""))
        self.assertEqual(stale["last_price"], 34000)
        self.assertEqual((missing["traded"], missing["volume"], missing["last"]), ("", "", ""))

    def test_deduplicate_and_conflict(self):
        self.save("a", fixture(sources={"retrieved_utc": "a"}))
        self.save("b", fixture(sources={"retrieved_utc": "b"}))
        self.assertEqual(len(history(self.directory, self.calendar)), 13)
        self.save("b", fixture(ask=35000))
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            history(self.directory, self.calendar)

    def test_frozen_overlap(self):
        self.save("a", fixture("2026-12-11"))
        last = history(self.directory)[-1]
        self.assertEqual((last["status"], last["session_no"]), ("frozen", 10))
        self.save("a", fixture("2026-12-11", bid_size=5))
        with self.assertRaisesRegex(ValueError, "Conflict"):
            history(self.directory)

    def test_unsuitable_capture(self):
        for change in (dict(contracts=0), dict(contracts=-2), dict(spot=0),
                       dict(quote_at="2026-12-15T17:59:00"), dict(symbol="BET26JAN"),
                       dict(symbol="BET27MAR"), dict(expiry="2026-12-17")):
            self.save("a", fixture(**change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                history(self.directory, self.calendar)

    def test_limit_and_no_known_series(self):
        # Artificial calendar to exercise the cutoff, not an actual BVB calendar.
        days = (date(2026, 12, 14) + timedelta(days=n) for n in range(150))
        self.calendar.write_text("date\n" + "".join(f"{d}\n" for d in days if d.weekday() < 5),
                                 encoding="utf-8")
        rows = history(self.directory, self.calendar)
        self.assertEqual(len(rows), 100)
        self.assertEqual((rows[15]["symbol"], rows[15]["status"]), ("", "missing"))
        self.assertEqual(rows[-1]["session_no"], 100)
