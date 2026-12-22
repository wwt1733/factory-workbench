"""Record and verify a fixed reservation sequence against a fresh local Spring Boot demo jar."""

import argparse
import http.client
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "replay.json"
DAY = "2027-01-01"


def call(port, path="", payload=None, expected=200):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        body = None if payload is None else json.dumps(payload).encode()
        conn.request(
            "GET" if payload is None else "POST",
            "/api/stock/RESIN" + path,
            body=body,
            headers={"Content-Type": "application/json"},
        )
        r = conn.getresponse()
        data = json.loads(r.read())
        if r.status != expected:
            raise RuntimeError(f"Unexpected HTTP {r.status} at {path}, expected {expected}")
        return data
    finally:
        conn.close()


def eligible(lots):
    return sum(t["available"] for t in lots if t["expiry"] > DAY and not t["hold"])


def record(port):
    take = "/reservations"
    release = "/reservations/D-71/release"
    req = {"ticket": "D-71", "day": DAY, "quantity": 9}
    steps = [
        ("初始库存", "", None, 200, 30),
        ("预留 9 件", take, req, 200, 21),
        ("原单重试", take, req, 200, 21),
        ("改为 8 件", take, {**req, "quantity": 8}, 409, 21),
        ("另单要 22 件", take, {**req, "ticket": "D-72", "quantity": 22}, 409, 21),
        ("释放原单", release, {}, 200, 30),
        ("重复释放", release, {}, 200, 30),
        ("旧请求重放", take, req, 200, 30),
    ]
    data = []
    for label, path, payload, code, want in steps:
        response = call(port, path, payload, code)
        lots = call(port) if path else response
        if eligible(lots) != want:
            raise ValueError(f"Unexpected available amount at {label}")
        data.append(
            {
                "title": label,
                "path": path,
                "request": payload,
                "status": code,
                "result": response if path else None,
                "lots": lots,
                "eligible": want,
            }
        )
    check(data)
    return data


def check(data):
    first = data[1]["result"]
    if first["allocations"] != [{"batch": "L-02", "units": 7}, {"batch": "L-03", "units": 2}]:
        raise ValueError("Unexpected FEFO allocation")
    if data[2]["result"] != first or first["cancelled"]:
        raise ValueError("Retry should have the original receipt")
    for i in (2, 3, 4):
        if data[i]["lots"] != data[1]["lots"]:
            raise ValueError("Changed stock after retry or conflict")
    for i in (5, 6, 7):
        if data[i]["lots"] != data[0]["lots"] or data[i]["result"] != {**first, "cancelled": True}:
            raise ValueError("Released reservation changed on late retry")


def capture():
    jar = ROOT / "target/lot-ledger-1.0.0.jar"
    if not jar.is_file():
        raise SystemExit("Build first with mvn -f ledger/pom.xml package")
    with tempfile.TemporaryDirectory() as temp:
        log = Path(temp) / "stdout.log"
        with log.open("wb") as out:
            proc = subprocess.Popen(
                [
                    "java",
                    "-jar",
                    str(jar),
                    "--server.address=127.0.0.1",
                    "--server.port=0",
                    "--spring.output.ansi.enabled=never",
                    "--spring.main.banner-mode=off",
                ],
                cwd=temp,
                stdout=out,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                deadline = time.monotonic() + 60
                while proc.poll() is None and time.monotonic() < deadline:
                    raw = log.read_text("utf8", errors="replace")
                    m = re.search(r"Tomcat started on port (\d+)", raw)
                    if m and "Started LedgerApplication" in raw:
                        return record(int(m.group(1)))
                    time.sleep(0.15)
                raise RuntimeError("The demo did not start in time. Check Java and the built jar.")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="Compare without overwriting the fixture"
    )
    args = parser.parse_args()
    result = capture()
    if args.check:
        if result != json.loads(OUT.read_text("utf8")):
            raise SystemExit("Replay is out of date")
    else:
        OUT.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf8", newline="\n"
        )
    print("Verified", len(result), "local Spring Boot snapshots")
