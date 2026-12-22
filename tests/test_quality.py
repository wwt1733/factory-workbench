import numpy as np
import pytest

from quality.model import experiment, lot, sample, score, select_threshold


def test_repeatable_input():
    for a, b in zip(sample(), sample(), strict=False):
        assert np.array_equal(a, b)
    assert sample()[0].shape == (1800, 5)


def test_label_equality_threshold_and_cost():
    r = score([1, 0, 0, 1], [0.5, 0.9, 0.2, 0.3], 0.5)
    assert r["tp"] == r["fp"] == r["tn"] == r["fn"] == 1
    assert r["cost"] == 6 and r["precision"] == r["recall"] == 0.5


def test_min_cost_cutoff_with_tie_break():
    assert select_threshold([0, 1, 1], [0.04, 0.12, 0.16]) == 0.12


def test_evaluation_bookkeeping():
    r = experiment()
    assert len({i["id"] for i in r["lots"]}) == r["holdout"] == 350
    assert 0 < r["positive"] < r["holdout"] and 0 <= r["ap"] <= 1
    for table in (r["chosen"], r["baseline"]):
        assert sum(table[k] for k in ["tp", "tn", "fp", "fn"]) == 350
        assert table["tp"] + table["fn"] == r["positive"]
    assert sum(i["flag"] for i in r["lots"]) == r["chosen"]["flagged"]
    assert "label" not in lot("L1600")
    with pytest.raises(LookupError):
        lot("L0001")
