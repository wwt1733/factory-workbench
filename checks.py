"""Rebuild the compact evidence file with one command. Does not require a live web server."""

import json
import os
from pathlib import Path

from delivery.service import summary
from planning.solver import compare, example
from quality.model import compact
from review.agent import run


def evidence():
    os.environ.pop("WORKBENCH_OLLAMA", None)
    report = summary(32)
    report.pop("rows")
    result = compare(example())
    examples = ["查看批次的异常信号", "到期订单缺口", "复检和交付缺口", "今天天气"]
    return {
        "provenance": "Synthetic fixtures only. Initial implementation and tests by OpenAI Codex.",
        "delivery": report,
        "planning": {
            "status": result["status"],
            **{
                name: {k: v for k, v in result[name].items() if k != "tasks"}
                for name in ("baseline", "optimized")
            },
        },
        "quality": compact(),
        "routing": [
            {
                k: v
                for k, v in run(q, "L1600", 32).items()
                if k in ("query", "intent", "trace", "engine")
            }
            for q in examples
        ],
    }


if __name__ == "__main__":
    path = Path(__file__).with_name("evidence.json")
    content = json.dumps(evidence(), ensure_ascii=False, indent=2) + "\n"
    path.write_text(content, encoding="utf8", newline="\n")
    print(content)
