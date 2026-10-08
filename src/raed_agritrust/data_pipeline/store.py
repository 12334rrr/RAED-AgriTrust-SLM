"""SQLite transaction checkpoints and global persistent grouping state."""
from __future__ import annotations

import json
import sqlite3
import zlib
from pathlib import Path

from .contract import dumps


class Store:
    def __init__(self, path: Path, binding: str, cache_mib: int = 128):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute(f"PRAGMA cache_size={-cache_mib * 1024}")
        self.db.execute("PRAGMA temp_store=FILE")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS records(
          rid TEXT PRIMARY KEY, source TEXT NOT NULL, family TEXT NOT NULL,
          exact_key TEXT NOT NULL, state TEXT NOT NULL, benchmark INTEGER NOT NULL,
          risk INTEGER NOT NULL, payload BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS originals(hash TEXT PRIMARY KEY,body BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS links(
          locator_key TEXT PRIMARY KEY,rid TEXT,source TEXT NOT NULL,state TEXT NOT NULL,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS progress(path TEXT PRIMARY KEY,next_position INTEGER NOT NULL,complete INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS exact_groups(key TEXT PRIMARY KEY,representative TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS aliases(key TEXT PRIMARY KEY,family TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS parents(node TEXT PRIMARY KEY,parent TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS near_keys(key TEXT NOT NULL,rid TEXT NOT NULL,PRIMARY KEY(key,rid)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS relations(left_id TEXT,right_id TEXT,kind TEXT,score TEXT,
          PRIMARY KEY(left_id,right_id,kind));
        CREATE TABLE IF NOT EXISTS split_groups(family TEXT PRIMARY KEY,group_id TEXT,split TEXT,benchmark INTEGER);
        CREATE TABLE IF NOT EXISTS chunks(
          text_hash TEXT PRIMARY KEY,chunk_id TEXT NOT NULL,payload TEXT NOT NULL,formal_index INTEGER NOT NULL);
        CREATE UNIQUE INDEX IF NOT EXISTS unique_chunk_id ON chunks(chunk_id);
        CREATE TABLE IF NOT EXISTS chunk_links(
          chunk_id TEXT PRIMARY KEY,text_hash TEXT,record_id TEXT,payload TEXT NOT NULL);
        """)
        old = self.get("binding")
        if old is not None and old != binding:
            self.db.close()
            raise ValueError("checkpoint input/config/code/runtime binding changed; use a new run_id")
        self.set("binding", binding)
        self.db.commit()

    def get(self, key: str):
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set(self, key: str, value):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, dumps(value)))

    def root(self, node: str) -> str:
        path = []
        while True:
            row = self.db.execute("SELECT parent FROM parents WHERE node=?", (node,)).fetchone()
            if not row or row[0] == node:
                break
            path.append(node)
            node = row[0]
        for child in path:
            self.db.execute("UPDATE parents SET parent=? WHERE node=?", (node, child))
        return node

    def union(self, left: str, right: str):
        a, b = self.root(left), self.root(right)
        if a != b:
            a, b = sorted((a, b))
            self.db.execute("INSERT OR REPLACE INTO parents VALUES(?,?)", (b, a))

    def group_aliases(self, family: str, aliases: list[str]):
        for key in aliases:
            old = self.db.execute("SELECT family FROM aliases WHERE key=?", (key,)).fetchone()
            if old:
                self.union(family, old[0])
            else:
                self.db.execute("INSERT INTO aliases VALUES(?,?)", (key, family))

    def insert(self, record: dict, original: str, source: str, link: dict) -> str:
        rid, key, family = record["record_id"], record["dedup"]["exact_group"], record["source_family"]
        existing = self.db.execute("SELECT payload FROM records WHERE rid=?", (rid,)).fetchone()
        if existing:
            old = self.unpack(existing[0])
            if old["content"] != record["content"] or old["original_text_hash"] != record["original_text_hash"]:
                raise ValueError("record_id collision with different content")
            terminal = "duplicate_input"
        else:
            old = self.db.execute("SELECT representative FROM exact_groups WHERE key=?", (key,)).fetchone()
            if old:
                other = self.db.execute("SELECT family FROM records WHERE rid=?", (old[0],)).fetchone()[0]
                self.union(family, other)
                terminal = "duplicate_content"
                if rid < old[0]:
                    self.db.execute("UPDATE exact_groups SET representative=? WHERE key=?", (rid, key))
            else:
                self.db.execute("INSERT INTO exact_groups VALUES(?,?)", (key, rid))
                terminal = record["quality"]["terminal_state"]
            self.db.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)", (
                rid, source, family, key, record["quality"]["terminal_state"],
                int(record["metadata"].get("benchmark_or_eval_origin", False)),
                int(record["quality"]["rule_signals"]["high_risk"]), self.pack(record)))
            self.group_aliases(family, record["dedup"].pop("work_aliases"))
            self.db.execute("INSERT OR IGNORE INTO originals VALUES(?,?)", (
                record["original_text_hash"], zlib.compress(original.encode("utf-8"), 1)))
        link["record_id"], link["terminal_state"] = rid, terminal
        self.db.execute("INSERT INTO links VALUES(?,?,?,?,?)", (link["locator_key"], rid, source, terminal, dumps(link)))
        return terminal

    @staticmethod
    def pack(row: dict) -> bytes:
        return zlib.compress(dumps(row).encode("utf-8"), 1)

    @staticmethod
    def unpack(payload: bytes) -> dict:
        return json.loads(zlib.decompress(payload))

    def original(self, sha: str) -> str:
        row = self.db.execute("SELECT body FROM originals WHERE hash=?", (sha,)).fetchone()
        if not row:
            raise ValueError("original text missing")
        return zlib.decompress(row[0]).decode("utf-8")

    def record(self, rid: str) -> dict:
        return self.unpack(self.db.execute("SELECT payload FROM records WHERE rid=?", (rid,)).fetchone()[0])

    def close(self):
        self.db.commit()
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.close()
