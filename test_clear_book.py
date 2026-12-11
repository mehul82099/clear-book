import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import clear_book as cb


def run(path, *argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cb.main(["--file", path] + list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "book.json")

    def r(self, *argv):
        return run(self.path, *argv)


class Parsing(unittest.TestCase):
    def test_amount_paise(self):
        self.assertEqual(cb.parse_amount("4000"), 400000)
        self.assertEqual(cb.parse_amount("12.5"), 1250)
        self.assertEqual(cb.fmt_amount(1250), "Rs 12.50")

    def test_amount_rejects(self):
        for bad in ("-1", "abc", "1.234", "NaN", "Infinity"):
            with self.assertRaises(cb.BookError):
                cb.parse_amount(bad)

    def test_slug(self):
        self.assertEqual(cb.slug("Old Sofa (3 seater)"), "old-sofa-3-seater")
        with self.assertRaises(cb.BookError):
            cb.slug("!!!")

    def test_date_and_time(self):
        with self.assertRaises(cb.BookError):
            cb.parse_date("2026-12-32")
        with self.assertRaises(cb.BookError):
            cb.parse_time("9am")


class Items(Base):
    def test_add_item(self):
        code, out, _ = self.r("item", "Old Sofa", "--room", "living room", "--ask", "4000")
        self.assertEqual(code, 0)
        self.assertIn("item old-sofa: Old Sofa, qty 1", out)
        with open(self.path) as fh:
            data = json.load(fh)
        self.assertEqual(data["items"]["old-sofa"]["ask"], 400000)

    def test_duplicate_item(self):
        self.r("item", "Sofa")
        code, _, err = self.r("item", "sofa")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_bad_qty(self):
        code, _, err = self.r("item", "Chair", "--qty", "0")
        self.assertEqual(code, 2)
        self.assertIn("qty must be 1 or more", err)

    def test_unknown_item_everywhere(self):
        for argv in (["book", "ghost", "--with", "X", "--on", "2026-12-01", "--at", "10:00"],
                     ["miss", "ghost", "--on", "2026-12-01"],
                     ["gone", "ghost", "--on", "2026-12-01"]):
            code, _, err = self.r(*argv)
            self.assertEqual(code, 2)
            self.assertIn("add it first", err)


class Bookings(Base):
    def setUp(self):
        super().setUp()
        self.r("item", "Fridge", "--room", "kitchen")

    def test_book_and_single_open_booking(self):
        code, out, _ = self.r("book", "Fridge", "--with", "Ravi Junk", "--on", "2026-12-09", "--at", "09:00")
        self.assertEqual(code, 0)
        self.assertIn("booked b1 for fridge with Ravi Junk on 2026-12-09 09:00", out)
        code, _, err = self.r("book", "Fridge", "--with", "Other", "--on", "2026-12-10", "--at", "10:00")
        self.assertEqual(code, 2)
        self.assertIn("already has an open booking", err)

    def test_miss_requires_booking(self):
        code, _, err = self.r("miss", "Fridge", "--on", "2026-12-09")
        self.assertEqual(code, 2)
        self.assertIn("no open booking", err)

    def test_miss_before_booking_date(self):
        self.r("book", "Fridge", "--with", "Ravi", "--on", "2026-12-09", "--at", "09:00")
        code, _, err = self.r("miss", "Fridge", "--on", "2026-12-08")
        self.assertEqual(code, 2)
        self.assertIn("before the booking date", err)

    def test_miss_then_book_again(self):
        self.r("book", "Fridge", "--with", "Ravi", "--on", "2026-12-09", "--at", "09:00")
        self.assertEqual(self.r("miss", "Fridge", "--on", "2026-12-09")[0], 0)
        code, out, _ = self.r("book", "Fridge", "--with", "Sharmaji", "--on", "2026-12-11", "--at", "11:00")
        self.assertEqual(code, 0)
        self.assertIn("booked b2", out)

    def test_gone_closes_booking(self):
        self.r("book", "Fridge", "--with", "Ravi", "--on", "2026-12-09", "--at", "09:00", "--fee", "200")
        code, out, _ = self.r("gone", "Fridge", "--on", "2026-12-09", "--got", "1500")
        self.assertEqual(code, 0)
        self.assertIn("fridge left the house on 2026-12-09, Rs 1500.00 received", out)
        with open(self.path) as fh:
            data = json.load(fh)
        self.assertEqual(data["items"]["fridge"]["bookings"][0]["outcome"], "collected")

    def test_gone_twice_and_booking_after_gone(self):
        self.r("gone", "Fridge", "--on", "2026-12-09", "--got", "1500")
        code, _, err = self.r("gone", "Fridge", "--on", "2026-12-10")
        self.assertEqual(code, 2)
        self.assertIn("already left the house", err)
        code, _, err = self.r("book", "Fridge", "--with", "X", "--on", "2026-12-11", "--at", "10:00")
        self.assertEqual(code, 2)
        self.assertIn("already left the house", err)

    def test_gone_before_booking_date(self):
        self.r("book", "Fridge", "--with", "Ravi", "--on", "2026-12-09", "--at", "09:00")
        code, _, err = self.r("gone", "Fridge", "--on", "2026-12-08")
        self.assertEqual(code, 2)
        self.assertIn("before the booking date", err)


class Report(Base):
    def setUp(self):
        super().setUp()
        self.r("item", "Old Sofa", "--room", "living room", "--ask", "4000")
        self.r("item", "Bed", "--ask", "2000")
        self.r("item", "Chair")
        self.r("item", "Fridge", "--room", "kitchen", "--ask", "3000")
        self.r("book", "Old Sofa", "--with", "Sharmaji Kabadi", "--on", "2026-12-13", "--at", "10:00")
        self.r("book", "Bed", "--with", "Ravi Junk", "--on", "2026-12-09", "--at", "09:00", "--fee", "200")
        self.r("gone", "Bed", "--on", "2026-12-09", "--got", "500")
        self.r("book", "Fridge", "--with", "Ravi Junk", "--on", "2026-12-09", "--at", "09:00")

    def test_flags_and_money(self):
        code, out, _ = self.r("report", "--as-of", "2026-12-12")
        self.assertEqual(code, 0)
        self.assertIn("in the house: 3, gone: 1", out)
        self.assertIn("MISSED PICKUP: fridge booked with Ravi Junk on 2026-12-09 09:00, still in the house", out)
        self.assertIn("NO BOOKING: chair is still in the house with no booking", out)
        self.assertIn("UNDER ASK: bed went for Rs 500.00, ask was Rs 2000.00", out)
        self.assertIn("money: received Rs 500.00, asked for gone items Rs 2000.00, "
                      "pickup fees Rs 200.00, net Rs 300.00", out)
        self.assertIn("missed pickups logged: 0", out)
        self.assertNotIn("MISSED PICKUP: old-sofa", out)

    def test_room_shown_per_item(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-12")
        self.assertIn("chair (Chair) [-] qty 1", out)
        self.assertIn("old-sofa (Old Sofa) [living room] qty 1", out)
        self.assertIn("fridge (Fridge) [kitchen] qty 1", out)

    def test_as_of_before_anything(self):
        code, out, _ = self.r("report", "--as-of", "2026-12-01")
        self.assertEqual(code, 0)
        self.assertIn("in the house: 4, gone: 0", out)
        self.assertIn("money: received Rs 0.00", out)
        self.assertIn("NO BOOKING: chair", out)
        self.assertNotIn("MISSED PICKUP", out)
        self.assertNotIn("UNDER ASK", out)

    def test_missed_booking_counted(self):
        self.r("item", "Almirah")
        self.r("book", "Almirah", "--with", "First Dealer", "--on", "2026-12-05", "--at", "10:00")
        self.r("miss", "Almirah", "--on", "2026-12-05")
        self.r("book", "Almirah", "--with", "Second Dealer", "--on", "2026-12-14", "--at", "10:00")
        _, out, _ = self.r("report", "Almirah", "--as-of", "2026-12-12")
        self.assertIn("missed pickups logged: 1", out)
        self.assertNotIn("MISSED PICKUP", out)
        self.assertIn("booked with Second Dealer on 2026-12-14 10:00", out)

    def test_future_booking_not_flagged(self):
        _, out, _ = self.r("report", "Old Sofa", "--as-of", "2026-12-12")
        self.assertNotIn("MISSED PICKUP", out)

    def test_single_item_report(self):
        _, out, _ = self.r("report", "Chair", "--as-of", "2026-12-12")
        self.assertIn("in the house: 1, gone: 0", out)
        self.assertNotIn("bed", out)

    def test_report_is_read_only(self):
        with open(self.path, "rb") as fh:
            before = fh.read()
        self.r("report", "--as-of", "2026-12-12")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)

    def test_empty_book(self):
        empty = os.path.join(self.dir.name, "empty.json")
        code, out, _ = run(empty, "report", "--as-of", "2026-12-12")
        self.assertEqual(code, 0)
        self.assertIn("no items yet", out)
        self.assertFalse(os.path.exists(empty))

    def test_gone_without_booking_and_to(self):
        self.r("gone", "Chair", "--on", "2026-12-10", "--to", "neighbour")
        _, out, _ = self.r("report", "Chair", "--as-of", "2026-12-12")
        self.assertIn("gone 2026-12-10, Rs 0.00 to neighbour", out)
        self.assertNotIn("NO BOOKING", out)


class Durability(Base):
    def test_failed_write_keeps_old_file(self):
        self.r("item", "Sofa")
        with open(self.path, "rb") as fh:
            before = fh.read()
        with mock.patch("os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                run(self.path, "item", "Table")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)
        leftovers = [n for n in os.listdir(self.dir.name) if n.startswith(".clear-book-")]
        self.assertEqual(leftovers, [])

    def test_corrupt_file(self):
        with open(self.path, "w") as fh:
            fh.write("{not json")
        code, _, err = self.r("report", "--as-of", "2026-12-12")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_missing_required_arg_exit_2(self):
        self.assertEqual(self.r("book", "Sofa")[0], 2)


if __name__ == "__main__":
    unittest.main()
