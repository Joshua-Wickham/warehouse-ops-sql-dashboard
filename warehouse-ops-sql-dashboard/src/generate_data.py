"""Generate a realistic, fully synthetic warehouse dataset in SQLite.

No real company data is used. Volumes are tuned so the site ships roughly
$1M of product per business day, which is a typical mid-size distribution site.

Usage:
    python src/generate_data.py --db data/warehouse.db --days 90 --seed 42
"""

from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CUSTOMERS = [
    ("Apex Semiconductor", "Northeast"), ("Bluewater Aerospace", "Southeast"),
    ("Cobalt Medical Devices", "Midwest"), ("Delta Fabrication", "Northeast"),
    ("Evergreen Energy", "West"), ("Falcon Optics", "West"),
    ("Granite Industrial", "Midwest"), ("Harbor Coatings", "Southeast"),
    ("Ironclad Tooling", "Northeast"), ("Juniper Labs", "West"),
]
SUPPLIERS = ["Allied Metals Supply", "Brightline Chemicals", "Crestview Packaging",
             "Dynamo Powders", "Eastgate Components", "Frontier Gases"]
CARRIERS = ["UPS Freight", "FedEx Freight", "XPO", "Estes", "Old Dominion", "R+L Carriers"]
ITEM_TYPES = [("Tungsten powder", "KG"), ("Ceramic coating", "KG"), ("Sputtering target", "EA"),
              ("Thermal spray wire", "KG"), ("Alloy rod", "EA"), ("Specialty gas cylinder", "EA"),
              ("Nickel powder", "KG"), ("Chromium carbide", "KG")]


def business_days(start: date, n: int) -> list[date]:
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def add_bdays(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def build(db_path: Path, n_days: int, seed: int) -> None:
    rng = random.Random(seed)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript((ROOT / "sql" / "schema.sql").read_text())

    con.executemany("INSERT INTO customers VALUES (?,?,?)",
                    [(i + 1, n, r) for i, (n, r) in enumerate(CUSTOMERS)])
    con.executemany("INSERT INTO suppliers VALUES (?,?)",
                    [(i + 1, n) for i, n in enumerate(SUPPLIERS)])

    items = []
    for i in range(1, 121):
        desc, uom = rng.choice(ITEM_TYPES)
        price = round(rng.uniform(80, 2500), 2)
        items.append((i, f"MAT-{10000 + i}", f"{desc} grade {rng.choice('ABCDE')}", uom,
                      price, round(price * rng.uniform(0.55, 0.75), 2)))
    con.executemany("INSERT INTO items VALUES (?,?,?,?,?,?)", items)

    days = business_days(date(2026, 8, 3), n_days)  # a Monday; 90 business days = 18 full weeks
    last_day = days[-1]
    ship_id = line_id = rcpt_id = rline_id = count_id = 0

    for d in days:
        # Outbound: ~45 orders a day, 1-4 lines each.
        for _ in range(rng.randint(38, 52)):
            ship_id += 1
            order_date = d
            promise = add_bdays(order_date, rng.randint(2, 5))
            delay = rng.choices([-1, 0, 1, 2, 3], weights=[38, 50, 8, 3, 1])[0]
            ship = add_bdays(promise, delay) if delay >= 0 else add_bdays(order_date, 1)
            ship_date = ship.isoformat() if ship <= last_day else None
            con.execute("INSERT INTO shipments VALUES (?,?,?,?,?,?)",
                        (ship_id, rng.randint(1, len(CUSTOMERS)), order_date.isoformat(),
                         promise.isoformat(), ship_date, rng.choice(CARRIERS)))
            for _ in range(rng.randint(1, 4)):
                line_id += 1
                item = rng.choice(items)
                con.execute("INSERT INTO shipment_lines VALUES (?,?,?,?,?)",
                            (line_id, ship_id, item[0], rng.randint(3, 11), item[4]))

        # Inbound: ~12 receipts a day.
        for _ in range(rng.randint(9, 15)):
            rcpt_id += 1
            lag = rng.choices([0, 1, 2, 3, 4], weights=[35, 35, 18, 8, 4])[0]
            posted = add_bdays(d, lag)
            con.execute("INSERT INTO receipts VALUES (?,?,?,?,?)",
                        (rcpt_id, rng.randint(1, len(SUPPLIERS)), f"PO-{70000 + rcpt_id}",
                         d.isoformat(), posted.isoformat() if posted <= last_day else None))
            for _ in range(rng.randint(1, 3)):
                rline_id += 1
                ordered = rng.randint(10, 200)
                received = ordered if rng.random() > 0.08 else max(1, ordered - rng.randint(1, 15))
                qc = rng.choices(["PASS", "HOLD", "REJECT"], weights=[93, 5, 2])[0]
                con.execute("INSERT INTO receipt_lines VALUES (?,?,?,?,?,?)",
                            (rline_id, rcpt_id, rng.choice(items)[0], ordered, received, qc))

        # Cycle counts: ~25 a day.
        for _ in range(25):
            count_id += 1
            system_qty = rng.randint(20, 600)
            off = 0 if rng.random() > 0.12 else rng.randint(-40, 40)
            con.execute("INSERT INTO inventory_counts VALUES (?,?,?,?,?,?)",
                        (count_id, rng.choice(items)[0],
                         f"{rng.choice('ABCDEF')}-{rng.randint(1, 30):02d}-{rng.randint(1, 5)}",
                         d.isoformat(), system_qty, max(0, system_qty + off)))

    con.executescript((ROOT / "sql" / "kpis.sql").read_text())
    con.commit()
    con.close()
    print(f"Built {db_path} with {ship_id:,} shipments, {rcpt_id:,} receipts, {count_id:,} counts")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default=str(ROOT / "data" / "warehouse.db"))
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    build(Path(a.db), a.days, a.seed)
