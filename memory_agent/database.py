import hashlib
import json
import math
import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9'-]*", re.IGNORECASE)
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can",
    "did", "do", "for", "from", "had", "has", "have", "how", "i", "in",
    "is", "it", "its", "me", "my", "of", "on", "or", "our", "please", "so",
    "that", "the", "their", "them", "there", "this", "to", "us", "was", "we",
    "were", "what", "when", "where", "which", "who", "why", "with", "you",
    "your",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _terms(text: str) -> list[str]:
    words = [match.group(0).lower() for match in _TOKEN_RE.finditer(text)]
    useful = [word for word in words if word not in _STOP_WORDS]
    return useful + ["pair:" + a + "_" + b for a, b in zip(useful, useful[1:])]


class MemoryStore:
    """SQLite-backed session store and persistent sparse TF-IDF vector index."""

    def __init__(self, path: str | Path = "memory.db") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._initialize()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                preferences_json TEXT NOT NULL DEFAULT '{}',
                task_state_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id),
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS messages_session_id_id
                ON messages(session_id, id);
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                text TEXT NOT NULL,
                content_hash TEXT NOT NULL UNIQUE,
                term_counts_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def create_session(self, session_id: str) -> None:
        now = _now()
        self.connection.execute(
            "INSERT OR IGNORE INTO sessions (id, created_at, updated_at) VALUES (?, ?, ?)",
            (session_id, now, now),
        )
        self.connection.commit()

    def session_exists(self, session_id: str) -> bool:
        return self.connection.execute(
            "SELECT 1 FROM sessions WHERE id = ?", (session_id,)
        ).fetchone() is not None

    def save_message(self, session_id: str, role: str, content: str) -> None:
        self.create_session(session_id)
        now = _now()
        with self.connection:
            self.connection.execute(
                "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, role, content, now),
            )
            self.connection.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id)
            )

    def recent_messages(self, session_id: str, limit: int = 8) -> list[dict[str, str]]:
        rows = self.connection.execute(
            """SELECT role, content FROM messages
               WHERE session_id = ? ORDER BY id DESC LIMIT ?""",
            (session_id, limit),
        ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def get_session_data(self, session_id: str) -> dict[str, Any]:
        row = self.connection.execute(
            "SELECT preferences_json, task_state_json FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            self.create_session(session_id)
            return {"preferences": {}, "task_state": {}}
        return {
            "preferences": json.loads(row["preferences_json"]),
            "task_state": json.loads(row["task_state_json"]),
        }

    def update_session_data(
        self,
        session_id: str,
        preferences: dict[str, Any] | None = None,
        task_state: dict[str, Any] | None = None,
    ) -> None:
        self.create_session(session_id)
        current = self.get_session_data(session_id)
        if preferences is not None:
            current["preferences"].update(preferences)
        if task_state is not None:
            current["task_state"].update(task_state)
        with self.connection:
            self.connection.execute(
                """UPDATE sessions SET preferences_json = ?, task_state_json = ?,
                   updated_at = ? WHERE id = ?""",
                (
                    json.dumps(current["preferences"], sort_keys=True),
                    json.dumps(current["task_state"], sort_keys=True),
                    _now(),
                    session_id,
                ),
            )

    @staticmethod
    def chunk_text(text: str, chunk_size: int = 700, overlap: int = 100) -> list[str]:
        if chunk_size <= overlap or overlap < 0:
            raise ValueError("chunk_size must be greater than a non-negative overlap")
        normalized = re.sub(r"\s+", " ", text).strip()
        if not normalized:
            return []
        chunks = []
        start = 0
        while start < len(normalized):
            end = min(start + chunk_size, len(normalized))
            if end < len(normalized):
                boundary = normalized.rfind(" ", start + chunk_size // 2, end)
                if boundary > start:
                    end = boundary
            chunks.append(normalized[start:end].strip())
            if end == len(normalized):
                break
            start = max(start + 1, end - overlap)
        return chunks

    def add_memory(
        self, text: str, source: str = "user", chunk_size: int = 700, overlap: int = 100
    ) -> int:
        inserted = 0
        with self.connection:
            for chunk in self.chunk_text(text, chunk_size, overlap):
                term_counts = Counter(_terms(chunk))
                if not term_counts:
                    continue
                normalized = re.sub(r"\s+", " ", chunk).strip().lower()
                digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
                cursor = self.connection.execute(
                    """INSERT OR IGNORE INTO memories
                       (source, text, content_hash, term_counts_json, created_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        source,
                        chunk,
                        digest,
                        json.dumps(term_counts, sort_keys=True),
                        _now(),
                    ),
                )
                inserted += cursor.rowcount
        return inserted

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        query_counts = Counter(_terms(query))
        if not query_counts:
            return []
        rows = self.connection.execute(
            """SELECT id, source, text, term_counts_json, created_at
               FROM memories ORDER BY id"""
        ).fetchall()
        if not rows:
            return []
        documents = [
            (row, json.loads(row["term_counts_json"]))
            for row in rows
        ]
        document_frequency: Counter[str] = Counter()
        for _, counts in documents:
            document_frequency.update(counts.keys())
        total_documents = len(documents)
        query_weights = {
            term: (1.0 + math.log(count)) *
            (math.log((1 + total_documents) / (1 + document_frequency[term])) + 1.0)
            for term, count in query_counts.items()
        }
        query_norm = math.sqrt(sum(weight * weight for weight in query_weights.values()))
        ranked = []
        for row, counts in documents:
            dot_product = 0.0
            document_norm = 0.0
            for term, count in counts.items():
                weight = (1.0 + math.log(count)) * (
                    math.log((1 + total_documents) / (1 + document_frequency[term])) + 1.0
                )
                document_norm += weight * weight
                dot_product += weight * query_weights.get(term, 0.0)
            if not dot_product:
                continue
            similarity = dot_product / (math.sqrt(document_norm) * query_norm)
            ranked.append(
                {
                    "id": row["id"],
                    "source": row["source"],
                    "text": row["text"],
                    "created_at": row["created_at"],
                    "score": similarity,
                }
            )
        ranked.sort(key=lambda result: (result["score"], result["id"]), reverse=True)
        return ranked[:limit]
