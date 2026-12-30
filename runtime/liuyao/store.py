"""Local snapshots. The profile comes from the host, never from model arguments."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from .errors import QueryError


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


@contextmanager
def open_store(profile):
    default = Path.home() / ".local" / "share" / "dsh-plugin-liuyao"
    root = Path(os.getenv("LIUYAO_DATA_DIR") or default).expanduser()
    directory = root / hashlib.sha256(profile.encode()).hexdigest()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(directory / "history.sqlite3", timeout=20)
    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS records (
                id TEXT PRIMARY KEY, chart_id TEXT NOT NULL, kind TEXT NOT NULL,
                matter TEXT NOT NULL, turn TEXT NOT NULL, fingerprint TEXT NOT NULL,
                payload TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS by_chart ON records(chart_id,kind);
            CREATE INDEX IF NOT EXISTS by_turn ON records(turn,kind);
        """)
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield Store(db)
    finally:
        db.close()


class Store:
    def __init__(self, db):
        self.db = db

    def load(self, key, *, chart=False):
        predicate = "chart_id=? AND kind='calculate'" if chart else "id=?"
        row = self.db.execute("SELECT payload FROM records WHERE " + predicate, (key,)).fetchone()
        if not row:
            raise QueryError("当前本地分区未找到该原盘或快照，请核对编号。", code="RECORD_NOT_FOUND")
        return json.loads(row[0])

    def previous_call(self, turn, kind, call_id, args):
        # A host retry has the same turn, operation and call ID. Store both
        # hashes in the existing fingerprint column, never in the public page.
        key = hashlib.sha256(encode(call_id).encode()).hexdigest() + ":"
        fingerprint = key + hashlib.sha256(encode(args).encode()).hexdigest()
        rows = self.db.execute("SELECT fingerprint,payload FROM records WHERE turn=? AND kind=?", (turn, kind))
        for signature, raw in rows:
            if signature.startswith(key):
                if signature != fingerprint:
                    raise QueryError("同一调用编号的参数发生变化", code="CALL_CONFLICT", status=409)
                return fingerprint, json.loads(raw)
        return fingerprint, None

    def previous_cast(self, turn, fingerprint, general):
        rows = self.db.execute("SELECT fingerprint,payload FROM records WHERE turn=? AND kind='calculate'", (turn,))
        for signature, raw in rows:
            if signature == fingerprint:
                return json.loads(raw)
            if general and json.loads(raw)["context"]["matter_scope"] == "life_general":
                raise QueryError("本轮泛问已起盘，请读取原盘。", code="CAST_LIMIT")
        return None

    def save(self, data, kind, turn, fingerprint=""):
        record = "lr_" + uuid4().hex
        data["record_id"] = record
        self.db.execute("INSERT INTO records VALUES (?,?,?,?,?,?,?)", (
            record, data["chart_id"], kind, data["context"]["matter"], turn, fingerprint, encode(data)))
        return data

    def history(self, chart_id, limit):
        rows = self.db.execute("""
            SELECT id,chart_id,kind,matter FROM records
            WHERE (? IS NULL AND kind='calculate') OR chart_id=?
            ORDER BY rowid DESC LIMIT ?""", (chart_id, chart_id, limit))
        return [dict(record_id=r, chart_id=c, kind=k, matter=m) for r,c,k,m in rows]
