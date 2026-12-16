"""Small local vector cache. Passage text and queries never enter SQLite."""

from contextlib import contextmanager, closing
import json
import sqlite3


class VectorStore:
    def __init__(self, directory, collection):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / "vectors.sqlite3"
        self.collection = collection

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS vectors (
                    collection TEXT, partition TEXT, id TEXT, embedding TEXT, metadata TEXT,
                    PRIMARY KEY (collection, partition, id)
                ) WITHOUT ROWID
            """)
            yield db

    def read(self, *, partition=None, ids=None):
        selected = json.dumps(ids) if ids is not None else None
        with self.connect() as db:
            rows = db.execute("""
                SELECT id, embedding, metadata FROM vectors
                WHERE collection = ? AND (? IS NULL OR partition = ?)
                  AND (? IS NULL OR id IN (SELECT value FROM json_each(?)))
                ORDER BY id
            """, (self.collection, partition, partition, selected, selected)).fetchall()
        return {key: (json.loads(vector), json.loads(metadata)) for key, vector, metadata in rows}

    def get(self, *, ids=None, where=None, include=None):
        filters = where or {}
        records = self.read(partition=filters.get("partition"), ids=ids)
        selected = [(key, vector, metadata) for key, (vector, metadata) in records.items()
                    if all(metadata.get(name) == value for name, value in filters.items())]
        result = {"ids": [key for key, _, _ in selected]}
        fields = include if include is not None else ("documents", "metadatas")
        if "documents" in fields:
            result["documents"] = [None] * len(selected)
        if "embeddings" in fields:
            result["embeddings"] = [vector for _, vector, _ in selected]
        if "metadatas" in fields:
            result["metadatas"] = [metadata for _, _, metadata in selected]
        return result

    def upsert(self, *, ids, embeddings, metadatas):
        with self.connect() as db:
            self.write(db, zip(ids, embeddings, metadatas, strict=True))

    def write(self, db, rows):
        db.executemany("INSERT OR REPLACE INTO vectors VALUES (?, ?, ?, ?, ?)",
                       ((self.collection, metadata["partition"], key,
                         json.dumps(vector, allow_nan=False), json.dumps(metadata))
                        for key, vector, metadata in rows))

    def reconcile(self, partition, rows):
        with self.connect() as db:
            self.write(db, ((key, vector, metadata) for key, (vector, metadata) in rows.items()))
            db.execute("""
                DELETE FROM vectors WHERE collection = ? AND partition = ?
                AND id NOT IN (SELECT value FROM json_each(?))
            """, (self.collection, partition, json.dumps(list(rows))))

    def delete(self, *, ids):
        with self.connect() as db:
            db.execute("""
                DELETE FROM vectors WHERE collection = ? AND id IN (SELECT value FROM json_each(?))
            """, (self.collection, json.dumps(ids)))
