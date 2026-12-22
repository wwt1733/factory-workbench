"""Local HTTP entrypoint. Run with python -m uvicorn app:app."""

import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from delivery.service import export, summary
from planning.solver import Scenario, compare, example
from quality.model import experiment, lot
from review.agent import run
from review.store import Reviews, Stale

app = FastAPI(
    title="Factory Workbench",
    version="1.0.0",
    swagger_ui_parameters={"defaultModelsExpandDepth": -1},
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
db = Reviews(os.environ.get("WORKBENCH_DB", "reviews.db"))


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=180)
    lot_id: str = Field(pattern=r"^L[0-9]{4}$")
    day: int = Field(ge=1, le=40, strict=True)
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{1,60}$")


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    state: Literal["accepted", "rejected"]
    note: str = Field(min_length=1, max_length=120)
    version: int = Field(gt=0, strict=True)


@app.get("/api/plans")
def default_plan():
    return compare(example())


@app.post("/api/plans")
def solve(scenario: Scenario):
    try:
        return compare(scenario)
    except TimeoutError as ex:
        raise HTTPException(503, str(ex)) from ex


@app.get("/api/stock-replay")
def stock_replay():
    return FileResponse(
        Path(__file__).with_name("ledger") / "replay.json", media_type="application/json"
    )


@app.get("/api/quality")
def risk():
    return experiment()


@app.get("/api/deliveries")
def otif(day: int = Query(32, ge=1, le=40)):
    return summary(day)


@app.get("/api/export")
def csv_snapshot(day: int = Query(32, ge=1, le=40)):
    return Response(
        "\ufeff" + export(day),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="otif-{day}.csv"'},
    )


@app.get("/api/reviews")
def history():
    return db.history()


@app.post("/api/reviews")
def propose(q: Question):
    try:
        previous = db.find(q.token, q.query, q.lot_id, q.day)
        if previous is not None:
            return previous
        lot(q.lot_id)
        return db.save(q.token, run(q.query, q.lot_id, q.day))
    except Stale as ex:
        raise HTTPException(409, str(ex)) from ex
    except LookupError as ex:
        raise HTTPException(404, str(ex)) from ex


@app.post("/api/reviews/{uid}/decision")
def decide(uid: str, d: Decision):
    try:
        return db.resolve(uid, d.version, d.state, d.note)
    except Stale as ex:
        raise HTTPException(409, str(ex)) from ex
    except LookupError as ex:
        raise HTTPException(404, str(ex)) from ex


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).with_name("studio"), html=True),
    name="studio",
)
