# clear-book

A household's own record of clearing out old furniture. When you move, things
leave in pieces: a sofa sold to the kabadiwala, a bed a scrap app was supposed
to pick up, a chair someone from the building took. This keeps one list of
what is still in the house, who was booked to take it and when, what actually
left and for how much. `report` shows what is still there, money received
against what you hoped for, and flags a booking whose date has passed with
nothing logged, and items that went for less than your ask.

Zero dependencies. Python 3.9+. Single file. Data lives in one JSON store
written with atomic replace.

## The itch

Razorpay's [Fix My Itch](https://razorpay.com/m/fix-my-itch/) initiative
lists (Home Services category, itch score 80.5, verified on the live page on
2026-12-11):

> How do people moving struggle to dispose old furniture?

That list is AI-curated from crowdsourced problems; inclusion is not proof of
market demand. This repo is one small take on one entry. It does not find a
buyer, book anyone or verify anyone. It gives a household a written, dated
list of what is left to clear, who said they would come, and what happened,
so a move-out is not run from memory and phone calls.

## What exists already

A dated look at the landscape (2026-12-11): this is a busy space, mostly
marketplaces and booking apps. A web search that day surfaced The Kabadiwala
(web and app), WastePe, Piko, Reloop and Bengaluru's DClutter civic app for
bulky waste collection. It also surfaced move-out and bulky-waste services
and guides: getreadyout, Mooova, dropcurb, Recycle Coach and Loci. By their
titles and descriptions these take scrap or junk bookings, or explain local
pickup rules; none was installed or tested for this note, so this repo does
not compare features. It makes no uniqueness claim. It differs only in scope,
as far as their descriptions go: free, offline, one file, no account, no
marketplace, and the record is the household's own list across several
pickups from several people.

## Install

Python 3.9 or newer. No dependencies, nothing to install:

```
curl -O https://raw.githubusercontent.com/mehul82099/clear-book/main/clear_book.py
python3 clear_book.py --help
```

## Commands

Use `--file PATH` before the command to pick the store (default
`clear-book.json` in the current folder). The store is created by the first
command that writes.

| Command | What it does |
|---|---|
| `item NAME [--room R] [--qty N] [--ask AMT] [--note T]` | add something to clear out; the id is the name in lowercase with dashes |
| `book ITEM --with WHO --on D --at HH:MM [--fee AMT]` | book a pickup or buyer, and print the booking id (`b1`, `b2`, ...) |
| `miss ITEM --on D` | the booked pickup did not happen |
| `gone ITEM --on D [--got AMT] [--to WHO]` | the item left the house |
| `report [ITEM] --as-of D` | print the list, the money and the flags; read-only |

Rules, all explicit:

- An item has at most one open booking at a time. Book again only after
  logging the first one missed or collected.
- An item leaves the house once. `gone` closes its open booking as collected
  and records who took it (the booking's `--with` unless `--to` is given).
- A missed date and a gone date cannot be before the booking date.
- MISSED PICKUP: an item still in the house whose open booking date is on or
  before the as-of date. A booking dated after the as-of date is not flagged.
- NO BOOKING: an item still in the house with no open booking.
- UNDER ASK: an item that went for less than the ask you set. No ask, no flag.
- Money is what you logged: received (only items gone by the as-of date),
  asked for those items, pickup fees on collected bookings, and the net.
- Amounts are rupees with at most 2 decimals, kept as integer paise. Every
  date is passed in explicitly; the tool never reads the clock.

## A run

Quoted arguments are shown as typed in a shell; the output is verbatim from a
real run (error text goes to stderr and is shown after the command).

```
$ python3 clear_book.py item "Old Sofa" --room "living room" --ask 4000
item old-sofa: Old Sofa, qty 1
$ python3 clear_book.py item "Bed" --room "bedroom 2" --ask 2000
item bed: Bed, qty 1
$ python3 clear_book.py item "Fridge" --room kitchen --ask 3000
item fridge: Fridge, qty 1
$ python3 clear_book.py item "Chair" --room balcony
item chair: Chair, qty 1
$ python3 clear_book.py book "Old Sofa" --with "Sharmaji Kabadi" --on 2026-12-12 --at 10:00
booked b1 for old-sofa with Sharmaji Kabadi on 2026-12-12 10:00
$ python3 clear_book.py gone "Old Sofa" --on 2026-12-12 --got 3500
old-sofa left the house on 2026-12-12, Rs 3500.00 received
$ python3 clear_book.py book "Bed" --with "Ravi Junk" --on 2026-12-11 --at 09:00 --fee 200
booked b2 for bed with Ravi Junk on 2026-12-11 09:00
$ python3 clear_book.py miss "Bed" --on 2026-12-11
booking b2 for bed marked missed on 2026-12-11
$ python3 clear_book.py book "Bed" --with "Piko pickup" --on 2026-12-14 --at 17:30 --fee 150
booked b3 for bed with Piko pickup on 2026-12-14 17:30
$ python3 clear_book.py book "Fridge" --with "Ravi Junk" --on 2026-12-11 --at 09:00
booked b4 for fridge with Ravi Junk on 2026-12-11 09:00
$ python3 clear_book.py report --as-of 2026-12-13
clear-book report as of 2026-12-13
Only what you logged is counted. This is your own record, not a check of anyone.

in the house: 3, gone: 1
  bed (Bed) [bedroom 2] qty 1, ask Rs 2000.00, booked with Piko pickup on 2026-12-14 17:30
  chair (Chair) [balcony] qty 1
  fridge (Fridge) [kitchen] qty 1, ask Rs 3000.00, booked with Ravi Junk on 2026-12-11 09:00
  old-sofa (Old Sofa) [living room] qty 1, gone 2026-12-12, Rs 3500.00 to Sharmaji Kabadi

money: received Rs 3500.00, asked for gone items Rs 4000.00, pickup fees Rs 0.00, net Rs 3500.00
missed pickups logged: 1

flags:
  ! NO BOOKING: chair is still in the house with no booking
  ! MISSED PICKUP: fridge booked with Ravi Junk on 2026-12-11 09:00, still in the house
  ! UNDER ASK: old-sofa went for Rs 3500.00, ask was Rs 4000.00
$ python3 clear_book.py gone "Old Sofa" --on 2026-12-13
error: item 'old-sofa' already left the house on 2026-12-12
```

The last command exits with code 2.

## Limits

- It records what you type. It does not find buyers, book anyone, verify
  anyone, price anything, or know what an item is worth.
- A flag compares two numbers you typed. A lower price may be the right call;
  a booking may have been rescheduled by phone without you logging it.
- `miss` is you deciding it did not happen. The tool cannot know.
- Amounts are in rupees, kept as integer paise. No GST, no receipts.
- It does not store photos of items.
- Single user, one local file. No sync, no backups, no encryption. Item
  names, rooms, notes and who took what are stored in plain text in the JSON
  file.
- Durability is limited to this: the store is written to a temp file and
  swapped in with an atomic replace, so a failed write leaves the old store
  in place. This is tested. Nothing more is claimed.

## Tests

```
python -m unittest -v
```

27 tests, standard library only, no clock or timezone dependence. CI runs on
ubuntu-24.04 and windows-latest with Python 3.9 and 3.13.

## License

MIT. See LICENSE.
