from copy import deepcopy
from random import Random

import pytest
from pydantic import ValidationError

from planning.solver import Scenario, audit, compare, example, fifo


def test_demo_beats_input_order_and_proves_optimality():
    result = compare(example())
    assert result["status"] == "OPTIMAL"
    assert result["optimized"]["weighted"] < result["baseline"]["weighted"]


@pytest.mark.parametrize(
    "mode",
    [
        "duration",
        "machine",
        "negative",
        "duplicate",
        "unknown",
        "lost",
        "collision",
        "sequence",
    ],
)
def test_verifier_detects_mutations(mode):
    case = Scenario.model_validate(
        {
            "orders": [{"id": "Q", "due": 10, "weight": 2, "steps": [["CUT", 4], ["QA", 2]]}],
            "maintenance": [{"machine": "QA", "start": 6, "end": 10}],
        }
    )
    tasks = deepcopy(fifo(case))
    assert audit(case, tasks)["span"] == 6
    if mode == "duration":
        tasks[0]["end"] += 1
    if mode == "machine":
        tasks[1]["machine"] = "CUT"
    if mode == "negative":
        tasks[0].update(start=-1, end=3)
    if mode == "duplicate":
        tasks.append(tasks[1])
    if mode == "unknown":
        tasks[0]["order"] = "X"
    if mode == "lost":
        tasks.pop()
    if mode == "collision":
        tasks[1].update(start=5, end=7)
    if mode == "sequence":
        tasks[1].update(start=1, end=3)
    with pytest.raises(ValueError):
        audit(case, tasks)


@pytest.mark.parametrize(
    "mode", ["duplicate", "overlap", "negative", "nothing", "zero", "new_field"]
)
def test_invalid_scenarios(mode):
    raw = example().model_dump()
    if mode == "duplicate":
        raw["orders"].append(raw["orders"][0])
    if mode == "overlap":
        raw["maintenance"] *= 2
    if mode == "negative":
        raw["maintenance"][0]["start"] = -1
    if mode == "nothing":
        raw["orders"] = []
    if mode == "zero":
        raw["orders"][0]["steps"] = [("CUT", 0)]
    if mode == "new_field":
        raw["raw_sql"] = "unused"
    with pytest.raises(ValidationError):
        Scenario.model_validate(raw)


def test_seeded_small_schedules_never_regress():
    rng = Random(515)
    for _ in range(12):
        case = example().model_copy(deep=True)
        rng.shuffle(case.orders)
        for order in case.orders:
            order.due += rng.randint(-10, 16)
            order.weight = rng.randint(1, 6)
        result = compare(case)

        def objective(r):
            return r["weighted"], r["span"]

        assert objective(result["optimized"]) <= objective(result["baseline"])
