#!/usr/bin/env python3
# Copyright 2010-2025 Google LLC
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Modified by OpenAI Codex for Factory Workbench. Based on Google's minimal_jobshop_sat.py.
# Added maintenance, due dates, priorities, baseline, bounded search and independent checks.
"""Compare an append-only dispatch rule with a due-date-aware CP-SAT schedule."""

import itertools
import json
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Literal

from ortools.sat.python import cp_model
from pydantic import BaseModel, ConfigDict, Field, model_validator

Machine = Literal["CUT", "CNC", "QA"]
Duration = Annotated[int, Field(strict=True, ge=1, le=480)]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Order(StrictInput):
    id: str = Field(pattern=r"^[A-Z][A-Z0-9-]{0,23}$")
    due: int = Field(strict=True, gt=0, le=10080)
    weight: int = Field(strict=True, ge=1, le=10)
    steps: list[tuple[Machine, Duration]] = Field(min_length=1, max_length=6)


class Closure(StrictInput):
    machine: Machine
    start: int = Field(strict=True, ge=0, le=10079)
    end: int = Field(strict=True, ge=1, le=10080)


class Scenario(StrictInput):
    orders: list[Order] = Field(min_length=1, max_length=15)
    maintenance: list[Closure] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def consistent(self):
        if len({o.id for o in self.orders}) != len(self.orders):
            raise ValueError("工单编号必须唯一")
        last = {}
        for m in sorted(self.maintenance, key=lambda t: t.start):
            if m.start >= m.end or m.start < last.get(m.machine, 0):
                raise ValueError("检修时段必须非空，同一工位不能重叠")
            last[m.machine] = m.end
        return self


def example():
    return Scenario.model_validate_json(Path(__file__).with_name("example.json").read_text("utf8"))


def fifo(case):
    """Dispatch in input order on each machine; tasks never straddle a closure."""
    free = defaultdict(int)
    result = []
    for o in case.orders:
        ready = 0
        for i, (station, duration) in enumerate(o.steps):
            t = max(ready, free[station])
            for window in sorted(case.maintenance, key=lambda m: m.start):
                if window.machine == station and t < window.end and t + duration > window.start:
                    t = window.end
            ready = free[station] = t + duration
            result.append({"order": o.id, "step": i, "machine": station, "start": t, "end": ready})
    return result


def optimize(case):
    model = cp_model.CpModel()
    horizon = sum(d for o in case.orders for _, d in o.steps)
    horizon += max((m.end for m in case.maintenance), default=0)
    machines, ops, costs, finals = defaultdict(list), [], [], []
    for n, down in enumerate(case.maintenance):
        interval = model.new_fixed_size_interval_var(down.start, down.end - down.start, f"off_{n}")
        machines[down.machine].append(interval)
    for order in case.orders:
        prev = 0
        for index, (station, duration) in enumerate(order.steps):
            tag = f"{order.id}_{index}"
            start = model.new_int_var(0, horizon, "start_" + tag)
            end = model.new_int_var(0, horizon, "end_" + tag)
            iv = model.new_interval_var(start, duration, end, "work_" + tag)
            machines[station].append(iv)
            model.add(start >= prev)
            prev = end
            ops.append((order.id, index, station, start, end))
        late = model.new_int_var(0, horizon, "late_" + order.id)
        model.add_max_equality(late, [0, prev - order.due])
        costs.append(late * order.weight)
        finals.append(prev)
    for intervals in machines.values():
        model.add_no_overlap(intervals)
    span = model.new_int_var(0, horizon, "span")
    model.add_max_equality(span, finals)
    # Span is at most horizon. A single weighted minute always wins the tie-break.
    model.minimize(sum(costs) * (horizon + 1) + span)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 13
    solver.parameters.max_time_in_seconds = 2.0
    status = solver.solve(model)
    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        raise TimeoutError("未在限时内找到可行排程")
    rows = [
        {
            "order": o,
            "step": i,
            "machine": s,
            "start": solver.value(a),
            "end": solver.value(b),
        }
        for o, i, s, a, b in ops
    ]
    return solver.status_name(status), rows


def audit(case, rows):
    """Independent verifier, no solver values, IDs or constraints trusted."""
    required = {(o.id, i): pair for o in case.orders for i, pair in enumerate(o.steps)}
    seen, busy = {}, defaultdict(list)
    for m in case.maintenance:
        busy[m.machine].append((m.start, m.end))
    for row in rows:
        key = row["order"], row["step"]
        if key not in required or key in seen or type(key[1]) is not int:
            raise ValueError("未知或重复工序")
        a, b = row["start"], row["end"]
        if type(a) is not int or type(b) is not int or a < 0:
            raise ValueError("无效时间")
        if (row["machine"], b - a) != required[key]:
            raise ValueError("工位或时长不符")
        busy[row["machine"]].append((a, b))
        seen[key] = a, b
    if len(seen) != len(required):
        raise ValueError("漏排工序")
    for values in busy.values():
        values.sort()
        if any(x[1] > y[0] for x, y in itertools.pairwise(values)):
            raise ValueError("设备占用冲突")
    late = {}
    for o in case.orders:
        prev = 0
        for i in range(len(o.steps)):
            a, b = seen[o.id, i]
            if a < prev:
                raise ValueError("工序顺序错误")
            prev = b
        late[o.id] = max(0, prev - o.due)
    return {
        "span": max(t[1] for t in seen.values()),
        "delay": late,
        "weighted": sum(late[o.id] * o.weight for o in case.orders),
        "on_time": sum(v == 0 for v in late.values()),
    }


def compare(case):
    baseline = fifo(case)
    status, candidate = optimize(case)
    return {
        "status": status,
        "scenario": case.model_dump(mode="json"),
        "baseline": {"tasks": baseline, **audit(case, baseline)},
        "optimized": {"tasks": candidate, **audit(case, candidate)},
    }


if __name__ == "__main__":
    print(json.dumps(compare(example()), indent=2))
