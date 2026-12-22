import csv
from collections import defaultdict
from io import StringIO
from random import Random

import pytest

from delivery.service import evaluate, export, fixture, summary


def test_correction_only_visible_after_receipt():
    orders = [("Q", "S", 5, 10, None)]
    events = [
        ("EA", 1, "Q", 4, 4, 4),
        ("EB", 1, "Q", 4, 4, 5),
        ("EB", 2, "Q", 4, 7, 6),
    ] * 2
    assert not evaluate(orders, events, 4)
    assert evaluate(orders, events, 5)[0]["due_gap"] == 1
    assert evaluate(orders, events, 7)[0]["outcome"] == "on_time"


def test_cancellations_and_missing_legs():
    orders = [("Q", "S", 5, 10, 4), ("T", "S", 5, 10, None)]
    assert [r["outcome"] for r in evaluate(orders, [], 5)] == ["missing"]


def test_same_version_conflict_rejected():
    with pytest.raises(ValueError):
        evaluate(
            [("X", "A", 2, 1, None)],
            [("E", 1, "X", 1, 1, 2), ("E", 1, "X", 1, 1, 3)],
            3,
        )


def test_duplicates_and_shuffling_do_not_change_result():
    orders, events = fixture()
    model = evaluate(orders, events, 31)
    events = events * 3
    Random(6).shuffle(events)
    assert model == evaluate(orders, events, 31)


@pytest.mark.parametrize("day", [1, 10, 18, 25, 32, 40])
def test_sql_against_independent_python_rollup(day):
    orders, events = fixture()
    latest = {}
    for key, _rev, order, arrived, observed, qty in sorted(events, key=lambda x: x[1]):
        if observed <= day:
            latest[key] = (order, arrived, qty)
    by_order = defaultdict(list)
    for order, arrival, q in latest.values():
        by_order[order].append((arrival, q))
    good = total = 0
    for order, _depot, due, qty, cancelled in orders:
        if due > day or cancelled and cancelled <= day:
            continue
        total += 1
        good += sum(u for a, u in by_order[order] if a <= due) >= qty
    stats = summary(day)
    assert stats["total"]["orders"] == total
    assert stats["total"]["on_time"] == good
    assert sum(d["orders"] for d in stats["depots"].values()) == total
    assert len(list(csv.DictReader(StringIO(export(day))))) == total
    if not total:
        assert stats["total"]["rate"] is None
