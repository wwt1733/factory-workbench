"""Reconstruct delivery performance as it was known on a given day."""

import csv
import sqlite3
from contextlib import closing
from io import StringIO
from pathlib import Path
from random import Random

SQL = Path(__file__).with_name("otif.sql").read_text(encoding="utf8")
SCHEMA = """
CREATE TABLE orders(
    id TEXT PRIMARY KEY, depot TEXT NOT NULL, promised_day INT NOT NULL,
    ordered INT NOT NULL CHECK(ordered > 0), cancel_day INT
);
CREATE TABLE scans(
    ingestion INTEGER PRIMARY KEY, event_id TEXT NOT NULL, revision INT NOT NULL,
    order_id TEXT NOT NULL REFERENCES orders(id), arrival_day INT NOT NULL,
    observed_day INT NOT NULL, units INT NOT NULL CHECK(units >= 0),
    CHECK(observed_day >= arrival_day)
);
"""


def fixture():
    r = Random(764)
    orders, events = [], []
    for n in range(1, 241):
        depot = ("GZ", "FS", "SZ")[n % 3]
        key = f"SO-{n:03}"
        due = r.randint(4, 30)
        qty = r.randint(6, 40)
        cancel = due - 2 if n % 23 == 0 else None
        orders.append((key, depot, due, qty, cancel))
        if cancel or n % 29 == 0:
            continue
        d = due - 2
        events.append((key + "A", 1, key, d, d, qty // 2))
        if n % 5 == 0:
            events.append(events[-1])  # duplicated delivery notification
        late = 2 if r.random() < {"SZ": 0.10, "FS": 0.28, "GZ": 0.17}[depot] else 0
        rest = qty - qty // 2
        incomplete = n % 13 == 0
        events.append(
            (
                key + "B",
                1,
                key,
                due + late,
                due + late,
                rest - (1 if incomplete or n % 11 == 0 else 0),
            )
        )
        if n % 11 == 0 and not incomplete:
            events.append((key + "B", 2, key, due + late, due + late + 2, rest))
    r.shuffle(events)
    return orders, events


def evaluate(orders, events, day):
    """Observed-day cutoff prevents a correction arriving tomorrow from leaking into today."""
    with closing(sqlite3.connect(":memory:")) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.executescript(SCHEMA)
        con.executemany("INSERT INTO orders VALUES(?,?,?,?,?)", orders)
        con.executemany(
            "INSERT INTO scans(event_id,revision,order_id,arrival_day,observed_day,units) VALUES(?,?,?,?,?,?)",
            events,
        )
        conflict = con.execute(
            """
            SELECT event_id FROM scans WHERE observed_day <= ?
            GROUP BY event_id, revision
            HAVING COUNT(DISTINCT order_id)>1 OR COUNT(DISTINCT units)>1 OR COUNT(DISTINCT arrival_day)>1
            LIMIT 1""",
            (day,),
        ).fetchone()
        if conflict:
            raise ValueError("同一事件版本有冲突，需核对数据源")
        rows = [dict(row) for row in con.execute(SQL, {"as_of": day})]
    return rows


def summary(day=32):
    orders, events = fixture()
    rows = evaluate(orders, events, day)

    def tally(items):
        counts = {
            k: sum(x["outcome"] == k for x in items)
            for k in ("on_time", "late", "partial", "missing")
        }
        return {
            **counts,
            "orders": len(items),
            "gap": sum(x["due_gap"] for x in items),
            "rate": round(100 * counts["on_time"] / len(items), 1) if items else None,
        }

    return {
        "day": day,
        "total": tally(rows),
        "events": len(events),
        "depots": {d: tally([i for i in rows if i["depot"] == d]) for d in ("GZ", "FS", "SZ")},
        "rows": rows,
    }


def export(day):
    stream = StringIO()
    writer = csv.DictWriter(
        stream,
        fieldnames=[
            "id",
            "depot",
            "promised_day",
            "ordered",
            "timely",
            "received",
            "outcome",
            "due_gap",
        ],
    )
    writer.writeheader()
    writer.writerows(summary(day)["rows"])
    return stream.getvalue()


if __name__ == "__main__":
    import json

    result = summary()
    result.pop("rows")
    print(json.dumps(result, indent=2))
