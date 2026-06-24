"""ruth.context — the personal memory layer.

SQLite-backed. Two tiers: episodic (append-only log of what happened) and
semantic (distilled facts). Provenance and scope are first-class. The episodic
tier doubles as the VLA training corpus (see finetune/trajectories.py).

v1 retrieval is keyword + recency. Drop in sqlite-vec / LanceDB for vectors
without changing this interface.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

# Trust vocabulary — shared verbatim with ruth.broker's taint levels.
USER_DIRECT = "user_direct"
TRUSTED_APP = "trusted_app"
UNTRUSTED_CONTENT = "untrusted_content"


def _now() -> int:
    return int(time.time() * 1000)


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class Record:
    id: str
    kind: str  # 'episodic' | 'semantic' | 'derived'
    content: dict
    source_id: str
    scope: str
    confidence: float = 1.0
    observed_at: int = field(default_factory=_now)
    created_at: int = field(default_factory=_now)
    supersedes_id: Optional[str] = None
    status: str = "active"  # active | superseded | redacted | forgotten


class ContextStore:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
              id TEXT PRIMARY KEY, type TEXT, app_id TEXT, trust TEXT
            );
            CREATE TABLE IF NOT EXISTS records (
              id TEXT PRIMARY KEY, kind TEXT, content TEXT, source_id TEXT,
              scope TEXT, confidence REAL, observed_at INTEGER, created_at INTEGER,
              supersedes_id TEXT, status TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_records_scope ON records(scope);
            CREATE INDEX IF NOT EXISTS idx_records_kind ON records(kind);
            """
        )
        self.db.commit()

    # --- sources -----------------------------------------------------------
    def register_source(self, type: str, app_id: str, trust: str) -> str:
        sid = _id("src")
        self.db.execute(
            "INSERT INTO sources(id,type,app_id,trust) VALUES (?,?,?,?)",
            (sid, type, app_id, trust),
        )
        self.db.commit()
        return sid

    def source_trust(self, source_id: str) -> str:
        row = self.db.execute(
            "SELECT trust FROM sources WHERE id=?", (source_id,)
        ).fetchone()
        return row["trust"] if row else UNTRUSTED_CONTENT

    # --- write / read ------------------------------------------------------
    def write(
        self,
        content: dict,
        source_id: str,
        scope: str = "personal",
        kind: str = "episodic",
        confidence: float = 1.0,
    ) -> str:
        rec = Record(
            id=_id("rec"),
            kind=kind,
            content=content,
            source_id=source_id,
            scope=scope,
            confidence=confidence,
        )
        self.db.execute(
            "INSERT INTO records(id,kind,content,source_id,scope,confidence,"
            "observed_at,created_at,supersedes_id,status) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                rec.id, rec.kind, json.dumps(rec.content), rec.source_id, rec.scope,
                rec.confidence, rec.observed_at, rec.created_at, rec.supersedes_id,
                rec.status,
            ),
        )
        self.db.commit()
        return rec.id

    def read(
        self,
        query: str = "",
        scopes: Optional[list[str]] = None,
        kind: Optional[str] = None,
        k: int = 10,
    ) -> list[dict]:
        """v1: keyword + recency, gated by allowed scopes (the broker passes these)."""
        sql = "SELECT * FROM records WHERE status='active'"
        params: list[Any] = []
        if scopes is not None:
            sql += f" AND scope IN ({','.join('?' * len(scopes))})"
            params += scopes
        if kind:
            sql += " AND kind=?"
            params.append(kind)
        sql += " ORDER BY created_at DESC LIMIT 200"
        rows = self.db.execute(sql, params).fetchall()
        out = []
        q = query.lower()
        for r in rows:
            content = json.loads(r["content"])
            if q and q not in json.dumps(content).lower():
                continue
            out.append(self._row_to_dict(r, content))
            if len(out) >= k:
                break
        return out

    def forget(self, record_id: str, mode: str = "redact") -> None:
        if mode == "delete":
            self.db.execute("DELETE FROM records WHERE id=?", (record_id,))
        else:  # redact: keep the row, blank the content, mark status
            self.db.execute(
                "UPDATE records SET content=?, status='redacted' WHERE id=?",
                (json.dumps({"_redacted": True}), record_id),
            )
        self.db.commit()

    def provenance(self, record_id: str) -> dict:
        r = self.db.execute(
            "SELECT * FROM records WHERE id=?", (record_id,)
        ).fetchone()
        if not r:
            return {}
        s = self.db.execute(
            "SELECT * FROM sources WHERE id=?", (r["source_id"],)
        ).fetchone()
        return {
            "record_id": record_id,
            "source": dict(s) if s else None,
            "supersedes_id": r["supersedes_id"],
        }

    def _row_to_dict(self, r: sqlite3.Row, content: dict) -> dict:
        return {
            "id": r["id"], "kind": r["kind"], "content": content,
            "scope": r["scope"], "confidence": r["confidence"],
            "created_at": r["created_at"], "source_id": r["source_id"],
        }

    # --- trajectory export hook (for the VLA flywheel) ---------------------
    def episodic_trajectories(self) -> list[dict]:
        """Episodic UI-action records that carry a screenshot ref → training data."""
        rows = self.db.execute(
            "SELECT * FROM records WHERE kind='episodic' AND status='active' "
            "ORDER BY created_at ASC"
        ).fetchall()
        traj = []
        for r in rows:
            c = json.loads(r["content"])
            if c.get("type") == "ui_action" and "screenshot" in c:
                traj.append(c)
        return traj
