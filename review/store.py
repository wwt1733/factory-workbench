"""Local SQLite audit trail. No records are sent to ERP or production equipment."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4


class Stale(Exception):
    pass


class Reviews:
    def __init__(self, filename):
        self.path = Path(filename)

    def connect(self):
        con = sqlite3.connect(self.path, timeout=5)
        con.row_factory = sqlite3.Row
        con.execute("""CREATE TABLE IF NOT EXISTS reviews (
          id TEXT PRIMARY KEY, token TEXT UNIQUE NOT NULL, body TEXT NOT NULL,
          state TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL,
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, resolved TEXT
        )""")
        return con

    @staticmethod
    def decode(row):
        return {
            **json.loads(row["body"]),
            **{k: row[k] for k in ("id", "state", "note", "version", "created", "resolved")},
        }

    def find(self, token, query, lot_id, day):
        with closing(self.connect()) as db:
            r = db.execute("SELECT * FROM reviews WHERE token=?", (token,)).fetchone()
            if not r:
                return None
            result = self.decode(r)
            if (result["query"], result["lot_id"], result["day"]) != (
                query,
                lot_id,
                day,
            ):
                raise Stale("幂等键已绑定另一组输入")
            return result

    def save(self, token, data):
        with closing(self.connect()) as db, db:
            db.execute(
                """INSERT INTO reviews(id,token,body,state,version)
                        VALUES(?,?,?,?,1) ON CONFLICT(token) DO NOTHING""",
                (
                    uuid4().hex,
                    token,
                    json.dumps(data, ensure_ascii=False),
                    data["state"],
                ),
            )
        return self.find(token, data["query"], data["lot_id"], data["day"])

    def resolve(self, uid, version, state, note):
        if state not in ("accepted", "rejected") or not note.strip():
            raise ValueError("缺少复核动作或意见")
        with closing(self.connect()) as db, db:
            result = db.execute(
                """UPDATE reviews SET state=?,note=?,version=version+1,
                            resolved=CURRENT_TIMESTAMP
                            WHERE id=? AND state='pending' AND version=?""",
                (state, note.strip(), uid, version),
            )
            row = db.execute("SELECT * FROM reviews WHERE id=?", (uid,)).fetchone()
            if not row:
                raise LookupError("复核记录不存在")
            if result.rowcount != 1:
                raise Stale("记录已经处理或版本发生变化，请刷新")
            return self.decode(row)

    def history(self):
        with closing(self.connect()) as db:
            return [
                self.decode(r)
                for r in db.execute("SELECT * FROM reviews ORDER BY rowid DESC LIMIT 30")
            ]
