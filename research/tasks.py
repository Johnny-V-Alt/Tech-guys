"""Durable research task/checkpoint store, separate from the article database."""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone, timedelta
from pathlib import Path


class WorkerBusy(RuntimeError):
    pass


class LeaseLost(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_request(value: dict) -> dict:
    if not isinstance(value, dict):
        raise ValueError("request_object_required")
    allowed = {"question", "start", "end", "topic", "sources", "mode", "execution"}
    if set(value) - allowed:
        raise ValueError("unknown_request_fields")
    question = value.get("question")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
        raise ValueError("invalid_question")
    result = {"question": question.strip(), "mode": value.get("mode", "hybrid"),
              "execution": value.get("execution", "praisonai")}
    if result["mode"] not in {"keyword", "vector", "semantic", "hybrid", "rerank"}:
        raise ValueError("invalid_search_mode")
    if result["execution"] not in {"praisonai", "evidence_extract"}:
        raise ValueError("invalid_execution")
    if not value.get('start') and not value.get('end') and re.search(r'过去(?:七|7)天|(?:past|last) (?:seven|7) days',question,re.I):
        stamp = datetime.now(timezone.utc)
        value = {**value, 'start': (stamp-timedelta(days=7)).isoformat(), 'end': stamp.isoformat()}
    parsed_dates = {}
    for key in ("start", "end"):
        if value.get(key) is not None:
            item = value[key]
            if not isinstance(item, str) or len(item) > 40:
                raise ValueError("invalid_date")
            try:
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", item):
                    parsed_dates[key] = datetime.combine(date.fromisoformat(item), datetime.min.time(), timezone.utc)
                else:
                    parsed_dates[key] = datetime.fromisoformat(item.replace("Z", "+00:00"))
                    if parsed_dates[key].tzinfo is None:
                        raise ValueError("invalid_date")
            except ValueError:
                raise ValueError("invalid_date") from None
            result[key] = item
    if "start" in parsed_dates and "end" in parsed_dates:
        duration = parsed_dates["end"] - parsed_dates["start"]
        if duration < timedelta(0) or duration > timedelta(days=366):
            raise ValueError("invalid_date_range")
    if value.get("topic") is not None:
        if not isinstance(value["topic"], str) or not 1 <= len(value["topic"]) <= 100:
            raise ValueError("invalid_topic")
        result["topic"] = value["topic"]
    if value.get("sources") is not None:
        if not isinstance(value["sources"], list) or len(value["sources"]) > 50 or any(
            not isinstance(x, str) or not 1 <= len(x) <= 200 for x in value["sources"]
        ):
            raise ValueError("invalid_sources")
        result["sources"] = list(dict.fromkeys(value["sources"]))
    return result


class TaskStore:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "research.sqlite"
        with self._db() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY, request TEXT NOT NULL, state TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                attempt INTEGER NOT NULL DEFAULT 0, report TEXT, failure_reason TEXT,
                checkpoint TEXT, lease_token TEXT, lease_until REAL);
              CREATE TABLE IF NOT EXISTS events (
                task_id TEXT NOT NULL REFERENCES tasks(id), sequence INTEGER NOT NULL,
                at TEXT NOT NULL, type TEXT NOT NULL, level TEXT NOT NULL,
                tool TEXT, data TEXT NOT NULL, PRIMARY KEY(task_id,sequence));
              CREATE TABLE IF NOT EXISTS claim_reviews (
                task_id TEXT NOT NULL REFERENCES tasks(id), claim_id TEXT NOT NULL,
                report_hash TEXT NOT NULL, reviewer TEXT NOT NULL, decision TEXT NOT NULL,
                note TEXT NOT NULL, reviewed_at TEXT NOT NULL,
                PRIMARY KEY(task_id, claim_id));
              CREATE TABLE IF NOT EXISTS worker_lease (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), task_id TEXT,
                token TEXT, expires REAL);
              INSERT OR IGNORE INTO worker_lease(singleton) VALUES(1);
            """)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def _id(self, task_id):
        if not isinstance(task_id, str) or not re.fullmatch(r"[a-f0-9]{32}", task_id):
            raise ValueError("invalid_task_id")
        return task_id

    def _event(self, db, task_id, kind, data=None, level="info", tool=None):
        sequence = db.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM events WHERE task_id=?", (task_id,)).fetchone()[0]
        db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",
                   (task_id, sequence, utc(), kind, level, tool, json.dumps(data or {}, ensure_ascii=False)))

    def _expire(self, db):
        expired = db.execute("SELECT id FROM tasks WHERE state='running' AND lease_until < ?", (time.time(),)).fetchall()
        for row in expired:
            db.execute("UPDATE tasks SET state='interrupted',failure_reason='worker_lease_expired',updated_at=?,lease_token=NULL,lease_until=NULL WHERE id=?", (utc(), row["id"]))
            self._event(db, row["id"], "interrupted", {"reason": "worker_lease_expired"}, "warning")
        db.execute("UPDATE worker_lease SET task_id=NULL,token=NULL,expires=NULL WHERE expires < ?", (time.time(),))

    def create(self, request):
        request = validate_request(request)
        task_id, timestamp = uuid.uuid4().hex, utc()
        with self._db() as db:
            db.execute("INSERT INTO tasks(id,request,state,created_at,updated_at) VALUES(?,?,'queued',?,?)",
                       (task_id, json.dumps(request, ensure_ascii=False), timestamp, timestamp))
            self._event(db, task_id, "created", {"execution": request["execution"]})
        return self.get(task_id)

    def _record(self, db, row):
        if row is None:
            raise KeyError("task_not_found")
        record = dict(row)
        record["request"] = json.loads(record["request"])
        record["question"] = record["request"]["question"]
        record["report"] = json.loads(record["report"]) if record["report"] else None
        record["checkpoint"] = json.loads(record["checkpoint"]) if record["checkpoint"] else None
        record.pop("lease_token", None)
        record["claim_reviews"] = [dict(r) for r in db.execute("SELECT * FROM claim_reviews WHERE task_id=?", (row["id"],))]
        record["needs_configuration"] = record["state"] == "needs_configuration"
        record["events"] = [dict(r) for r in db.execute("SELECT sequence,at,type,level,tool,data FROM events WHERE task_id=? ORDER BY sequence", (row["id"],))]
        for event in record["events"]:
            event["data"] = json.loads(event["data"])
        return record

    def get(self, task_id):
        self._id(task_id)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db)
            return self._record(db, db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())

    def list(self, limit=100):
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db)
            return [{k:v for k,v in self._record(db,row).items() if k not in {"report","events","checkpoint"}} for row in db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (min(max(int(limit), 1), 100),)).fetchall()]

    def claim(self, task_id, lease_seconds=45):
        self._id(task_id)
        token = uuid.uuid4().hex
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db)
            row = db.execute("SELECT state FROM tasks WHERE id=?", (task_id,)).fetchone()
            if row is None:
                raise KeyError("task_not_found")
            if row["state"] in {"succeeded", "abstained"}:
                return None
            if db.execute("SELECT token FROM worker_lease WHERE singleton=1").fetchone()[0]:
                raise WorkerBusy("research_worker_busy")
            if row["state"] != "queued":
                raise ValueError("task_must_be_retried")
            until = time.time() + lease_seconds
            db.execute("UPDATE worker_lease SET task_id=?,token=?,expires=? WHERE singleton=1", (task_id, token, until))
            db.execute("UPDATE tasks SET state='running',attempt=attempt+1,updated_at=?,lease_token=?,lease_until=? WHERE id=?", (utc(), token, until, task_id))
            self._event(db, task_id, "started", {"concurrency": 1})
        return token

    def heartbeat(self, task_id, token, lease_seconds=45):
        with self._db() as db:
            until = time.time() + lease_seconds
            changed = db.execute("UPDATE tasks SET lease_until=? WHERE id=? AND lease_token=? AND state='running' AND lease_until > ?", (until, task_id, token, time.time())).rowcount
            if changed != 1:
                raise LeaseLost("worker_lease_lost")
            db.execute("UPDATE worker_lease SET expires=? WHERE token=?", (until, token))

    def event(self, task_id, token, kind, data=None, level="info", tool=None):
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM tasks WHERE id=? AND lease_token=? AND state='running' AND lease_until > ?", (task_id, token, time.time())).fetchone():
                raise LeaseLost("worker_lease_lost")
            self._event(db, task_id, kind, data, level, tool)

    def checkpoint(self, task_id, token, value):
        with self._db() as db:
            if db.execute("UPDATE tasks SET checkpoint=?,updated_at=? WHERE id=? AND lease_token=? AND state='running' AND lease_until > ?", (json.dumps(value, ensure_ascii=False), utc(), task_id, token, time.time())).rowcount != 1:
                raise LeaseLost("worker_lease_lost")

    def finish(self, task_id, token, state, report=None, reason=None):
        if state not in {"succeeded", "abstained", "failed", "needs_configuration", "interrupted"}:
            raise ValueError("invalid_terminal_state")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("UPDATE tasks SET state=?,report=?,failure_reason=?,updated_at=?,lease_token=NULL,lease_until=NULL WHERE id=? AND lease_token=? AND state='running' AND lease_until > ?",
                          (state, json.dumps(report, ensure_ascii=False) if report is not None else None, reason, utc(), task_id, token, time.time())).rowcount != 1:
                raise LeaseLost("worker_lease_lost")
            db.execute("UPDATE worker_lease SET task_id=NULL,token=NULL,expires=NULL WHERE token=?", (token,))
            self._event(db, task_id, state, {"reason": reason}, "info" if state == "succeeded" else "warning")
        return self.get(task_id)

    def retry(self, task_id):
        self._id(task_id)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db)
            row = db.execute("SELECT state FROM tasks WHERE id=?", (task_id,)).fetchone()
            if row is None:
                raise KeyError("task_not_found")
            if row["state"] in {"failed", "interrupted", "needs_configuration"}:
                db.execute("UPDATE tasks SET state='queued',report=NULL,failure_reason=NULL,checkpoint=NULL,updated_at=? WHERE id=?", (utc(), task_id))
                self._event(db, task_id, "requeued")
        return self.get(task_id)

    def review_claim(self, task_id, claim_id, decision, reviewer, note):
        """Explicit operator action; never called by Agents or MCP tools."""
        import hashlib
        self._id(task_id)
        if decision not in {'supported', 'rejected', 'needs_changes'}:
            raise ValueError('invalid_review_decision')
        if not isinstance(reviewer,str) or not 1 <= len(reviewer.strip()) <= 80:
            raise ValueError('invalid_reviewer')
        if not isinstance(note,str) or not 1 <= len(note.strip()) <= 1000:
            raise ValueError('review_note_required')
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT state,report FROM tasks WHERE id=?',(task_id,)).fetchone()
            if not row or row['state']!='succeeded' or not row['report']:
                raise ValueError('completed_report_required')
            report=json.loads(row['report'])
            if not any(c['id']==claim_id for c in report.get('claims',[])):
                raise ValueError('unknown_claim')
            digest=hashlib.sha256(row['report'].encode('utf-8')).hexdigest()
            db.execute('INSERT OR REPLACE INTO claim_reviews VALUES(?,?,?,?,?,?,?)',
                       (task_id,claim_id,digest,reviewer.strip(),decision,note.strip(),utc()))
            self._event(db,task_id,'human_review',{'claim_id':claim_id,'decision':decision,'reviewer':reviewer.strip(),'note':note.strip(),'report_hash':digest})
        return self.get(task_id)
