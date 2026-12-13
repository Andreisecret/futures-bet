"""Synthetic fragments of the two Romanian public displays. Never access the network."""

from datetime import date
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, MagicMock

from betf.capture import capture, parse, DETAILS, DAY


SYMBOL = "BET26DEC"
SESSION = date(2026, 12, 11)


def grid(rows):
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in rows
    ) + "</table>"


DETAIL = grid([
    ["Simbol:", "<b>BET26DEC</b>"], ["Activ suport", "BET"],
    ["Valoare activ suport", "34.226,4800"], ["Preț de decontare", "34.000,0000"],
    ["Pozitii deschise", "6"], ["Bid / Ask", "34.000,0000 / 35.500,0000"],
    ["Bid / Ask Vol.", "1&nbsp;/ 70"], ["Pret referinta", "34.750,0000"],
    ["Data/ora", "11.12.2026 18:00:02"], ["Ultimul pret", "34.000,0000"],
    ["Data/ora", "11.12.2026 16:50:15"], ["Data start tranzactionare", "26.11.2026"],
    ["Data scadentei", "18.12.2026"],
])
HEADER = ["Simbol", "Piata", "Pret", "Var. (%)", "Ora", "Desch.", "Max.", "Min.",
          "Mediu", "Valoare", "Volum", "Nr. tranz.", "Pozitii deschise", "Pret de decontare"]
ROW = ["<a>BET26DEC</a>", "REGF", "34.000,0000", "-2,16", "16:50:15",
       "34.000", "34.000", "34.000", "34.000", "6.800,00", "2", "1", "6", "34.000"]
DAILY = "<span>Ultima actualizare:</span> 11.12.2026 18:00:00" + grid([HEADER, ROW])


class CaptureTests(unittest.TestCase):
    def test_extract(self):
        x = parse(SYMBOL, SESSION, grid([[DETAIL]]), DAILY)
        self.assertEqual((x["spot"], x["bid"], x["ask"]), (34226.48, 34000, 35500))
        self.assertEqual((x["bid_size"], x["ask_size"]), (1, 70))
        self.assertEqual((x["reference"], x["settlement"], x["open_interest"]), (34750, 34000, 6))
        self.assertEqual((x["turnover_ron"], x["trades"], x["contracts"]), (6800, 1, 2))
        self.assertEqual(x["quote_at"], "2026-12-11T18:00:02")
        self.assertEqual(x["last_at"], "2026-12-11T16:50:15")
        self.assertFalse(x["synchronized"])

    def test_unavailable_summary_is_not_zero(self):
        for daily, present in [(DAILY.replace(grid([HEADER, ROW]), grid([HEADER])), False),
                               (DAILY.replace(grid([HEADER, ROW]), grid([HEADER, ROW[:9] + ["", "-", ""] + ROW[12:]])), True)]:
            x = parse(SYMBOL, SESSION, DETAIL, daily)
            self.assertEqual(x["summary_row_present"], present)
            self.assertIsNone(x["trades"])
            self.assertIsNone(x["contracts"])
            self.assertIsNone(x["turnover_ron"])

    def test_stale_trade_explicit_zero_and_missing_quote(self):
        detail = DETAIL.replace("11.12.2026 16:", "03.12.2026 16:").replace(
            "34.000,0000 / 35.500,0000", "- / 35.500,0000").replace("1&nbsp;/ 70", "- / 70")
        daily = DAILY.replace(grid([HEADER, ROW]), grid([HEADER, ROW[:9] + ["0,00", "0", "0"] + ROW[12:]]))
        x = parse(SYMBOL, SESSION, detail, daily)
        self.assertEqual((x["contracts"], x["trades"], x["turnover_ron"]), (0, 0, 0))
        self.assertEqual(x["last_at"], "2026-12-03T16:50:15")
        self.assertIsNone(x["bid"])
        self.assertIsNone(x["bid_size"])
        with self.assertRaises(ValueError):
            parse(SYMBOL, SESSION, detail, DAILY)

    def test_fail_closed(self):
        for detail, daily in [
            (DETAIL.replace("BET26DEC", "BET27MAR"), DAILY),
            (DETAIL.replace("18.12.2026", "19.03.2027"), DAILY),
            (DETAIL.replace("18:00:02", "17:59:59"), DAILY),
            (DETAIL.replace("11.12.2026 18:", "10.12.2026 18:"), DAILY),
            (DETAIL.replace("34.226,4800", "34,226.4800"), DAILY),
            (DETAIL, DAILY.replace("18:00:00", "13:25:00")),
            (DETAIL, DAILY.replace("11.12.2026", "10.12.2026")),
            (DETAIL, DAILY.replace("16:50:15", "16:50:14")),
            (DETAIL, DAILY.replace("REGF", "REGS")),
            (DETAIL, DAILY.replace("Nr. tranz.", "different")),
            (DETAIL, DAILY.replace(">6<", ">5<")),
        ]:
            with self.subTest(detail=detail, daily=daily), self.assertRaises(ValueError):
                parse(SYMBOL, SESSION, detail, daily)

    @patch("betf.capture.urlopen")
    def test_archive(self, fetch):
        def response(page):
            mock = MagicMock()
            mock.__enter__.return_value = mock
            mock.read.return_value = page.encode()
            mock.headers.get_content_charset.return_value = "utf-8"
            return mock

        fetch.side_effect = [response(DETAIL), response(DAILY)]
        with TemporaryDirectory() as tmp:
            path = capture(SYMBOL, SESSION, tmp)
            self.assertEqual(path.parent, Path(tmp) / "2026-12-11")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["sources"]["summary"]["url"], DAY)
            self.assertEqual(data["sources"]["instrument"]["url"], DETAILS.format(SYMBOL))
            self.assertEqual(data["sources"]["instrument"]["sha256"], hashlib.sha256(DETAIL.encode()).hexdigest())
            self.assertTrue(data["sources"]["instrument"]["retrieved_utc"].endswith("+00:00"))


if __name__ == "__main__":
    unittest.main()
