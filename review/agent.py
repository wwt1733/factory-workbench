"""A read-only tool router. All facts come from tools. Only a person can close a review."""

from __future__ import annotations

import os
from typing import Literal, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, ValidationError
from sklearn.feature_extraction.text import TfidfVectorizer

from delivery.service import summary
from quality.model import experiment, lot

Intent = Literal["quality", "delivery", "both", "unknown"]
QUERIES = {
    "quality": [
        "质量风险如何",
        "这批的异常信号",
        "这批需要复检吗",
        "查质检风险",
        "批次分数",
        "传感器偏差",
        "查风险分与阈值",
    ],
    "delivery": [
        "各仓交付率是多少",
        "查看订单逾期",
        "仓库准时率",
        "到期订单缺口",
        "交付表现",
        "哪个仓准时足量最少",
        "仓库履约",
    ],
    "both": [
        "复核这批货并查看交付情况",
        "综合复核",
        "质量和交付",
        "复检和交付缺口",
        "批次与各仓交付",
        "交付和风险一起看",
    ],
}
EXAMPLES = [(k, q) for k, v in QUERIES.items() for q in v]
VEC = TfidfVectorizer(analyzer="char", ngram_range=(2, 4))
MATRIX = VEC.fit_transform([q for k, q in EXAMPLES])


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: Intent


class Context(TypedDict, total=False):
    query: str
    lot_id: str
    day: int
    intent: Intent
    engine: str
    quality: dict
    delivery: dict
    text: str
    trace: list[str]
    state: str


def local_choice(query):
    # A single shared character was enough to misroute unrelated short questions.
    # Require a domain-specific phrase before applying the similarity ranking.
    has_quality = any(
        x in query
        for x in ("风险", "批次", "复检", "质量", "质检", "异常", "振动", "传感器", "这批", "偏差")
    )
    has_delivery = any(
        x in query for x in ("交付", "签收", "履约", "到期", "订单", "逾期", "准时", "仓库", "缺口")
    )
    if "综合复核" in query or (has_quality and has_delivery):
        return "both"
    if not has_quality and not has_delivery:
        return "unknown"
    scores = (MATRIX @ VEC.transform([query]).T).toarray().ravel()
    if scores.max() < 0.18:
        return "unknown"
    eligible = "quality" if has_quality else "delivery"
    best = max(float(v) for (k, _), v in zip(EXAMPLES, scores, strict=True) if k == eligible)
    return eligible if best >= 0.18 else "unknown"


def model_choice(query, model):
    # Optional Ollama. Neither SQL, access rights nor requests for side effects are model outputs.
    payload = {
        "model": model,
        "stream": False,
        "format": Choice.model_json_schema(),
        "options": {"temperature": 0},
        "messages": [
            {
                "role": "system",
                "content": "把工厂问题分为批次质检 quality、仓库履约 delivery、二者 both、其他 unknown。只输出含 intent 的 JSON。",
            },
            {"role": "user", "content": query},
        ],
    }
    with httpx.Client(timeout=10, trust_env=False) as client:
        res = client.post("http://127.0.0.1:11434/api/chat", json=payload)
        res.raise_for_status()
        return Choice.model_validate_json(res.json()["message"]["content"]).intent


def route(ctx):
    model = os.environ.get("WORKBENCH_OLLAMA")
    engine = "tfidf"
    if model:
        try:
            intent = model_choice(ctx["query"], model)
            engine = "ollama"
        except (httpx.HTTPError, KeyError, ValueError, ValidationError, TypeError):
            intent = local_choice(ctx["query"])
            engine = "tfidf_fallback"
    else:
        intent = local_choice(ctx["query"])
    return {"intent": intent, "engine": engine, "trace": ["route"]}


def quality_tool(ctx):
    row = lot(ctx["lot_id"])
    return {
        "quality": {
            "batch": ctx["lot_id"],
            "probability": row["probability"],
            "flag": row["flag"],
            "threshold": experiment()["chosen"]["threshold"],
        },
        "trace": ctx["trace"] + ["score_lot"],
    }


def delivery_tool(ctx):
    s = summary(ctx["day"])
    return {
        "delivery": {"day": ctx["day"], "total": s["total"], "depots": s["depots"]},
        "trace": ctx["trace"] + ["read_otif"],
    }


def report(ctx):
    parts = []
    if "quality" in ctx:
        a = ctx["quality"]
        action = "达到复检线，建议人工核对" if a["flag"] else "低于复检线，保留抽检"
        parts.append(
            f"{a['batch']} 的风险分为 {a['probability']:.1%}，复检线为 {a['threshold']:.0%}。{action}。"
        )
    if "delivery" in ctx:
        d = ctx["delivery"]
        t = d["total"]
        if t["orders"]:
            names = {"GZ": "广州", "FS": "佛山", "SZ": "深圳"}
            depots = "、".join(
                f"{names.get(code, code)} {v['on_time']}/{v['orders']}（{v['rate']:.1f}%）"
                for code, v in sorted(d["depots"].items(), key=lambda pair: pair[1]["rate"] or 0)
                if v["orders"]
            )
            parts.append(
                f"截至第 {d['day']} 天，{t['orders']} 张到期单中有 {t['on_time']} 张准时足量，交付率 {t['rate']:.1f}%。"
                f"按承诺日累计缺口 {t['gap']} 件，含后来补齐的数量。各仓准时足量单数占比为{depots}。"
            )
        else:
            parts.append(f"第 {d['day']} 天暂无到期单，暂不计算交付率。")
    if len(parts) > 1:
        parts.append("两组样本相互独立，无法把交付延误归因于该批次。")
    if not parts:
        parts = ["请指定要复核的批次质量或仓库交付指标。"]
    return {
        "text": "".join(parts),
        "trace": ctx["trace"] + ["compose"],
        "state": "pending" if ctx["intent"] != "unknown" else "clarify",
    }


def build():
    g = StateGraph(Context)
    for name, fn in [
        ("classify", route),
        ("check", quality_tool),
        ("orders", delivery_tool),
        ("answer", report),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "classify")
    g.add_conditional_edges(
        "classify",
        lambda s: s["intent"],
        {
            "quality": "check",
            "delivery": "orders",
            "both": "check",
            "unknown": "answer",
        },
    )
    g.add_conditional_edges(
        "check",
        lambda s: "orders" if s["intent"] == "both" else "answer",
        {"orders": "orders", "answer": "answer"},
    )
    g.add_edge("orders", "answer")
    g.add_edge("answer", END)
    return g.compile()


GRAPH = build()


def run(query, lot_id, day):
    return GRAPH.invoke({"query": query, "lot_id": lot_id, "day": day})
