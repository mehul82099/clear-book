#!/usr/bin/env python3
"""clear-book: an offline record of clearing out old furniture.

When you move, old furniture leaves in pieces: some sold, some given away,
some picked up by a scrap dealer who may or may not turn up. This keeps one
list of what is still in the house, who was booked to take it, and what
actually left and for how much.

Zero dependencies, Python 3.9+. Data is one JSON file, replaced atomically.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from decimal import Decimal, InvalidOperation

DEFAULT_FILE = "clear-book.json"


class BookError(Exception):
    pass


def parse_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise BookError("bad date %r, use YYYY-MM-DD" % text)


def parse_time(text):
    try:
        return datetime.strptime(text, "%H:%M").time()
    except ValueError:
        raise BookError("bad time %r, use HH:MM (24-hour)" % text)


def parse_amount(text):
    """Rupee amount to integer paise. Rejects negatives and >2 decimals."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise BookError("bad amount %r" % text)
    if not value.is_finite() or value < 0:
        raise BookError("amount must be zero or more: %r" % text)
    paise = value * 100
    if paise != paise.to_integral_value():
        raise BookError("amount has more than 2 decimals: %r" % text)
    return int(paise)


def fmt_amount(paise):
    sign = "-" if paise < 0 else ""
    paise = abs(paise)
    return "Rs %s%d.%02d" % (sign, paise // 100, paise % 100)


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        raise BookError("name needs letters or digits")
    return s


def load(path):
    if not os.path.exists(path):
        return {"items": {}, "next_booking": 1}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise BookError("cannot read %s: %s" % (path, exc))
    if not isinstance(data, dict) or "items" not in data or "next_booking" not in data:
        raise BookError("%s is not a clear-book file" % path)
    return data


def save(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".clear-book-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def find_item(data, name):
    key = slug(name)
    if key not in data["items"]:
        raise BookError("no item %r, add it first" % name)
    return key


def open_booking(item):
    for booking in item["bookings"]:
        if booking["outcome"] == "open":
            return booking
    return None


def cmd_item(data, args):
    key = slug(args.name)
    if key in data["items"]:
        raise BookError("item %r already exists" % key)
    if args.qty < 1:
        raise BookError("qty must be 1 or more")
    data["items"][key] = {
        "name": args.name,
        "room": args.room or "",
        "qty": args.qty,
        "ask": parse_amount(args.ask) if args.ask is not None else None,
        "note": args.note or "",
        "gone": None,
        "bookings": [],
    }
    print("item %s: %s, qty %d" % (key, args.name, args.qty))


def cmd_book(data, args):
    key = find_item(data, args.item)
    item = data["items"][key]
    if item["gone"] is not None:
        raise BookError("item %r already left the house on %s" % (key, item["gone"]["date"]))
    current = open_booking(item)
    if current is not None:
        raise BookError("item %r already has an open booking with %s on %s; "
                        "log it missed or collected first" % (key, current["with"], current["date"]))
    on = parse_date(args.on)
    at = parse_time(args.at)
    booking_id = "b%d" % data["next_booking"]
    data["next_booking"] += 1
    item["bookings"].append({
        "id": booking_id,
        "with": args.with_,
        "date": on.isoformat(),
        "at": at.strftime("%H:%M"),
        "fee": parse_amount(args.fee) if args.fee is not None else 0,
        "outcome": "open",
        "closed_on": None,
    })
    print("booked %s for %s with %s on %s %s"
          % (booking_id, key, args.with_, on.isoformat(), at.strftime("%H:%M")))


def cmd_miss(data, args):
    key = find_item(data, args.item)
    item = data["items"][key]
    booking = open_booking(item)
    if booking is None:
        raise BookError("item %r has no open booking to mark missed" % key)
    on = parse_date(args.on)
    if on < parse_date(booking["date"]):
        raise BookError("missed date %s is before the booking date %s"
                        % (on.isoformat(), booking["date"]))
    booking["outcome"] = "missed"
    booking["closed_on"] = on.isoformat()
    print("booking %s for %s marked missed on %s" % (booking["id"], key, on.isoformat()))


def cmd_gone(data, args):
    key = find_item(data, args.item)
    item = data["items"][key]
    if item["gone"] is not None:
        raise BookError("item %r already left the house on %s" % (key, item["gone"]["date"]))
    on = parse_date(args.on)
    got = parse_amount(args.got) if args.got is not None else 0
    booking = open_booking(item)
    if booking is not None:
        if on < parse_date(booking["date"]):
            raise BookError("gone date %s is before the booking date %s"
                            % (on.isoformat(), booking["date"]))
        booking["outcome"] = "collected"
        booking["closed_on"] = on.isoformat()
    item["gone"] = {
        "date": on.isoformat(),
        "got": got,
        "to": args.to or (booking["with"] if booking is not None else ""),
    }
    print("%s left the house on %s, %s received" % (key, on.isoformat(), fmt_amount(got)))


def item_state(item, as_of):
    """Return ('gone'|'in house', gone_record_or_None) as of a date."""
    gone = item["gone"]
    if gone is not None and parse_date(gone["date"]) <= as_of:
        return "gone", gone
    return "in house", None


def cmd_report(data, args):
    as_of = parse_date(args.as_of)
    keys = sorted(data["items"])
    if args.item:
        keys = [find_item(data, args.item)]
    print("clear-book report as of %s" % as_of.isoformat())
    print("Only what you logged is counted. This is your own record, not a check of anyone.")
    if not keys:
        print("no items yet")
        return
    in_house = []
    gone_list = []
    flags = []
    received = 0
    asked_gone = 0
    fees = 0
    missed = 0
    for key in keys:
        item = data["items"][key]
        state, gone = item_state(item, as_of)
        booking = open_booking(item)
        booking_due = booking is not None and parse_date(booking["date"]) <= as_of
        if state == "gone":
            gone_list.append((key, item, gone))
            received += gone["got"]
            if item["ask"] is not None:
                asked_gone += item["ask"]
                if gone["got"] < item["ask"]:
                    flags.append("UNDER ASK: %s went for %s, ask was %s"
                                 % (key, fmt_amount(gone["got"]), fmt_amount(item["ask"])))
        else:
            in_house.append((key, item, booking))
            if booking is None:
                flags.append("NO BOOKING: %s is still in the house with no booking" % key)
            elif booking_due:
                flags.append("MISSED PICKUP: %s booked with %s on %s %s, still in the house"
                             % (key, booking["with"], booking["date"], booking["at"]))
        for b in item["bookings"]:
            if b["outcome"] == "missed":
                missed += 1
            if b["outcome"] == "collected" and b["closed_on"] is not None \
                    and parse_date(b["closed_on"]) <= as_of:
                fees += b["fee"]
    print("")
    print("in the house: %d, gone: %d" % (len(in_house), len(gone_list)))
    for key, item, booking in in_house:
        line = "  %s (%s) [%s] qty %d" % (key, item["name"], item["room"] or "-", item["qty"])
        if item["ask"] is not None:
            line += ", ask %s" % fmt_amount(item["ask"])
        if booking is not None:
            line += ", booked with %s on %s %s" % (booking["with"], booking["date"], booking["at"])
        print(line)
    for key, item, gone in gone_list:
        line = "  %s (%s) [%s] qty %d, gone %s, %s" % (
            key, item["name"], item["room"] or "-", item["qty"], gone["date"],
            fmt_amount(gone["got"]))
        if gone["to"]:
            line += " to %s" % gone["to"]
        print(line)
    print("")
    print("money: received %s, asked for gone items %s, pickup fees %s, net %s"
          % (fmt_amount(received), fmt_amount(asked_gone), fmt_amount(fees),
             fmt_amount(received - fees)))
    print("missed pickups logged: %d" % missed)
    if flags:
        print("")
        print("flags:")
        for flag in flags:
            print("  ! %s" % flag)
    else:
        print("no flags")


def build_parser():
    p = argparse.ArgumentParser(prog="clear_book.py",
                                description="Offline record of clearing out old furniture.")
    p.add_argument("--file", default=DEFAULT_FILE, help="data file (default %s)" % DEFAULT_FILE)
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("item", help="add something to clear out")
    a.add_argument("name")
    a.add_argument("--room")
    a.add_argument("--qty", type=int, default=1)
    a.add_argument("--ask", help="amount you hope to get")
    a.add_argument("--note")

    b = sub.add_parser("book", help="book a pickup or buyer for an item")
    b.add_argument("item")
    b.add_argument("--with", dest="with_", required=True, help="who is coming: buyer, scrap dealer, NGO")
    b.add_argument("--on", required=True, help="date YYYY-MM-DD")
    b.add_argument("--at", required=True, help="time HH:MM")
    b.add_argument("--fee", help="amount you pay them to take it")

    m = sub.add_parser("miss", help="the booked pickup did not happen")
    m.add_argument("item")
    m.add_argument("--on", required=True, help="date you gave up on it YYYY-MM-DD")

    g = sub.add_parser("gone", help="record that the item left the house")
    g.add_argument("item")
    g.add_argument("--on", required=True, help="date it left YYYY-MM-DD")
    g.add_argument("--got", help="amount you received")
    g.add_argument("--to", help="who took it, if not the booking")

    r = sub.add_parser("report", help="print the list and flags")
    r.add_argument("item", nargs="?")
    r.add_argument("--as-of", required=True, help="date YYYY-MM-DD")
    return p


HANDLERS = {
    "item": cmd_item,
    "book": cmd_book,
    "miss": cmd_miss,
    "gone": cmd_gone,
    "report": cmd_report,
}


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        data = load(args.file)
        HANDLERS[args.command](data, args)
        if args.command != "report":
            save(args.file, data)
    except BookError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
