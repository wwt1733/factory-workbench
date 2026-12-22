import json
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app
from ledger.capture import check, eligible


def test_replay_keeps_stock_and_receipts():
    with TestClient(app.app) as client:
        r = client.get("/api/stock-replay")
    assert r.status_code == 200
    data = r.json()
    check(data)
    assert [row["status"] for row in data] == [200, 200, 200, 409, 409, 200, 200, 200]
    assert [eligible(row["lots"]) for row in data] == [30, 21, 21, 21, 21, 30, 30, 30]
    assert all(eligible(row["lots"]) == row["eligible"] for row in data)


@pytest.mark.parametrize("step", [2, 4, 7])
def test_mutating_inventory_is_detected(step):
    data = json.loads(
        (Path(__file__).resolve().parents[1] / "ledger/replay.json").read_text("utf8")
    )
    changed = deepcopy(data)
    changed[step]["lots"][2]["available"] += 1
    with pytest.raises(ValueError):
        check(changed)
