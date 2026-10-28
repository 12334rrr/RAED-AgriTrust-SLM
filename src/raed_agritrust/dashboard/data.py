"""Small audited summaries and a separate, disposable record browsing index.

The completed state database is always opened immutable and read-only. No
payload is decompressed during indexing; only six scalar columns are copied.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import zlib

RUN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}\Z")
HEX_RE = re.compile(r"[0-9a-f]{4,64}\Z")
MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_RAW_REGISTRY_BYTES = 128 * 1024 * 1024
MAX_RECORD_BYTES = 2 * 1024 * 1024


class DashboardError(ValueError):
    """An explanation safe to show in the local browser."""


def load_json(path: Path, *, max_bytes: int = MAX_JSON_BYTES) -> dict:
    if path.stat().st_size > max_bytes:
        raise DashboardError("汇总文件超过允许大小，请检查运行清单。")
    with path.open('rb') as handle:
        body = handle.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise DashboardError("汇总文件超过允许大小，请检查运行清单。")
    return json.loads(body.decode('utf-8-sig'))


def readonly(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA cache_size=-8192")
    connection.execute("PRAGMA busy_timeout=2000")
    deadline = time.monotonic() + 8
    connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
    return connection


def unpack(payload: bytes, maximum: int = MAX_RECORD_BYTES) -> dict:
    inflater = zlib.decompressobj()
    value = inflater.decompress(payload, maximum + 1)
    if len(value) > maximum or not inflater.eof:
        raise DashboardError("该记录超过详情大小上限，请使用原始数据审核工具查看。")
    return json.loads(value)


def clip_tree(value, limit: int = 20000):
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + "\n[… 本字段已截断 …]"
    if isinstance(value, dict):
        return {key: clip_tree(item, limit) for key, item in value.items()}
    if isinstance(value, list):
        return [clip_tree(item, limit) for item in value[:100]]
    return value


def quantile(values: list[int], probability: float) -> float:
    position = (len(values) - 1) * probability
    lower = int(position)
    return values[lower] + (values[min(lower + 1, len(values) - 1)] - values[lower]) * (position - lower)


class Snapshot:
    def _load_raw_extensions(self) -> dict:
        """只追加的原始数据扩展清单（CLAUDE.md：新下载数据处理后须前端可浏览）。

        文件：data/manifests/dashboard-raw-extensions.json。
        约束：路径必须位于 data/raw 下；adapter 白名单；bytes/mtime 必须与登记时一致
        （变更即拒绝，防止把改动后的文件当作冻结原文）；不修改统一库既有清单。
        """
        ext_path = self.root / "data/manifests/dashboard-raw-extensions.json"
        accepted, skipped = [], []
        if not ext_path.is_file():
            return {"accepted": accepted, "skipped": skipped, "path": None}
        # The append-only registry covers every raw acquisition, unlike a
        # single run's summary. Keep its separate bounded read budget.
        data = load_json(ext_path, max_bytes=MAX_RAW_REGISTRY_BYTES)
        allowed_adapters = {"json_array", "jsonl", "mxode", "agris", "html", "file_asset"}
        raw_root = (self.root / "data/raw").resolve()
        for entry in data.get("files", []):
            path = (self.root / entry.get("path", "")).resolve()
            if not path.is_relative_to(raw_root):
                skipped.append({"path": entry.get("path"), "reason": "path_outside_data_raw"})
                continue
            if entry.get("adapter") not in allowed_adapters:
                skipped.append({"path": entry.get("path"), "reason": "adapter_not_allowed"})
                continue
            if not path.is_file():
                skipped.append({"path": entry.get("path"), "reason": "file_missing"})
                continue
            stat = path.stat()
            if stat.st_size != entry.get("bytes") or stat.st_mtime_ns != entry.get("mtime_ns"):
                skipped.append({"path": entry.get("path"), "reason": "frozen_check_failed"})
                continue
            accepted.append({"entry": entry})
        return {"accepted": accepted, "skipped": skipped, "path": str(ext_path)}

    def raw_extensions_payload(self) -> dict:
        return {"schema": "dashboard-raw-extensions-v1",
                "accepted": [e["entry"]["path"] for e in self.raw_extensions["accepted"]],
                "skipped": self.raw_extensions["skipped"]}

    def refresh_raw_extensions(self):
        """Read newly registered assets without rebuilding the frozen corpus."""
        from .raw import RawReader
        base = load_json(self.interim / 'input_manifest.json')
        extensions = self._load_raw_extensions()
        seen = {e['path'] for e in base.get('files',[]) if e.get('role')=='primary'}
        manifest = {**base,'files':base.get('files',[])+[e['entry'] for e in extensions['accepted']
                                                     if e['entry']['path'] not in seen]}
        reader = RawReader(self.root,manifest)
        self.raw_extensions,self.input_manifest,self.raw=extensions,manifest,reader


    def __init__(self, root: Path, run_id: str):
        if not RUN_RE.fullmatch(run_id):
            raise DashboardError("运行 ID 不合法。")
        self.root = root.resolve()
        self.run_id = run_id
        self.interim = self.root / "data/interim/full-unification" / run_id
        self.quarantine = self.root / "data/quarantine/full-unification" / run_id
        self.processed = self.root / "data/processed/full-unification" / run_id
        if not (self.processed / "COMPLETED").is_file():
            raise DashboardError("该运行没有完成标记，不能当作稳定数据快照。")
        self.manifest_path = self.processed / "dataset_manifest.json"
        self.manifest = load_json(self.manifest_path)
        self.run = load_json(self.processed / "run_manifest.json")
        self.summary = load_json(self.root / "docs/research/full-unification" / run_id / "reviewed-summary.json")
        self.input_manifest = load_json(self.interim / "input_manifest.json")
        self.raw_extensions = self._load_raw_extensions()
        # A new baseline already contains files registered during download.
        # Preserve its frozen source metadata and count each physical file once.
        primary_paths = {e["path"] for e in self.input_manifest.get("files", [])
                         if e.get("role") == "primary"}
        registration_labels = {e["entry"]["path"]: e["entry"].get("dataset")
                               for e in self.raw_extensions["accepted"]}
        self.input_manifest = {**self.input_manifest,
                               "files": [{**entry, **({"registration_dataset": registration_labels[entry["path"]]}
                                                     if entry["path"] in registration_labels else {})}
                                         for entry in self.input_manifest.get("files", [])]
                                        + [e["entry"] for e in self.raw_extensions["accepted"]
                                           if e["entry"]["path"] not in primary_paths]}
        from .raw import RawReader
        self.raw = RawReader(self.root, self.input_manifest)
        self.audit = {}
        for path in sorted((self.root / "docs/research").glob("*-full-unification-completion-audit.json"), reverse=True):
            candidate = load_json(path)
            if candidate.get("run_id") == run_id:
                self.audit = candidate
                break
        self.database = self.quarantine / "state.sqlite"
        self.files = []
        for key, entry in self.manifest["files"].items():
            path = (self.root / entry["path"]).resolve()
            if not path.is_relative_to(self.root):
                raise DashboardError("清单中的数据路径不在项目目录内。")
            present = path.is_file()
            self.files.append({"key": key, **entry, "name": path.name,
                               "exists": present, "actual_bytes": path.stat().st_size if present else None})
        self.manifest_sha = hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()
        stat = self.database.stat()
        self.binding = {"manifest_sha256": self.manifest_sha, "state_bytes": stat.st_size,
                        "state_mtime_ns": stat.st_mtime_ns, "schema": "dashboard-catalog-v1"}
        digest = hashlib.sha256(json.dumps(self.binding, sort_keys=True).encode()).hexdigest()[:16]
        self.index_dir = self.root / "outputs/data-dashboard" / run_id
        self.index_path = self.index_dir / f"catalog-{digest}.sqlite"
        self._lock = threading.Lock()
        self._index_state = {"status": "not_started", "rows": 0, "total": self.summary["counts"]["canonical_unique_records"]}
        self._aggregate = []
        self._summary_payload = None

    def start_index(self):
        with self._lock:
            if self._index_state["status"] != "not_started":
                return
            if self.index_path.exists():
                try:
                    with closing(readonly(self.index_path)) as conn:
                        metadata = json.loads(conn.execute("SELECT value FROM meta WHERE key='binding'").fetchone()[0])
                        if metadata != self.binding:
                            raise DashboardError("浏览索引绑定不匹配。")
                        self._aggregate = [dict(zip(("source", "state", "risk", "benchmark", "count"), row))
                                           for row in conn.execute("SELECT source,state,risk,benchmark,n FROM aggregates")]
                        if sum(item["count"] for item in self._aggregate) != self._index_state["total"]:
                            raise DashboardError("缓存统计与快照不一致。")
                    self._index_state.update(status="ready", rows=self._index_state["total"], reused=True)
                    return
                except (sqlite3.Error, ValueError, TypeError):
                    self._index_state.update(status="failed", error="已有浏览索引损坏，请更换本地缓存目录后重建。")
                    return
            self._index_state["status"] = "building"
        threading.Thread(target=self._build_index, name="dashboard-index", daemon=True).start()

    def _build_index(self):
        temporary = self.index_path.with_suffix(f".building-{os.getpid()}.sqlite")
        started = time.monotonic()
        try:
            self.index_dir.mkdir(parents=True, exist_ok=True)
            if temporary.exists():
                raise DashboardError("索引临时文件已存在，未覆盖。")
            # Do not inherit the eight-second request budget for the one-time scan.
            with closing(sqlite3.connect(self.database.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as origin:
                origin.execute("PRAGMA query_only=ON")
                origin.execute("PRAGMA cache_size=-8192")
                with closing(sqlite3.connect(temporary)) as target:
                    target.execute("PRAGMA journal_mode=OFF")
                    target.execute("PRAGMA synchronous=OFF")
                    target.execute("PRAGMA cache_size=-16384")
                    target.executescript("""
                        CREATE TABLE catalog(row_no INTEGER PRIMARY KEY,rid TEXT NOT NULL,
                            source TEXT NOT NULL,state TEXT NOT NULL,risk INTEGER NOT NULL,benchmark INTEGER NOT NULL);
                        CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                        CREATE TABLE aggregates(source TEXT,state TEXT,risk INTEGER,benchmark INTEGER,n INTEGER);
                    """)
                    totals = Counter()
                    cursor = origin.execute("SELECT rowid,rid,source,state,risk,benchmark FROM records ORDER BY rowid")
                    count = 0
                    while batch := cursor.fetchmany(10000):
                        target.executemany("INSERT INTO catalog VALUES(?,?,?,?,?,?)", batch)
                        totals.update((row[2], row[3], row[4], row[5]) for row in batch)
                        count += len(batch)
                        if count % 100000 == 0:
                            target.commit()
                        with self._lock:
                            self._index_state.update(rows=count, elapsed_seconds=round(time.monotonic() - started, 2), phase="copy_metadata")
                    if count != self._index_state["total"]:
                        raise DashboardError("记录数与审计不一致，浏览索引未启用。")
                    target.commit()
                    with self._lock:
                        self._index_state["phase"] = "create_indexes"
                    target.executescript("""
                        CREATE UNIQUE INDEX catalog_rid ON catalog(rid);
                        CREATE INDEX catalog_source_rows ON catalog(source,row_no);
                        CREATE INDEX catalog_state_rows ON catalog(state,row_no);
                        CREATE INDEX catalog_source_state_rows ON catalog(source,state,row_no);
                        CREATE INDEX catalog_risk_rows ON catalog(risk,row_no);
                        CREATE INDEX catalog_benchmark_rows ON catalog(benchmark,row_no);
                    """)
                    target.executemany("INSERT INTO aggregates VALUES(?,?,?,?,?)", [(*key, n) for key, n in totals.items()])
                    target.execute("INSERT INTO meta VALUES('binding',?)", (json.dumps(self.binding, sort_keys=True),))
                    target.commit()
            temporary.replace(self.index_path)
            with self._lock:
                self._aggregate = [dict(zip(("source", "state", "risk", "benchmark", "count"), (*key, n))) for key, n in totals.items()]
                self._index_state.update(status="ready", phase="complete", elapsed_seconds=round(time.monotonic() - started, 2),
                                         bytes=self.index_path.stat().st_size, reused=False)
        except Exception as error:
            with self._lock:
                self._index_state.update(status="failed", error=str(error) if isinstance(error, DashboardError) else "浏览索引建立失败；汇总图表仍可使用。")

    def index_status(self) -> dict:
        with self._lock:
            return dict(self._index_state)

    def input_statistics(self):
        manifest = self.input_manifest
        grouped = defaultdict(list)
        adapters, extensions = Counter(), Counter()
        source_extensions = defaultdict(Counter)
        largest = []
        for entry in manifest["files"]:
            if entry.get("role") != "primary":
                continue
            size = entry["bytes"]
            source = entry.get("dataset", "unknown")
            grouped[source].append(size)
            adapters[entry.get("adapter", "unknown")] += 1
            extension = Path(entry["path"]).suffix.lower() or "无扩展名"
            extensions[extension] += 1
            source_extensions[source][extension] += 1
            largest.append({"path": entry["path"], "bytes": size, "source": entry.get("dataset", "unknown"),
                            "rows": entry.get("parsed_records")})
        boxes = []
        histogram = Counter()
        bounds = [0, 1024, 4096, 16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456, 1073741824, float("inf")]
        for source, values in grouped.items():
            values.sort()
            boxes.append({"source": source, "files": len(values), "bytes": sum(values),
                          "five_numbers": [values[0], quantile(values, .25), quantile(values, .5), quantile(values, .75), values[-1]]})
            for size in values:
                for index in range(len(bounds) - 1):
                    if bounds[index] <= size < bounds[index + 1]:
                        histogram[index] += 1
                        break
        return {"roles": manifest["asset_roles"], "adapters": dict(adapters), "extensions": dict(extensions),
                "source_extensions": {source: dict(values) for source, values in source_extensions.items()},
                "sources": boxes, "size_histogram": [histogram[i] for i in range(len(bounds) - 1)],
                "largest_files": sorted(largest, key=lambda item: item["bytes"], reverse=True)[:25],
                "physical_files": len(largest), "physical_bytes": sum(item["bytes"] for item in largest)}

    def resource_series(self):
        points = []
        for path in sorted(self.interim.glob("resource-observer-*.jsonl")):
            if path.stat().st_size > MAX_JSON_BYTES:
                continue
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    record = json.loads(line)
                    if "at" not in record:
                        continue
                    storage = record.get("storage", {})
                    points.append({"at": record["at"], "pid": record.get("observed_pid"),
                                   "memory": record.get("memory", {}).get("working_set_bytes"),
                                   "input_cursor": record.get("committed_input_cursor"),
                                   "storage": {key: item.get("logical_file_bytes", 0) for key, item in storage.items()},
                                   "disk_free": record.get("workspace_disk_free_bytes")})
        points.sort(key=lambda item: datetime.fromisoformat(item["at"]).timestamp())
        return points

    def overview(self):
        if self._summary_payload is None:
            self._summary_payload = {"run_id": self.run_id, "root": str(self.root), "summary": self.summary,
                                     "audit": self.audit, "run": self.run, "files": self.files,
                                     "input": self.input_statistics(), "resource_series": self.resource_series(),
                                     "snapshot": {"manifest_sha256": self.manifest_sha,
                                                  "audited_hash_matches": self.manifest_sha == self.audit.get("dataset_manifest_sha256"),
                                                  "completed": True, "state_bytes": self.binding["state_bytes"],
                                                  "export_sizes_match": all(item["exists"] and item["bytes"] == item["actual_bytes"] for item in self.files)},
                                     "statistics_scope": "completed_audited_snapshot_not_live_full_file_rehash"}
        return self._summary_payload

    def records_page(self, *, source="", state="", risk="", benchmark="", prefix="", after=0, limit=20, include_json=False):
        if self.index_status()["status"] != "ready":
            return {"ready": False, "index": self.index_status(), "items": [], "next_cursor": None, "total": None}
        if source and source not in self.summary["per_source"]:
            raise DashboardError("未知来源。")
        allowed_states = {item["state"] for item in self._aggregate}
        if state and state not in allowed_states:
            raise DashboardError("未知记录状态。")
        if risk not in ("", "0", "1") or benchmark not in ("", "0", "1"):
            raise DashboardError("筛选值不合法。")
        if prefix and not HEX_RE.fullmatch(prefix):
            raise DashboardError("记录 ID 前缀需为 4–64 位小写十六进制。")
        if not 1 <= limit <= (20 if include_json else 50) or after < 0:
            raise DashboardError("分页参数超出允许范围。")
        clauses, params = ["row_no > ?"], [after]
        for column, value in (("source", source), ("state", state), ("risk", risk), ("benchmark", benchmark)):
            if value != "":
                clauses.append(f"{column}=?")
                params.append(int(value) if column in ("risk", "benchmark") else value)
        if prefix:
            clauses.extend(["rid >= ?", "rid < ?"])
            params.extend([prefix, prefix + "g"])
        with closing(readonly(self.index_path)) as catalog:
            rows = catalog.execute("SELECT row_no,rid,source,state,risk,benchmark FROM catalog WHERE " +
                                   " AND ".join(clauses) + " ORDER BY row_no LIMIT ?", [*params, limit + 1]).fetchall()
        total = None if prefix else sum(item["count"] for item in self._aggregate
                                        if (not source or item["source"] == source) and (not state or item["state"] == state)
                                        and (risk == "" or item["risk"] == int(risk))
                                        and (benchmark == "" or item["benchmark"] == int(benchmark)))
        items = []
        with closing(readonly(self.database)) as origin:
            for row_no, rid, row_source, row_state, row_risk, row_benchmark in rows[:limit]:
                row = origin.execute("SELECT payload FROM records WHERE rid=?", (rid,)).fetchone()
                try:
                    record = unpack(row[0])
                    content = record.get("content", {})
                    snippet = content.get("question") or content.get("title") or content.get("text") or "（无正文）"
                    items.append({"row_no": row_no, "rid": rid, "source": row_source, "state": row_state,
                                  "risk": bool(row_risk), "benchmark": bool(row_benchmark),
                                  "language": record.get("metadata", {}).get("language", "unknown"),
                                  "split": record.get("split"), "type": record.get("record_type"), "snippet": str(snippet)[:180]})
                    if include_json:
                        items[-1]["record"] = clip_tree(record, 4000)
                except DashboardError:
                    items.append({"row_no": row_no, "rid": rid, "source": row_source, "state": row_state,
                                  "risk": bool(row_risk), "benchmark": bool(row_benchmark), "snippet": "记录过大，未载入预览。"})
        return {"ready": True, "items": items, "total": total,
                "next_cursor": rows[limit - 1][0] if len(rows) > limit else None, "index": self.index_status()}

    def record_detail(self, rid: str, full: bool = False):
        if not re.fullmatch(r"[0-9a-f]{64}", rid):
            raise DashboardError("记录 ID 不合法。")
        with closing(readonly(self.database)) as origin:
            row = origin.execute("SELECT payload FROM records WHERE rid=?", (rid,)).fetchone()
        if row is None:
            raise DashboardError("没有找到该记录。")
        record = unpack(row[0], 64*1024*1024 if full else MAX_RECORD_BYTES)
        return {"record": record if full else clip_tree(record), "origin": self.raw.origin(record.get("upstream_locator", {})), "field_character_limit": None if full else 20000,"full_record":full,
                "notice": "原始内容只作为待审核材料展示；网页或 HTML 字符串不会执行。"}

    def samples(self, source=""):
        choices = [source] if source else [name for name in ("Mxode", "CROP", "AGRIS-ODS") if name in self.summary["per_source"]]
        items = []
        for name in choices:
            result = self.records_page(source=name, state="content_candidate" if self.summary["per_source"].get(name, {}).get("content_candidate") else "", limit=1, include_json=True)
            items.extend(result["items"])
        return {"items": items, "scope": "fixed_first_record_per_source_not_statistical_sample", "index": self.index_status()}

    def output_preview(self, key: str, cursor: int = 0, limit: int = 10):
        entries = {entry["key"]: entry for entry in self.files}
        if key not in entries or entries[key]["name"].endswith(".sqlite"):
            raise DashboardError("该文件不支持文本分页预览。")
        if not 0 <= cursor <= entries[key]["bytes"] or not 1 <= limit <= 20:
            raise DashboardError("预览参数超出允许范围。")
        path = self.root / entries[key]["path"]
        items, consumed = [], 0
        with path.open("rb") as handle:
            # A supplied cursor may be mid-line: do not parse the partial row.
            if cursor:
                handle.seek(cursor - 1)
                if handle.read(1) != b"\n":
                    skipped = handle.readline(MAX_RECORD_BYTES + 1)
                    if skipped and not skipped.endswith(b"\n"):
                        return {"items": [{"preview_notice": "超大行的剩余部分尚未跳过，请继续下一页。"}],
                                "cursor": cursor, "next_cursor": handle.tell() if handle.tell() < entries[key]["bytes"] else None,
                                "file": entries[key], "scope": "bounded_output_preview_not_full_file_loading"}
                else:
                    handle.seek(cursor)
            while len(items) < limit and consumed < 4 * MAX_RECORD_BYTES:
                line = handle.readline(MAX_RECORD_BYTES + 1)
                if not line:
                    break
                consumed += len(line)
                if len(line) > MAX_RECORD_BYTES or not line.endswith(b"\n"):
                    # The export is UTF-8 JSONL; oversize rows are skipped in bounded chunks.
                    items.append({"preview_notice": "该行超过预览上限；继续分页会跳过余下字段。"})
                    break
                items.append(clip_tree(json.loads(line), 1600))
            next_cursor = handle.tell() if handle.tell() < entries[key]["bytes"] else None
        return {"items": items, "cursor": cursor, "next_cursor": next_cursor,
                "file": entries[key], "scope": "bounded_output_preview_not_full_file_loading"}
