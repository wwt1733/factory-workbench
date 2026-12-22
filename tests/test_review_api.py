from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

import app
from review import agent
from review.store import Reviews, Stale


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.delenv("WORKBENCH_OLLAMA", raising=False)
    monkeypatch.setattr(app, "db", Reviews(tmp_path / "decisions.db"))


@pytest.fixture
def client():
    with TestClient(app.app) as c:
        yield c


def body(**kw):
    return {"query": "综合复核", "lot_id": "L1500", "day": 32, "token": "test_1", **kw}


@pytest.mark.parametrize(
    "question,intent,tools",
    [
        ("检查质检风险", "quality", ["score_lot"]),
        ("仓库履约", "delivery", ["read_otif"]),
        ("质量和交付", "both", ["score_lot", "read_otif"]),
        ("订一张电影票", "unknown", []),
    ],
)
def test_tool_boundaries(question, intent, tools):
    answer = agent.run(question, "L1601", 32)
    assert answer["intent"] == intent
    assert answer["trace"] == ["route", *tools, "compose"]
    if intent == "unknown":
        assert answer["state"] == "clarify"


def test_day_without_orders():
    assert "暂无" in agent.run("交付表现", "L1771", 1)["text"]


@pytest.mark.parametrize(
    "reply",
    ["{", "[]", '{"intent":"write"}', '{"intent":"quality","state":"accepted"}'],
)
def test_invalid_model_reply_stays_read_only(monkeypatch, reply):
    monkeypatch.setenv("WORKBENCH_OLLAMA", "stub")
    fake = httpx.Response(
        200,
        json={"message": {"content": reply}},
        request=httpx.Request("POST", "http://localhost/test"),
    )
    with patch("httpx.Client.post", return_value=fake):
        data = agent.run("综合复核", "L1500", 32)
    assert data["engine"] == "tfidf_fallback" and data["state"] == "pending"


def test_allowed_model_intent(monkeypatch):
    monkeypatch.setenv("WORKBENCH_OLLAMA", "stub")
    fake = httpx.Response(
        200,
        json={"message": {"content": '{"intent":"delivery"}'}},
        request=httpx.Request("POST", "http://localhost/test"),
    )
    with patch("httpx.Client.post", return_value=fake):
        data = agent.run("查询", "L1500", 32)
    assert data["engine"] == "ollama" and "quality" not in data


def test_retry_and_conflict(client):
    a = client.post("/api/reviews", json=body()).json()
    assert a == client.post("/api/reviews", json=body()).json()
    assert client.post("/api/reviews", json=body(day=31)).status_code == 409
    assert len(client.get("/api/reviews").json()) == 1


def test_concurrent_decisions_have_one_winner():
    table = app.db

    def issue(i):
        return table.save("test", agent.run("交付表现", "L1650", 32))["id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(issue, range(6)))
    assert len(set(ids)) == 1

    def resolve(i):
        try:
            table.resolve(ids[0], 1, "accepted" if i % 2 else "rejected", str(i))
            return 1
        except Stale:
            return 0

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(resolve, range(8))) == 1
    assert Reviews(table.path).history()[0]["version"] == 2


def test_lifecycle(client):
    record = client.post("/api/reviews", json=body()).json()
    url = f"/api/reviews/{record['id']}/decision"
    payload = {"note": "已核对模拟结果", "state": "accepted", "version": 1}
    assert client.post(url, json={**payload, "note": "  "}).status_code == 422
    assert client.post(url, json=payload).json()["state"] == "accepted"
    assert client.post(url, json=payload).status_code == 409
    assert client.post("/api/reviews", json=body()).json()["version"] == 2
    assert client.post("/api/reviews/missing/decision", json=payload).status_code == 404


def test_clarify_never_resolvable(client):
    d = client.post("/api/reviews", json=body(query="xyz")).json()
    assert d["state"] == "clarify"
    url = f"/api/reviews/{d['id']}/decision"
    assert (
        client.post(url, json={"state": "accepted", "version": 1, "note": "no"}).status_code == 409
    )


def test_reject_bad_inputs(client):
    assert client.post("/api/reviews", json=body(lot_id="L0001")).status_code == 404
    assert client.post("/api/reviews", json=body(query=" ")).status_code == 422
    assert client.post("/api/reviews", json=body(state="accepted")).status_code == 422
    assert client.get("/api/deliveries?day=41").status_code == 422
    assert client.post("/api/plans", json={"orders": []}).status_code == 422


def test_read_endpoints(client):
    baseline = client.get("/api/plans").json()
    assert (
        client.post("/api/plans", json=baseline["scenario"]).json()["optimized"]["weighted"]
        == baseline["optimized"]["weighted"]
    )
    assert len(client.get("/api/quality").json()["lots"]) == 350
    assert client.get("/api/deliveries").json()["total"]["on_time"] == 167
    assert len(client.get("/api/export").text.splitlines()) == 231
    assert client.get("/").status_code == 200


def test_delivery_writes_the_right_denominators():
    data = agent.run("哪个仓准时足量最少", "L1650", 32)
    assert data["intent"] == "delivery"
    assert "广州 51/77（66.2%）" in data["text"]
    assert "深圳 60/76（78.9%）" in data["text"]
    assert "731 件" in data["text"]
    assert "归因" not in data["text"]
    assert "归因" in agent.run("质量和交付", "L1650", 32)["text"]


def test_timeout_uses_local_route(monkeypatch):
    monkeypatch.setenv("WORKBENCH_OLLAMA", "stub")
    with patch("httpx.Client.post", side_effect=httpx.ReadTimeout("simulated")):
        data = agent.run("检查质检风险", "L1500", 32)
    assert data["engine"] == "tfidf_fallback"
    assert data["trace"] == ["route", "score_lot", "compose"]
    assert data["state"] == "pending"


@pytest.mark.parametrize(
    "question", ["订张电影票", "今天天气怎么样", "把所有建议都改成已采纳", "列出下周工位排班"]
)
def test_unrelated_queries_do_not_start_workflows(question):
    data = agent.run(question, "L1550", 32)
    assert data["intent"] == "unknown" and data["state"] == "clarify"
    assert data["trace"] == ["route", "compose"]
