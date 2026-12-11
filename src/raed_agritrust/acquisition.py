"""Persistent public asset queue. No credentials, paid APIs or teacher calls.

Only explicit download=yes objects are executable. Terminal raw assets are
registered immediately; data usage remains governed by the existing pipeline.
"""
from __future__ import annotations

import bz2
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import gzip
import csv
import hashlib
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

from .dashboard.registration import partial_owner
from .dashboard.registration import raw_path, register_batch, register_restoration
from .archives import validate_zip
from .data_pipeline.contract import digest, file_hash
from .data_pipeline.inventory import atomic_json, now

SCHEMA = "public-acquisition-queue-v1"
UA = "RAED-AgriTrust-SLM/1.0 (private agricultural research; public datasets)"


class ResourceLimit(OSError):
    """A configured byte/disk boundary, distinct from transport/lock errors."""


def retry_after(value, timestamp=None):
    timestamp = time.time() if timestamp is None else timestamp
    try:
        return max(timestamp, timestamp + float(value))
    except (TypeError, ValueError):
        try:
            return max(timestamp, parsedate_to_datetime(value).timestamp())
        except (TypeError, ValueError, OverflowError):
            return timestamp + 60


def checked_url(url, hosts):
    p = urllib.parse.urlsplit(url)
    if (p.scheme != "https" or p.hostname not in hosts or p.username or p.password
            or p.port not in (None, 443) or p.fragment):
        raise ValueError("URL outside explicit HTTPS host scope")
    if any(k.lower() in {"api_key", "key", "token", "password"}
           for k, _ in urllib.parse.parse_qsl(p.query)):
        raise ValueError("credential query parameters are not supported")
    return url


class Redirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@contextmanager
def lease(path, *, wait=False):
    """OS advisory lock releases after crash; PID is informational, never kill it."""
    import fcntl
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("acquisition already running") from exc
        f.seek(0)
        f.truncate()
        json.dump({"pid": os.getpid(), "started_at": now()}, f)
        f.flush()
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def validate_asset(path, spec, expanded_max):
    size = path.stat().st_size
    if size <= 0 or size > spec.get("max_bytes", size):
        raise ValueError("file is empty or exceeds byte budget")
    actual = file_hash(path)
    if spec.get("expected_sha256") and actual != spec["expected_sha256"]:
        raise ValueError("upstream SHA256 mismatch")
    if spec.get('expected_md5'):
        md5 = hashlib.md5(usedforsecurity=False)
        with path.open('rb') as f:
            while block := f.read(1024*1024):
                md5.update(block)
        if md5.hexdigest() != spec['expected_md5']:
            raise ValueError('upstream MD5 mismatch')
    if spec.get("expected_bytes") is not None and path.stat().st_size != spec["expected_bytes"]:
        raise ValueError("upstream byte count mismatch")
    with path.open("rb") as f:
        prefix = f.read(512).lstrip()
    kind = spec["format"]
    if kind == 'zip':
        validate_zip(path, expanded_max)
    if kind == 'gzip':
        size=0
        with gzip.open(path,'rb') as stream:
            while block:=stream.read(1024*1024):
                size+=len(block)
                if size>expanded_max:raise ValueError('expanded gzip budget exceeded')
    if kind == "pdf" and not prefix.startswith(b"%PDF-"):
        raise ValueError("not a PDF signature")
    if kind == 'json':
        if path.stat().st_size > 16*1024*1024:
            raise ValueError('JSON asset exceeds bounded object size')
        json.loads(path.read_text(encoding='utf-8'))
    if kind == "csv":
        if size > 8 << 20:
            raise ValueError("CSV exceeds bounded object size")
        with path.open(encoding=spec.get("text_encoding", "utf-8-sig"), newline="") as handle:
            try:
                nonempty = sum(any(cell.strip() for cell in row) for row in csv.reader(handle, strict=True))
            except csv.Error as error:
                raise ValueError("invalid CSV structure") from error
            if not nonempty:
                raise ValueError("CSV has no readable rows")
    if kind == 'utf8-text':
        if path.stat().st_size > 8*1024*1024:
            raise ValueError('text asset exceeds bounded object size')
        text=path.read_text(encoding='utf-8-sig')
        if '\x00' in text or re.match(r'\s*(?:<!DOCTYPE\s+html|<html\b)',text,re.I):
            raise ValueError('HTML or NUL instead of plain text')
    if kind in ("xml", "xml.bz2", "xml.gz", "jats"):
        opener = bz2.open if kind.endswith("bz2") else gzip.open if kind.endswith("gz") else open
        with opener(path, "rb") as f:
            header = f.read(65536)
        # ElementTree never resolves external DTDs. JATS PUBLIC doctype is
        # permitted; all ENTITY declarations/internal subsets remain forbidden.
        unsafe = br'<!\s*ENTITY|<!DOCTYPE[^>]*\[' if kind == 'jats' else br'<!\s*(DOCTYPE|ENTITY)'
        if not header.lstrip().startswith(b"<") or re.search(unsafe, header, re.I):
            raise ValueError("unsafe or non-XML asset")
        # Stream and validate the complete compressed container and XML document.
        size, count = 0, 0
        parser = ET.XMLPullParser(events=("start", "end"))
        stack = []
        with opener(path, "rb") as f:
            tail = b""
            while block := f.read(1024 * 1024):
                size += len(block)
                if size > expanded_max:
                    raise ValueError("expanded XML budget exceeded")
                if re.search(unsafe, tail + block, re.I):
                    raise ValueError("unsafe XML declaration")
                tail = block[-64:]
                parser.feed(block)
                for event, elem in parser.read_events():
                    if event == "start":
                        stack.append(elem)
                    else:
                        count += 1
                        elem.clear()
                        if len(stack) > 1:
                            stack[-2].remove(elem)
                        stack.pop()
            parser.close()
        if not count:
            raise ValueError("empty XML document")
    return actual


class Queue:
    def __init__(self, root, plan):
        self.root, self.plan = Path(root).resolve(), plan
        if plan["schema_version"] != SCHEMA or plan["spend_cap"] != 0:
            raise ValueError("unsupported plan or nonzero spend cap")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,90}", plan["run_id"]):
            raise ValueError("unsafe run ID")
        self.directory = self.root / "data/interim" / plan["run_id"]
        self.metrics = {"bytes": 0, "http": None}

    def connect(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.directory / "_queue.sqlite")
        db.row_factory = sqlite3.Row
        db.executescript("""
          PRAGMA journal_mode=WAL;
          CREATE TABLE IF NOT EXISTS checkpoint(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS source(id TEXT PRIMARY KEY,spec TEXT NOT NULL,
            blocked INTEGER NOT NULL DEFAULT 0,next_retry REAL NOT NULL DEFAULT 0);
          CREATE TABLE IF NOT EXISTS object(id TEXT PRIMARY KEY,source_id TEXT NOT NULL,
            spec TEXT NOT NULL,state TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,
            next_retry REAL NOT NULL DEFAULT 0,bytes INTEGER,sha256 TEXT,error TEXT);
          CREATE TABLE IF NOT EXISTS attempt(id INTEGER PRIMARY KEY,object_id TEXT,
            started_at TEXT,finished_at TEXT,http INTEGER,bytes INTEGER,error TEXT);
        """)
        bound = db.execute("SELECT value FROM checkpoint WHERE key='plan_sha256'").fetchone()
        if bound and bound[0] != digest(self.plan):
            db.close()
            raise ValueError("plan changed; create a fresh queue run ID")
        db.execute("INSERT OR IGNORE INTO checkpoint VALUES('plan_sha256',?)", (digest(self.plan),))
        for source in self.plan["sources"]:
            db.execute("INSERT OR IGNORE INTO source(id,spec) VALUES(?,?)", (source["source_id"], json.dumps(source)))
        for spec in self.plan["objects"]:
            checked_url(spec["url"], spec.get("allowed_hosts", self.plan["allowed_hosts"]))
            raw_path(self.root, spec["path"])
            state = "queued" if spec["rights"]["download"] == "yes" else "rights_unknown"
            db.execute("INSERT OR IGNORE INTO object(id,source_id,spec,state) VALUES(?,?,?,?)",
                       (spec["object_id"], spec["source_id"], json.dumps(spec), state))
        # Leased worker may have died during a download. Its .part is owned by spec hash.
        db.execute("UPDATE object SET state='retry_wait' WHERE state='downloading'")
        # The raw file is the source of truth. If a verified asset was removed from disk
        # (manual cleanup, disk repair), reset its queue row so a fresh run re-downloads it
        # instead of reporting a false-complete snapshot.
        for row in db.execute("SELECT id,spec,bytes,sha256 FROM object WHERE state='downloaded_verified'").fetchall():
            spec = json.loads(row["spec"])
            try:
                target = raw_path(self.root, spec["path"])
            except ValueError:
                continue
            invalid = not target.is_file()
            if self.plan.get("dashboard_snapshot") and not invalid:
                invalid = target.stat().st_size != row["bytes"] or file_hash(target) != row["sha256"]
            if invalid:
                db.execute("UPDATE object SET state='retry_wait',attempts=0,next_retry=0,bytes=NULL,sha256=NULL,error=NULL WHERE id=?",
                           (row["id"],))
        # Compatibility repair for early queue-v1 registration contention.
        # Attempt logs stay immutable; only the recoverable object state moves.
        db.execute("""UPDATE object SET state='retry_wait' WHERE state='blocked_by_resource'
          AND error LIKE 'FileExistsError:%dashboard-raw-extensions.lock%'
          AND attempts<?""",(self.plan['max_attempts'],))
        if self.plan.get("dashboard_snapshot"):
            # A deliberate retry starts a fresh attempt budget. Keep the server's
            # Retry-After and access decisions in the source checkpoint.
            db.execute("""UPDATE object SET state='retry_wait',attempts=0,next_retry=0
                          WHERE state IN ('blocked_by_resource','failed','retry_wait')""")
        db.commit()
        return db

    def dry_run(self):
        """Deliberately no connection, file creation, HTTP, HEAD or DNS."""
        executable = [s for s in self.plan["objects"] if s["rights"]["download"] == "yes"]
        return {"mode": "dry-run", "network_requests": 0, "objects": len(executable),
                "expected_bytes": sum(s.get("expected_bytes") or 0 for s in executable),
                "unknown_sizes": sum(s.get("expected_bytes") is None for s in executable),
                "disk_free": shutil.disk_usage(self.root).free, "spend_cap": 0}

    def download(self, spec, opener, remaining):
        target = raw_path(self.root, spec["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        dashboard = self.plan.get("dashboard_snapshot")
        expanded = spec.get("expanded_max_bytes", self.plan["expanded_max_bytes"])
        hosts = spec.get("allowed_hosts", self.plan["allowed_hosts"])
        storage = self.root / "data/interim/pipeline-download-ui"
        if target.exists():
            try:
                sha = validate_asset(target, spec, expanded)
            except (ValueError, EOFError, ET.ParseError):
                if not dashboard or not spec.get("expected_sha256"):
                    raise
                quarantine = storage / "quarantine" / uuid.uuid4().hex / spec["path"]
                quarantine.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, quarantine)
            else:
                self.register(spec)
                return {"bytes": target.stat().st_size, "sha256": sha, "http": None, "transferred": 0}
        part = target.with_name(target.name + ".part")
        meta_path = self.directory / ("_partial-" + digest(spec) + ".json")
        owner = digest(spec)
        if dashboard:
            # Scope ownership to the reviewed spec, across batch and single-object jobs.
            key = owner = partial_owner(spec)
            part = target.with_name(f"{target.name}.{key[:16]}.part")
            meta_path = storage / "partials" / f"_{key}.json"
        if part.is_symlink() or meta_path.is_symlink():
            raise ValueError("partial path must not be a symlink")
        old = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        if part.exists() and old.get("spec_sha256") != owner:
            raise ValueError("unowned partial file")
        complete_md5 = False
        if part.exists() and spec.get('expected_md5'):
            md5 = hashlib.md5(usedforsecurity=False)
            with part.open('rb') as f:
                while block := f.read(1024*1024):
                    md5.update(block)
            complete_md5 = md5.hexdigest() == spec['expected_md5']
        if part.exists() and ((spec.get('expected_bytes') == part.stat().st_size
                and spec.get('expected_sha256')) or complete_md5):
            try:
                sha = validate_asset(part, spec, expanded)
            except ValueError:
                if not dashboard:
                    raise
            else:
                os.replace(part, target)
                self.register(spec)
                return {"bytes": target.stat().st_size, "sha256": sha, "http": None, "transferred": 0}
        offset = part.stat().st_size if part.exists() else 0
        if spec.get("expected_bytes") is not None and offset >= spec["expected_bytes"]:
            offset = 0
        etag = old.get("etag")
        validator = etag if etag and not etag.startswith("W/") else old.get("last_modified")
        if not validator and not spec.get("expected_sha256"):
            offset = 0
        headers = {"User-Agent": UA, "Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
            if validator:
                headers["If-Range"] = validator
        maximum = min(spec["max_bytes"], remaining)
        if spec.get("expected_bytes") and spec["expected_bytes"] - offset > maximum:
            raise ResourceLimit("object exceeds remaining byte budget")
        expected = spec.get("expected_bytes")
        allocation = min(maximum, expected) if expected is not None else maximum
        if shutil.disk_usage(self.root).free < allocation + self.plan["reserve_bytes"]:
            raise ResourceLimit("disk reserve boundary")
        self.metrics['http'] = -1  # Request attempted, even if connection times out.
        with opener.open(urllib.request.Request(spec["url"], headers=headers), timeout=self.plan["timeout_seconds"]) as r:
            self.metrics['http'] = r.status
            checked_url(r.geturl(), hosts)
            resumed = r.status == 206 and offset > 0
            if r.status not in (200, 206) or (r.status == 206 and not resumed):
                raise ValueError("unexpected HTTP partial/status")
            if resumed:
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
                if not match or int(match[1]) != offset or int(match[2]) + 1 != int(match[3]):
                    raise ValueError("Content-Range inconsistent")
                if etag and r.headers.get("ETag") != etag:
                    raise ValueError("ETag changed; mixed version refused")
                if not etag and old.get("last_modified") and r.headers.get("Last-Modified") != old["last_modified"]:
                    raise ValueError("Last-Modified changed; mixed version refused")
            else:
                offset = 0
            if "html" in r.headers.get("Content-Type", "").lower() and spec["format"] not in ("html", "text"):
                raise ValueError("HTML response instead of requested asset")
            length = int(r.headers["Content-Length"]) if r.headers.get("Content-Length") else None
            if expected is not None and length is not None and offset + length != expected:
                raise ValueError("upstream byte count mismatch")
            if length is not None and length > maximum:
                raise ResourceLimit("Content-Length exceeds byte budget")
            atomic_json(meta_path, {"spec_sha256": owner, "etag": r.headers.get("ETag"),
                                  "last_modified": r.headers.get("Last-Modified")})
            count, updated = 0, time.monotonic()
            with part.open("ab" if resumed else "wb") as f:
                while block := r.read(1024 * 1024):
                    count += len(block)
                    self.metrics['bytes'] = count
                    if expected is not None and offset + count > expected:
                        raise ValueError("upstream byte count mismatch")
                    if count > maximum or offset + count > spec["max_bytes"]:
                        raise ValueError("stream exceeded byte budget")
                    f.write(block)
                    if time.monotonic() - updated > (1 if dashboard else 20):
                        print(json.dumps({"object": spec["object_id"], "bytes": offset + count,
                                          "received": count, "phase": "downloading"}), flush=True)
                        updated = time.monotonic()
                f.flush()
                os.fsync(f.fileno())
            if count == 0 or (length is not None and count != length):
                raise ValueError("truncated response; partial retained")
        if dashboard:
            print(json.dumps({"object": spec["object_id"], "phase": "validating", "received": count}), flush=True)
        sha = validate_asset(part, spec, expanded)
        os.replace(part, target)
        self.register(spec)
        return {"bytes": target.stat().st_size, "sha256": sha, "http": r.status, "transferred": count}

    def register(self, spec):
        if self.plan.get("dashboard_snapshot"):
            register_restoration(self.root, {
                "path": spec["path"], "dataset": spec["dataset"], "source_id": spec["source_id"],
                "parsed_records": None, "adapter": spec.get("dashboard_adapter", "file_asset"),
                "display": spec.get("dashboard_preview", False), "version": spec["dashboard_version"],
                "upstream": spec["url"], "expected_sha256": spec.get("expected_sha256"),
                "save": spec.get("dashboard_save", False),
                "display_name": spec.get("original_filename"),
                "text_encoding": spec.get("text_encoding", "utf-8-sig"),
                "licence": spec.get("dashboard_licence"),
                "source_title": spec.get("dashboard_source_title"),
            })
            return
        for attempt in range(50):
            try:
                register_batch(self.root, [{"path": spec["path"], "dataset": spec["dataset"],
                               "adapter": spec.get("dashboard_adapter", "file_asset"),
                               "source_id": spec["source_id"], "parsed_records": None}])
                return
            except FileExistsError:
                if attempt==49:
                    raise
                time.sleep(0.1)

    def publish_extensions(self, db):
        if not self.plan.get("dashboard_publish_extensions"):
            return
        specs = []
        for row in db.execute("SELECT spec FROM object WHERE state='downloaded_verified'"):
            spec = json.loads(row["spec"])
            specs.append({"path": spec["path"], "dataset": spec["dataset"],
                          "adapter": spec.get("dashboard_adapter", "file_asset"),
                          "source_id": spec["source_id"], "parsed_records": None})
        if not specs:
            return
        for attempt in range(50):
            try:
                register_batch(self.root, specs, preserve_existing=True)
                return
            except FileExistsError:
                if attempt == 49:
                    raise
                time.sleep(0.1)

    def snapshot(self, db, status):
        objects = [dict(r) for r in db.execute("SELECT * FROM object ORDER BY id")]
        for row in objects:
            row["spec"] = json.loads(row["spec"])
        report = {"schema_version": SCHEMA, "run_id": self.plan["run_id"], "at": now(),
                  "status": status, "pid": os.getpid(), "plan_sha256": digest(self.plan),
                  "objects": objects, "requests": db.execute("SELECT COUNT(*) FROM attempt WHERE http IS NOT NULL").fetchone()[0],
                  "transferred_bytes": db.execute("SELECT COALESCE(SUM(bytes),0) FROM attempt").fetchone()[0],
                  "verified_objects": sum(r["state"] == "downloaded_verified" for r in objects),
                  "verified_bytes": sum(r["bytes"] or 0 for r in objects if r["state"] == "downloaded_verified"),
                  "cost": 0, "teacher_calls": 0}
        atomic_json(self.directory / "_status.json", report)
        return report

    def run(self):
        with lease(self.directory / "_worker.lock"):
            db = self.connect()
            opener = urllib.request.build_opener(Redirect(self.plan["allowed_hosts"]),
                                                urllib.request.HTTPCookieProcessor(CookieJar()))
            live_budget = self.plan.get("dashboard_snapshot")
            transferred = 0 if live_budget else db.execute('SELECT COALESCE(SUM(bytes),0) FROM attempt').fetchone()[0]
            requests = 0 if live_budget else db.execute('SELECT COUNT(*) FROM attempt WHERE http IS NOT NULL').fetchone()[0]
            status = "partial_ready"
            wait_ticks = 0
            try:
                while requests < self.plan["max_requests"]:
                    row = db.execute("""SELECT o.* FROM object o JOIN source s ON s.id=o.source_id
                      WHERE o.state IN ('queued','retry_wait') AND o.next_retry<=?
                      AND s.blocked=0 AND s.next_retry<=? AND o.attempts<? ORDER BY o.rowid LIMIT 1""",
                      (time.time(), time.time(), self.plan["max_attempts"])).fetchone()
                    if row is None:
                        # A worker may have no immediately ready object because a transient
                        # transport error (TLS handshake timeout, connection reset) put it in
                        # a short retry_wait. Wait for that deadline instead of ending the run,
                        # so one UI download can self-heal. Long server backoffs (429/503 with
                        # Retry-After) are deliberately left for a later run.
                        if requests >= self.plan["max_requests"]:
                            break
                        transient = ("timed out", "handshake", "connection reset",
                                     "connection refused", "temporary failure", "remote disconnected")
                        wait_row = db.execute("""SELECT MIN(o.next_retry) AS next_at FROM object o
                          JOIN source s ON s.id=o.source_id
                          WHERE o.state='retry_wait' AND o.next_retry>?
                          AND o.attempts<? AND s.blocked=0 AND s.next_retry<=?
                          AND (""" + " OR ".join("LOWER(COALESCE(o.error,'')) LIKE ?" for _ in transient) + ")",
                          (time.time(), self.plan["max_attempts"], time.time(),
                           *[f"%{token}%" for token in transient])).fetchone()
                        wait_at = wait_row["next_at"] if wait_row else None
                        if wait_at is None or wait_at - time.time() > self.plan.get("retry_wait_ceiling_seconds", 180):
                            break
                        if wait_ticks >= self.plan.get("retry_wait_ticks", 4):
                            break
                        wait_ticks += 1
                        time.sleep(max(0.0, min(wait_at - time.time(), 30.0)))
                        continue
                    if transferred >= self.plan["max_transfer_bytes"]:
                        status = "blocked_by_resource"
                        break
                    spec = json.loads(row["spec"])
                    db.execute("UPDATE object SET state='downloading',attempts=attempts+1 WHERE id=?", (row["id"],))
                    cur = db.execute("INSERT INTO attempt(object_id,started_at) VALUES(?,?)", (row["id"], now()))
                    db.commit()
                    self.snapshot(db, "acquiring")
                    http, count, error = None, 0, None
                    self.metrics = {"bytes": 0, "http": None}
                    try:
                        if spec.get("allowed_hosts"):
                            opener = urllib.request.build_opener(Redirect(spec["allowed_hosts"]),
                                                                urllib.request.HTTPCookieProcessor(CookieJar()))
                        lock_key = hashlib.sha256(spec["path"].encode()).hexdigest()
                        with lease(self.root / f"data/interim/acquisition-target-locks/_{lock_key}.lock", wait=True):
                            result = self.download(spec, opener, self.plan["max_transfer_bytes"] - transferred)
                        http, count = result["http"], result["transferred"]
                        db.execute("UPDATE object SET state='downloaded_verified',bytes=?,sha256=?,error=NULL WHERE id=?",
                                   (result["bytes"], result["sha256"], row["id"]))
                    except urllib.error.HTTPError as exc:
                        http, error = exc.code, f"HTTP {exc.code}"
                        if exc.code in (401, 403):
                            db.execute("UPDATE source SET blocked=1 WHERE id=?", (row["source_id"],))
                            state, next_at = "blocked_access", 0
                        elif exc.code in (429, 503):
                            state = "retry_wait"
                            next_at = retry_after(exc.headers.get("Retry-After"))
                            db.execute("UPDATE source SET next_retry=? WHERE id=?", (next_at, row["source_id"]))
                        else:
                            state, next_at = "failed", 0
                        db.execute("UPDATE object SET state=?,next_retry=?,error=? WHERE id=?", (state, next_at, error, row["id"]))
                    except (OSError, ValueError, EOFError, ET.ParseError, HTTPException) as exc:
                        error = type(exc).__name__ + ": " + str(exc)[:180]
                        state = "blocked_by_resource" if isinstance(exc, ResourceLimit) else "retry_wait"
                        if row["attempts"] + 1 >= self.plan["max_attempts"]:
                            state = "failed"
                        db.execute("UPDATE object SET state=?,next_retry=?,error=? WHERE id=?",
                                   (state, time.time() + 60 * (row["attempts"] + 1), error, row["id"]))
                    count = self.metrics['bytes']
                    http = http if http is not None else self.metrics['http']
                    transferred += count
                    requests += int(http is not None)
                    db.execute("UPDATE attempt SET finished_at=?,http=?,bytes=?,error=? WHERE id=?", (now(), http, count, error, cur.lastrowid))
                    db.commit()
                    self.snapshot(db, "acquiring")
                    print(json.dumps({"object": row["id"], "http": http, "transferred": count, "error": error}), flush=True)
                    time.sleep(self.plan["min_interval_seconds"])
                pending = db.execute("SELECT COUNT(*) FROM object WHERE state!='downloaded_verified'").fetchone()[0]
                if not pending:
                    status = "snapshot_complete"
                self.publish_extensions(db)
                return self.snapshot(db, status)
            finally:
                db.close()
