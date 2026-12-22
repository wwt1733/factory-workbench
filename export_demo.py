"""Create a network-free, single-file preview from freshly evaluated scenarios."""

import json
import os
import sys
from itertools import product
from pathlib import Path

from delivery.service import export, summary
from planning.solver import compare, example
from quality.model import experiment
from review.agent import run


def build():
    os.environ.pop("WORKBENCH_OLLAMA", None)
    data = {
        "plans": {},
        "quality": experiment(),
        "stock": json.loads((Path(__file__).with_name("ledger") / "replay.json").read_text("utf8")),
        "orders": {},
        "csv": {},
        "answers": {},
    }
    for minutes, priority in product((0, 12, 24), (1, 4, 8)):
        case = example()
        if minutes:
            case.maintenance[0].end = 22 + minutes
        else:
            case.maintenance = []
        case.orders[2].weight = priority
        data["plans"][f"{minutes}-{priority}"] = compare(case)
    for day in [10, 18, 25, 32, 40]:
        data["orders"][day] = summary(day)
        data["csv"][day] = export(day)
        for row in data["quality"]["lots"][:6]:
            for i, q in enumerate(["综合复核", "检查质检风险", "仓库履约", "到期订单缺口"]):
                key = f"{row['id']}-{day}-{i}"
                answer = run(q, row["id"], day)
                data["answers"][key] = {
                    k: answer[k] for k in ("query", "engine", "trace", "state", "text")
                }
    base = Path(__file__).with_name("studio")
    html = (base / "index.html").read_text("utf8")
    css = (base / "style.css").read_text("utf8")
    js = (base / "app.js").read_text("utf8")
    snap = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    html = html.replace('<link href="style.css" rel="stylesheet">', "<style>" + css + "</style>")
    return html.replace(
        '<script src="app.js"></script>',
        "<script>window.WORKBENCH_OFFLINE=" + snap + ";</script><script>" + js + "</script>",
    )


if __name__ == "__main__":
    dest = Path(sys.argv[1] if len(sys.argv) > 1 else "demo.html")
    dest.write_text(build(), "utf8", newline="\n")
    print(dest.name, dest.stat().st_size)
