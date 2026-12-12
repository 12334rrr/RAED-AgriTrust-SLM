"""Raw-only loopback viewer: browse data/raw without derived artifacts."""
from __future__ import annotations

from http.server import ThreadingHTTPServer
from collections import Counter
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import hashlib
import html
from itertools import islice
import json
import os
import subprocess
from pathlib import Path
import stat
from threading import RLock
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree

from .data import DashboardError, RUN_RE, Snapshot
from .server import handler_for as research_handler_for, historical_charts
from .pipeline_download import (PipelineDownloadError, PipelineDownloadManager, catalog,
                                coverage, restore_summary)
from .registration import raw_path, runtime_receipts
from .raw_display import (DISPLAY_MANIFEST, DISPLAY_SCHEMA, MAX_METADATA_BYTES, excluded_name, file_type,
                          historical_entries, image_dimensions, pmc_fields, scope_label, source_family)

_TEXT_SUFFIXES = {
    ".txt", ".json", ".jsonl", ".ndjson", ".html", ".htm", ".shtml", ".xml",
    ".csv", ".tsv", ".md", ".log", ".yaml", ".yml", ".ini", ".cfg", ".py",
    ".js", ".css", ".jsp", ".php", ".rdf", ".owl", ".n3", ".ttl",
}
_PAGE = 50
_MAX_PAGE = 200
_PREVIEW_BYTES = 64 * 1024
_MAX_PREVIEW_FILE = 4 * 1024 * 1024
_MAX_PREVIEW_ARCHIVE = 64 * 1024 * 1024


def _json_bytes(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


class RawIndex:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.raw = self.root / "data" / "raw"
        # A fresh clone has no data/ at all. Create only the empty raw directory so
        # the viewer can start and demonstrate the acquisition/download workflow.
        self.raw.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._historical = {}
        self._history_pending = True
        self._pmc_pins = None
        self._benchmark_previews = None
        self._metadata_checks = {}
        self.refresh()

    def _load_pmc_pins(self):
        from ..raw_recovery import pmc_objects

        try:
            _, objects = pmc_objects(self.root, check_local_paths=False)
        except (OSError, ValueError, KeyError):
            return {}
        return {obj["path"]: {"sha256": obj["expected_sha256"], "bytes": obj["expected_bytes"],
                              "source_id": obj["source_id"], "upstream": obj["url"], "dataset": obj["dataset"],
                              "version": obj["dashboard_version"], "licence": obj.get("license_name"),
                              "credit": "PubMed Central · 署名见原件",
                              "mode": "pmc-bibliography" if obj["format"] == "json" else "jats-original"}
                for obj in objects}

    def _pmc_permit(self, path, info, pin):
        if info.st_size != pin["bytes"]:
            return None
        if pin["mode"] == "jats-original":
            return pin
        stamp = (info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        previous, fields = self._metadata_checks.get(path, (None, None))
        if previous != stamp:
            fields = None
            try:
                with path.open("rb") as handle:
                    body = handle.read(MAX_METADATA_BYTES + 1)
                if hashlib.sha256(body).hexdigest() == pin["sha256"]:
                    fields = pmc_fields(body, path, include_title=True)
            except (OSError, ValueError):
                pass
            self._metadata_checks[path] = (stamp, fields)
        return {**pin, "licence": fields["license_code"], "title": fields.get("title")} if fields else None

    def _load_benchmark_previews(self):
        from ..raw_recovery import benchmark_archives

        try:
            bundles = benchmark_archives(self.root)["bundles"]
        except (OSError, ValueError, KeyError):
            return {}
        return {obj["path"]: {"sha256": obj["expected_sha256"], "bytes": obj["expected_bytes"],
                              "source_id": obj["source_id"], "upstream": obj["dashboard_png"],
                              "mode": "png", "licence": "CC BY-NC 4.0 · 评测图表",
                              "licence_url": "https://creativecommons.org/licenses/by-nc/4.0/",
                              "credit": "Renqi Chen 等 · The_Crop · 原图"}
                for bundle in bundles for obj in bundle["members"] if obj.get("dashboard_png")}

    def refresh(self):
        with self._lock:
            if self._pmc_pins is None and (self.raw / "external" / "pmc").is_dir():
                self._pmc_pins = self._load_pmc_pins()
            if self._benchmark_previews is None and any(self.raw.iterdir()):
                self._benchmark_previews = self._load_benchmark_previews()
            pmc_pins = self._pmc_pins or {}
            approved = self._load_display()
            sources = catalog(self.root)["items"]
            reviewed = {path: pin for source in sources for path, pin in source["reviewed_previews"].items()}
            reviewed.update(self._benchmark_previews or {})
            demos = {source["id"]: obj["path"].removeprefix("data/raw/") for source in sources
                     for obj in source["objects"] if obj["id"] == source["demo"]}
            if self._history_pending and any(self.raw.iterdir()):
                try:
                    self._historical = historical_entries(self.root, preview_paths=approved.keys() | reviewed.keys())
                except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                    pass
                self._history_pending = False
            planned = {obj["path"]: (source["family"], source["run_id"], obj)
                       for source in sources for obj in source["objects"]}
            receipts = {}
            for path in runtime_receipts(self.root).glob("*/*.json"):
                try:
                    entry = json.loads(path.read_text())
                    receipts[entry["path"], entry["mtime_ns"], entry["bytes"]] = entry
                except (OSError, ValueError, KeyError):
                    continue
            files, entries, formats, types, groups = [], {}, Counter(), Counter(), {}
            type_bytes, image_formats = Counter(), Counter()
            for folder, _dirs, names in os.walk(self.raw):
                for name in names:
                    if excluded_name(name):
                        continue
                    path = Path(folder) / name
                    try:
                        info = path.lstat()
                        if not stat.S_ISREG(info.st_mode):
                            continue
                    except OSError:
                        continue
                    rel = path.relative_to(self.root).as_posix()
                    historical = self._historical.get(rel, {})
                    receipt = receipts.get((rel, info.st_mtime_ns, info.st_size))
                    old_pin = historical.get("sha256")
                    if receipt and old_pin and receipt["sha256"] != old_pin:
                        receipt = None
                    frozen = historical.get("mtime_ns") == info.st_mtime_ns and historical.get("bytes") == info.st_size
                    entry = receipt or historical
                    relative = path.relative_to(self.raw)
                    family, version, spec = planned.get(rel, (source_family(relative), None, {}))
                    pmc_pin = pmc_pins.get(rel, {})
                    display_pin = reviewed.get(rel)
                    source_id = (entry.get("source_id") or pmc_pin.get("source_id") or spec.get("source_id")
                                 or (display_pin or {}).get("source_id") or family)
                    review = approved.get(rel, {})
                    pinned_preview = (frozen and old_pin and review.get("sha256") == old_pin
                                      and review.get("bytes") == info.st_size
                                      and review.get("mtime_ns") == info.st_mtime_ns
                                      and historical.get("source_id") == "pmc-oa-s3-metadata"
                                      and review.get("kind") == "pmc-fields")
                    permit = review if pinned_preview else receipt if receipt and receipt.get("display") else None
                    pending = False
                    if display_pin:
                        permit = None
                        if (info.st_size == display_pin["bytes"]
                                and entry.get("sha256") in {None, display_pin["sha256"]}):
                            permit = {**display_pin, "mtime_ns": info.st_mtime_ns}
                            pending = not ((receipt or frozen) and entry.get("sha256") == display_pin["sha256"])
                    elif pmc_pin and entry.get("sha256") in {None, pmc_pin["sha256"]}:
                        candidate = self._pmc_permit(path, info, pmc_pin)
                        if candidate:
                            permit = {**candidate, "mtime_ns": info.st_mtime_ns}
                            pending = not ((receipt or frozen) and entry.get("sha256") == candidate["sha256"])
                    if permit and permit is receipt and source_id == "pmc-oa-s3-metadata":
                        try:
                            with path.open("rb") as handle:
                                body = handle.read(MAX_METADATA_BYTES + 1)
                            pmc_fields(body, path)
                        except (OSError, ValueError):
                            permit = None
                        else:
                            permit = {**receipt, "kind": "pmc-fields"}
                    dataset = entry.get("dataset") or pmc_pin.get("dataset") or spec.get("dataset", "")
                    kind = file_type(path)
                    item = {"path": relative.as_posix(), "bytes": info.st_size,
                            "mtime_ns": info.st_mtime_ns, "source_id": source_id, "family": family,
                            "version": entry.get("version") or pmc_pin.get("version") or version,
                            "upstream": entry.get("upstream") or pmc_pin.get("upstream") or spec.get("upstream"),
                            "format": self._format(path), "type": kind, "previewable": permit is not None,
                            "preview_pending": pending,
                            "dataset": dataset, "scope": scope_label(family, dataset),
                            "sha256": receipt["sha256"] if receipt else old_pin if frozen else None,
                            "status": "verified" if receipt or pinned_preview else "historical" if frozen else "unverified"}
                    if permit and (display_pin or pmc_pin):
                        item.update({key: permit[key] for key in ("licence", "licence_url", "credit", "upstream", "title")
                                     if permit.get(key)})
                    elif receipt and receipt.get("licence"):
                        item["licence"] = receipt["licence"]
                    if receipt and receipt.get("rights"):
                        item["uses"] = receipt["rights"]
                    files.append(item)
                    if permit:
                        entries[item["path"]] = permit
                    group = groups.setdefault(family, {"name": family, "files": 0, "bytes": 0,
                                                       "verified": 0, "historical": 0, "unverified": 0, "previewable": 0,
                                                       "types": Counter(), "type_bytes": Counter(), "image_formats": Counter()})
                    group["files"] += 1
                    group["bytes"] += info.st_size
                    group[item["status"]] += 1
                    group["previewable"] += item["previewable"]
                    formats[item["format"]] += 1
                    types[kind] += 1
                    type_bytes[kind] += info.st_size
                    group["types"][kind] += 1
                    group["type_bytes"][kind] += info.st_size
                    if kind == "image":
                        image_formats[item["format"]] += 1
                        group["image_formats"][item["format"]] += 1
            self.scanned_at = datetime.now(timezone.utc).isoformat()
            self._preview = entries
            self.files = sorted(files, key=lambda entry: entry["path"])
            self.total_bytes = sum(item["bytes"] for item in files)
            self.groups = dict(sorted(groups.items(), key=lambda kv: kv[1]["bytes"], reverse=True))
            self.formats = formats.most_common()
            self.types = types.most_common()
            self.type_bytes = type_bytes.most_common()
            self.image_formats = image_formats.most_common()
            self.samples = {name: path for name, path in demos.items() if path in entries}
            self.by_path = {item["path"]: item for item in files}
            self.file_states = {f"data/raw/{item['path']}": item["status"] for item in files}

    def overview(self) -> dict:
        with self._lock:
            return {"schema": "raw-overview-v1", "files": len(self.files), "bytes": self.total_bytes,
                    "groups": self.groups, "scanned_at": self.scanned_at, "formats": self.formats, "types": self.types,
                    "type_bytes": self.type_bytes, "image_formats": self.image_formats, "samples": self.samples,
                    "previewable": len(self._preview), "status_counts": {
                        state: sum(group[state] for group in self.groups.values())
                        for state in ("verified", "historical", "unverified")
                    }}

    @staticmethod
    def _format(path: Path) -> str:
        if path.suffix.lower() in {".gz", ".bz2", ".xz"}:
            return "".join(path.suffixes[-2:]).lower()
        return path.suffix.lower() or "无扩展名"

    def _load_display(self):
        try:
            data = json.loads((self.root / DISPLAY_MANIFEST).read_text())
            if data.get("schema") == DISPLAY_SCHEMA and isinstance(data.get("entries"), dict):
                return data["entries"]
        except (OSError, ValueError):
            pass
        return {}

    def page(self, prefix: str, query: str, offset: int, limit: int, source: str = "", *, family: str = "", kind: str = "",
             preview_only: bool = False) -> dict:
        prefix = prefix.strip("/")
        needle = query.strip().lower()
        items = self.files
        if prefix == "__ROOT__":
            items = [item for item in items if "/" not in item["path"]]
        elif prefix:
            base = prefix.rstrip("/") + "/"
            items = [item for item in items if item["path"].startswith(base)]
        if source or family or kind or needle or preview_only:
            items = [item for item in items
                     if (not source or item["source_id"] == source)
                     and (not family or item["family"] == family)
                     and (not kind or item["type"] == kind)
                     and (not preview_only or item["previewable"])
                    and (not needle or any(needle in (item.get(key) or "").lower()
                                           for key in ("path", "title", "dataset", "source_id", "family", "upstream")))]
        total = len(items)
        selected = items[offset:offset + limit]
        return {"total": total, "offset": offset, "limit": limit, "items": selected}

    def detail(self, rel: str) -> dict:
        item = self.by_path.get(rel)
        if not item:
            raise FileNotFoundError("文件未列入当前本机目录。")
        info = raw_path(self.root, "data/raw/" + rel).stat()
        if (info.st_size, info.st_mtime_ns) != (item["bytes"], item["mtime_ns"]):
            raise ValueError("文件已更改，请刷新库存。")
        historical = self._historical.get("data/raw/" + rel, {})
        if (item["sha256"] and item["sha256"] == historical.get("sha256")):
            item = {**item, **{key: historical[key] for key in ("adapter", "parsed_records", "registered_at")
                               if key in historical}}
        permit = self._preview.get(rel, {})
        if reading := permit.get("reading"):
            related = [{**other, "available": self._preview.get(other["path"], {}).get("mode") == other["mode"]}
                       for other in reading.get("related", [])]
            item = {**item, "reading": {**reading, "related": related}, "uses": permit["uses"]}
        if item.get("scope") == "评测侧":
            item = {**item, "uses": {"index": "no", "train": "no"}}
        elif permit.get("uses"):
            item = {**item, "uses": permit["uses"]}
        elif "uses" not in item:
            item = {**item, "uses": {"index": "unknown", "train": "unknown"}}
        if item["type"] == "image":
            path = raw_path(self.root, "data/raw/" + rel)
            with path.open("rb") as stream:
                header = stream.read(128 * 1024)
                opened = os.fstat(stream.fileno())
            if (opened.st_size, opened.st_mtime_ns) != (item["bytes"], item["mtime_ns"]):
                raise ValueError("文件已更改，请刷新库存。")
            dimensions = image_dimensions(header)
            if dimensions:
                return {**item, "width": dimensions[0], "height": dimensions[1]}
        return item

    @contextmanager
    def _open_preview(self, rel: str):
        entry = self._preview.get(rel)
        if not entry:
            raise ValueError("此对象保留文件元数据；原文预览暂无授权。")
        path = raw_path(self.root, "data/raw/" + rel)
        suffix = path.suffix.lower()
        mode = entry.get("mode")
        allowed_binary = {"pdf": {".pdf"}, "png": {".png"}, "jpeg": {".jpg", ".jpeg"},
                          "zip-members": {".zip"}}
        if suffix not in _TEXT_SUFFIXES and suffix not in allowed_binary.get(mode, ()):
            raise ValueError("该文件保留元数据和原件位置。")
        maximum = _MAX_PREVIEW_ARCHIVE if mode == "zip-members" else _MAX_PREVIEW_FILE
        with path.open("rb") as handle:
            before = os.fstat(handle.fileno())
            if (entry["bytes"], entry["mtime_ns"]) != (before.st_size, before.st_mtime_ns):
                raise ValueError("原件与本机冻结登记不一致。")
            if before.st_size > maximum:
                raise ValueError("此文件超出预览大小限制。")
            if hashlib.file_digest(handle, "sha256").hexdigest() != entry["sha256"]:
                raise ValueError("原件内容已变化。")
            handle.seek(0)
            yield entry, handle
            after = os.fstat(handle.fileno())
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError("读取时原件已变化。")

    def pdf(self, rel: str) -> bytes:
        if self._preview.get(rel, {}).get("mode") != "pdf":
            raise ValueError("此对象没有已登记的 PDF 阅览权限。")
        with self._open_preview(rel) as (_, stream):
            body = stream.read(_MAX_PREVIEW_FILE + 1)
        if not body.startswith(b"%PDF-"):
            raise ValueError("已登记对象的 PDF 格式不符。")
        return body

    def image(self, rel: str) -> tuple[bytes, str]:
        mode = self._preview.get(rel, {}).get("mode")
        signatures = {"png": (b"\x89PNG\r\n\x1a\n", "image/png"),
                      "jpeg": (b"\xff\xd8", "image/jpeg")}
        if mode not in signatures:
            raise ValueError("此对象没有已登记的图片阅览权限。")
        signature, mime = signatures[mode]
        with self._open_preview(rel) as (_, stream):
            body = stream.read(_MAX_PREVIEW_FILE + 1)
        if not body.startswith(signature) or not image_dimensions(body):
            raise ValueError("已登记对象的图片格式不符。")
        return body, mime

    def png(self, rel: str) -> bytes:
        if self._preview.get(rel, {}).get("mode") != "png":
            raise ValueError("此对象没有已登记的 PNG 阅览权限。")
        body, _ = self.image(rel)
        return body

    def media(self, offset: int, limit: int) -> dict:
        result = self.page("", "", offset, limit, "", kind="image")
        assets = []
        for row in result["items"]:
            rel = row["path"]
            mode = self._preview.get(rel, {}).get("mode")
            try:
                item = self.detail(rel)
            except (ValueError, OSError):
                item, mode = row, None
            previewable = mode in {"png", "jpeg"}
            assets.append({
                "asset_id": rel, "path": rel, "family": row["family"],
                "bytes": row["bytes"], "sha256": row["sha256"],
                "mime": {".png": "image/png", ".jpg": "image/jpeg",
                         ".jpeg": "image/jpeg"}.get(row["format"]),
                "format": row["format"], "width": item.get("width"), "height": item.get("height"),
                "title": item.get("title"), "upstream": item.get("upstream"),
                "licence": item.get("licence"), "credit": item.get("credit"),
                "registered_at": item.get("registered_at"), "scope": item.get("scope"),
                "uses": item.get("uses", {}), "preview_mode": mode if previewable else "metadata",
                "previewable": previewable,
            })
        return {**result, "items": assets}

    def preview(self, rel: str, member: str = "") -> dict:
        mode = self._preview.get(rel, {}).get("mode")
        if mode in {"pdf", "png", "jpeg"}:
            return {"path": rel, "mode": mode}
        with self._open_preview(rel) as (entry, stream):
            if entry.get("mode") == "zip-members":
                return self._zip_preview(rel, stream, member)
            body = stream.read(_MAX_PREVIEW_FILE + 1)
        if entry.get("kind") == "pmc-fields":
            fields = pmc_fields(body, Path(rel))
            return {"path": rel, "bytes": len(body), "fields": fields, "truncated": False,
                    "text": json.dumps(fields, indent=2), "mode": "fields"}
        if entry.get("mode") == "pmc-bibliography":
            text = body.decode("utf-8")
            data = json.loads(text)
            if (f"{data.get('pmcid')}.{data.get('version')}.json" != Path(rel).name
                    or data.get("is_retracted") is not False or data.get("license_code") != entry["licence"]):
                raise ValueError("PMC 题录的标识、许可或撤稿状态不符。")
            fields = {key: data[key] for key in ("title", "citation", "pmcid", "pmid", "doi", "version", "license_code")
                      if key in data}
            return {"path": rel, "bytes": len(body), "mode": "bibliography", "fields": fields, "text": text}
        if entry.get("mode") == "jats-original":
            return {"path": rel, "bytes": len(body), "mode": "xml", "text": body.decode("utf-8"),
                    **self._article_excerpt(body)}
        truncated = len(body) > _PREVIEW_BYTES
        mode = entry.get("mode", "text")
        encoding = "cp1252" if mode == "table" else "utf-8-sig"
        content = body[:_PREVIEW_BYTES].decode(encoding, errors="replace")
        result = {"path": rel, "bytes": len(body), "truncated": truncated, "text": content, "mode": "text"}
        if mode == "table" and not truncated:
            rows = list(csv.reader(content.splitlines(keepends=True)))
            header_row = entry.get("header_row", 0)
            if 0 <= header_row < len(rows):
                records = [row for row in rows[header_row + 1:] if any(cell.strip() for cell in row)]
                caption = " ".join(cell for row in rows[:header_row] for cell in row if cell.strip())
                result.update(mode="table", caption=caption, columns=rows[header_row], rows=records[:20],
                              rows_remaining=max(0, len(records) - 20))
        return result

    @staticmethod
    def _article_excerpt(body: bytes) -> dict:
        # Only the frozen article bytes are passed through. The reading view
        # extracts text, excluding graphics, links, external entities and HTML.
        if b"<!ENTITY" in body.upper():
            return {}
        try:
            article = ElementTree.fromstring(body)
        except ElementTree.ParseError:
            return {}
        title = article.find("./{*}front/{*}article-meta/{*}title-group/{*}article-title")
        main = article.find("./{*}body")
        abstract = article.find("./{*}front/{*}article-meta/{*}abstract")
        portions = [abstract] if abstract is not None else []
        if main is not None:
            portions.extend(islice(main.iterfind(".//{*}p"), 12))
        return {"title": "".join(title.itertext()).strip() if title is not None else "",
                "paragraphs": [text[:4000] for element in portions if (text := "".join(element.itertext()).strip())]}

    @staticmethod
    def _zip_preview(rel: str, stream, member: str) -> dict:
        with ZipFile(stream) as archive:
            files = [info for info in archive.infolist() if not info.is_dir()]
            readable = {item.filename: item for item in files
                        if Path(item.filename).suffix.lower() in {".csv", ".tsv", ".txt", ".json"}}
            files = files[:100]
            if member and member not in readable:
                raise ValueError("该原始成员未登记为文本预览。")
            selected = member or next((item.filename for item in files if item.filename in readable), "")
            result = {"path": rel, "mode": "zip", "member": selected,
                      "members": [{"name": item.filename, "bytes": item.file_size,
                                   "previewable": item.filename in readable} for item in files]}
            if selected:
                with archive.open(readable[selected]) as stream:
                    prefix = stream.read(_PREVIEW_BYTES + 1)
                truncated = len(prefix) > _PREVIEW_BYTES
                raw = prefix[:_PREVIEW_BYTES]
                try:
                    text = raw.decode("utf-8-sig")
                except UnicodeDecodeError:
                    text = raw.decode("cp1252", errors="replace")
                result.update(text=text, truncated=truncated)
                suffix = Path(selected).suffix.lower()
                if suffix in {".csv", ".tsv"}:
                    rows = list(csv.reader(text.splitlines(keepends=True), delimiter="\t" if suffix == ".tsv" else ","))
                    if truncated:
                        rows = rows[:-1]
                    if rows:
                        result.update(columns=rows[0], rows=rows[1:21])
            return result


DEFENSE_PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>开题答辩总览 · RAED-AgriTrust-SLM</title>
<link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/assets/raw-console.css"><link rel="stylesheet" href="/design.css"></head><body class="defense">
<a class="skip-link" href="#defenseMain">跳到答辩内容</a><header class="topbar"><div class="frame"><a class="brand" href="/">RAED AgriTrust</a><nav aria-label="答辩操作"><a href="/">返回数据观测台</a><button id="printDefense" class="button print-link" type="button">打印</button><a href="#demo">进入演示</a></nav></div></header>
<main class="frame" id="defenseMain" tabindex="-1">
<div class="hero field-pattern"><div><p class="eyebrow">开题答辩</p><h1>基于检索增强证据蒸馏的农业可信咨询小模型关键技术研究</h1><p>面向农户与基层农技推广人员，验证来源可追溯的农业知识、证据约束的学生模型与独立安全评测。</p></div><a class="button" href="#demo">进入演示</a></div>
<div class="note"><b>口径说明：</b>本页的“历史盘点”数字来自仓库已提交文档，是当前本机加工数据清理前的记录；现场可用数据以 <code>/api/info</code> 和 <code>data/raw</code> 实测为准。正式 R1–R4 验收均未完成，不能把历史机器口径当作合格结论。</div>
<div class="cards">
<div class="card"><span>本机原始文件</span><b>__FILE_COUNT__</b></div>
<div class="card"><span>本机原始字节</span><b>__RAW_BYTES__</b></div>
<div class="card"><span>来源组</span><b>__GROUP_COUNT__</b></div>
<div class="card"><span>本机影像记录</span><b>__IMAGE_COUNT__</b></div>
</div>
<section class="panel defense-coverage"><h2>本机原件覆盖</h2>
<label for="defenseCoverage">可预览文件 __PREVIEW_COUNT__ / __FILE_COUNT__</label>
<meter id="defenseCoverage" min="0" max="1" value="__PREVIEW_RATIO__">__PREVIEW_COUNT__</meter>
<p id="defenseChartCounts" class="muted">正在读取实时与历史图表目录…</p></section>
<section class="panel"><h2>研究目标与当前状态</h2>
<ol class="route-flow">
<li>授权数据</li><li>解析清洗</li><li>检索原型</li><li>证据蒸馏待验收</li><li>学生训练待验证</li><li>独立评测</li><li>单卡服务待实测</li>
</ol>
<p><a href="/#gallery">实时库存图表</a> · <a href="/#gallery?view=historical">历史加工图表</a> · 已登记可下载对象 __OBJECT_COUNT__ 个</p>
<table><thead><tr><th scope="col">编号</th><th scope="col">任务书目标</th><th scope="col">当前状态</th></tr></thead>
<tbody>__REQUIREMENTS__</tbody></table></section>
<section class="panel"><h2>2. 数据基础：历史盘点规模</h2>
<p>2026-12-10 物理基线 __BASELINE__。文件数包含原始取得的页面、元数据、归档、展开成员和本地证据附件。</p>
<p>2026-12-04 冻结候选快照 <code>unified-candidates-57d39633c8caa4e7755b</code>，12 月 7 日复核。R1 1,992 条、R2 1,046 条、R3 3,730 条、R4 545 道，含 143 道历史农药题。均为候选快照计数。</p>
<p>2026-11-03 的 1,011,524 条为 41 批工程片段快照。2026-11-05 的 802,956 条资格行中，682,513 条通过当时的机器规则，正式资格仍需实质审核。</p>
</section>
<section class="panel"><h2>3. 技术路线</h2>
<ol>
<li><b>官方/公开来源优先采集</b>：AGRIS ODS、PMC、ILRI/CGSPACE、World Bank、GOV.UK、FAOSTAT、Wikipedia、HSE 等；保留许可、版本与哈希链路。</li>
<li><b>18 阶段统一流水线</b>：清洗、资格、用途隔离、去重、切块、索引、送审、评测导出，每轮保留 run_id 与 manifest，fail-closed 可追溯。</li>
<li><b>检索与生成</b>：结构感知切分 → BGE-M3 dense 与中文 BM25 混合召回 → RRF 融合 → reranker → 教师证据约束生成 → 三重过滤 → ≤14B 学生 SFT。</li>
<li><b>独立评测</b>：事实/实体、数值/单位、适用条件/时效、证据/引用至少四维；农药剂量与安全为其中子集，需金标与复核。</li>
</ol>
<p class="muted">详细流程见 <a href="https://github.com/12334rrr/RAED-AgriTrust-SLM/blob/main/docs/data/continuous-preparation-pipeline.zh-CN.md">continuous-preparation-pipeline.zh-CN.md</a> 与 <code>docs/research/2026-10-05-rag-research.md</code>。</p>
</section>
<section id="demo" class="panel"><h2>现场演示</h2>
<p><a href="/#raw">原始文件</a> · <a href="/#media">影像资料</a> · <a href="/#gallery">图表</a> · <a href="/download">下载</a> · <a href="/#acceptance">校验</a></p>
<ol><li><a href="/#download">前往下载区</a>，选择小型样例。</li>
<li>查看校验状态、相对路径与 SHA-256。</li>
<li>点击落盘原件，核对来源、统计更新与原文。历史登记页仅供来源核验，现行农药建议需另核有效登记。</li></ol>
</section>
</main><script type="module" src="/tool-shell.js"></script></body></html>
"""


def _fmt_bytes(n: int) -> str:
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.2f} G"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} M"
    if n >= 1024:
        return f"{n / 1024:.1f} K"
    return f"{n} B"


def defense_page(index: RawIndex, jobs: PipelineDownloadManager) -> bytes:
    """Render the static defense overview with live raw-file counters."""
    items = catalog(index.root).get("items", [])
    object_count = sum(int(item.get("object_count", 0)) for item in items)
    statuses = [
        "正式合格 0，语义及用途审核仍在进行。",
        "独立 Hit@5 未测。", "正式资格及接地率未验证。",
        "正式评测集尚未验收，仍需证据和专家核对。",
        "学生训练和单张 48G 推理未验证。",
        "未开展冻结条件下的农业准确率对比。",
        "ADR-0001 待负责人确认口径，未测。",
        "产出和凭据以最终签署的任务书核对。", "按实际立项日期和经费核对。",
    ]
    requirements = index.root / "docs/requirements.md"
    rows = []
    if requirements.is_file():
        for line in requirements.read_text().splitlines():
            cols = [part.strip() for part in line.strip("|").split("|")]
            if len(cols) >= 3 and cols[0] in {f"R{i}" for i in range(1, 10)}:
                row = [cols[0], cols[1], statuses[int(cols[0][1:]) - 1]]
                rows.append("<tr>" + "".join(f"<td>{html.escape(value)}</td>" for value in row) + "</tr>")
    if not rows:
        rows = ['<tr><td>R1–R9</td><td colspan="2">请查阅 docs/requirements.md</td></tr>']
    baseline = coverage(index.root)
    physical = f"{baseline.get('baseline_files', 0):,} 个文件 / {baseline.get('baseline_bytes', 0):,} B"
    overview = index.overview()
    page = (DEFENSE_PAGE
            .replace("__REQUIREMENTS__", "".join(rows))
            .replace("__BASELINE__", physical)
            .replace("__FILE_COUNT__", f"{len(index.files):,}")
            .replace("__RAW_BYTES__", _fmt_bytes(index.total_bytes))
            .replace("__GROUP_COUNT__", str(len(index.groups)))
            .replace("__PREVIEW_COUNT__", f"{overview['previewable']:,}")
            .replace("__PREVIEW_RATIO__", str(overview["previewable"] / overview["files"] if overview["files"] else 0))
            .replace("__IMAGE_COUNT__", str(dict(index.types).get("image", 0)))
            .replace("__OBJECT_COUNT__", str(object_count)))
    return page.encode("utf-8")


PAGE = """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>原始数据观测台 · RAED-AgriTrust</title><link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/assets/raw-console.css"><link rel="stylesheet" href="/design.css"></head>
<body>
<header class="topbar"><div class="frame">
<a class="brand" href="/">RAED AgriTrust</a>
<nav aria-label="主导航"><a href="/raw" aria-current="page">数据目录</a><a href="/#download">下载区</a><a href="/defense">答辩总览</a><a href="/">原版总览</a></nav>
</div></header>
<main class="frame">
<div class="hero">
<div><h1>原始数据观测台</h1><p>按来源和类型查找本机原件，核对版本、权限和下载状态。</p></div>
<div class="actions"><a class="button subtle" href="/#media">影像资料</a><button class="ghost" id="refresh">刷新库存</button><a class="button" href="#download">获取原件</a></div>
</div>
<div class="cards" aria-label="本机库存">
<button class="card card-action" id="showPreview"><span>可查看内容</span><b id="previewCount">—</b></button>
<div class="card"><span>全部文件</span><b id="fileCount">—</b></div>
<div class="card"><span>来源族 / 文件类型</span><b id="groupCount">—</b></div>
<div class="card"><span>库存容量</span><b id="totalBytes">—</b></div>
</div>
<section class="panel raw-examples" aria-labelledby="examplesHeading">
<div class="section-heading"><h2 id="examplesHeading">打开原件看看</h2><a href="/#download" target="_top">下载样例</a></div>
<div class="sample-actions" id="previewSamples">正在读取可查看的原件…</div>
</section>
<div class="catalogue">
<aside class="panel facets" aria-label="目录筛选">
<div class="section-heading"><h2>来源族</h2><button id="resetFilters" class="link">清除筛选</button></div>
<div id="groups" class="facet-list">正在读取…</div>
<h3>文件类型</h3><div id="formats" class="facet-list"></div>
</aside>
<section class="panel" id="library">
<div class="section-heading"><h2>本机文件</h2><span id="selectedFilters" class="muted"></span></div>
<form class="toolbar" id="searchForm"><input id="query" type="search" aria-label="搜索路径或来源" placeholder="搜索路径、来源或数据集"><button class="ghost" type="submit">搜索</button>
<label class="check"><input id="previewOnly" type="checkbox">只看可预览</label></form>
<div id="inventoryMessage" role="status" class="subtle"></div>
<dialog id="details" class="details" aria-labelledby="previewPath"><div class="section-heading"><h3 id="previewPath"></h3><div class="actions"><button class="link" id="savePreview" hidden>保存预览</button><button class="ghost" id="closePreview" autofocus>关闭</button></div></div>
<p id="previewStatus" class="subtle" role="status"></p><div id="previewBody"></div>
<details id="previewMetadata" hidden><summary>文件信息与来源</summary><dl class="meta" id="fileMeta"></dl></details></dialog>
<div id="files">正在读取…</div>
<div class="toolbar pager"><button class="ghost" id="prev">上一页</button><span id="pageInfo" class="muted" aria-live="polite"></span><button class="ghost" id="next">下一页</button></div>
</section>
</div>
<section class="panel" id="download">
<div class="section-heading"><h2>下载与恢复</h2><button id="restore">恢复已登记的历史原件</button></div>
<p id="coverage" class="muted"></p>
<p id="fullCoverage" class="subtle" hidden></p>
<div id="frozenRecovery" class="toolbar samples" hidden aria-label="冻结库存批量恢复">
<label>恢复范围 <select id="frozenFamily"><option value="">全部已登记来源</option></select></label>
<button id="startFrozen">恢复并核验冻结库存</button></div>
<p class="subtle">本机服务从登记源站获取并校验原件。<a href="/#workbench/project-knowledge" target="_top">清洗已下载的 ZIP</a> · <a href="/#workbench/download" target="_top">查看加工数据与导出</a></p>
<div id="downloadSamples" class="toolbar samples" aria-label="下载样例"></div>
<div id="alignmentReleases" aria-label="可核验的同版批次"></div>
<div class="toolbar"><input id="sourceQuery" type="search" placeholder="搜索登记来源或对象" aria-label="搜索登记来源或对象"><span id="sourceCount" class="subtle" role="status"></span><a href="#jobQueue">查看下载任务</a></div>
<div id="jobMessage" class="subtle" role="status"></div>
<details><summary>来源检查与恢复缺口</summary><div id="coverageTable"></div></details>
<div id="sources">正在读取…</div>
<h3 id="jobQueue">下载任务</h3><div id="jobs"></div>
</section>
</main>
<script src="/assets/raw-recovery.js" defer></script><script type="module" src="/tool-shell.js"></script></body></html>"""


def handler_for(index: RawIndex, jobs: PipelineDownloadManager, snapshot: Snapshot | None = None,
                *, run_id: str = "rebuild-20261020-01-full"):
    ResearchHandler = research_handler_for(snapshot, root=index.root, pipeline_jobs=jobs, index_path="/")

    def capabilities():
        from .global_index import current
        from .release import ReleaseView

        overview = index.overview()
        try:
            report = historical_charts(index.root)
            history = {"status": "ready", "run_id": report["run_id"], "date": report["run"]["client_date"]}
        except (DashboardError, OSError, ValueError, KeyError, TypeError):
            history = {"status": "unavailable"}
        try:
            summary = current(index.root)
            retrieval = {key: summary[key] for key in ("status", "run_id", "at") if key in summary}
        except (DashboardError, OSError, ValueError, KeyError, TypeError):
            retrieval = {"status": "unavailable"}
        runs = ReleaseView(index.root).runs()["runs"]
        return {
            "raw": {"status": "ready", **{key: overview[key] for key in ("files", "bytes", "scanned_at")}},
            "history": history,
            "snapshot": {"status": "ready", "run_id": snapshot.run_id} if snapshot else {
                "status": "not_mounted", "code": "SNAPSHOT_NOT_MOUNTED", "retryable": True,
                "action": "挂载通过核验的本机加工快照后重新检查"},
            "releases": {"status": "registered" if runs else "not_published", "run_count": len(runs)},
            "retrieval": retrieval,
            "model": {"status": "not_verified"},
        }

    class RawHandler(ResearchHandler):
        server_version = "AgriTrustRaw/1"

        def authorized(self) -> bool:
            allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            if self.headers.get("Host", "") not in allowed:
                self.send_json({"error": "仅支持本机访问。"}, 403)
                return False
            origin = self.headers.get("Origin")
            if origin and origin not in {"http://" + host for host in allowed}:
                self.send_json({"error": "不接受其他站点读取本地数据。"}, 403)
                return False
            return True

        def send_bytes(self, body: bytes, content_type: str, status: int = 200):
            if getattr(self, "_research_response", False):
                return super().send_bytes(body, content_type, status)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'self'; "
                             "style-src 'self'; img-src 'self' data:; "
                             "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors "
                             + ("'self'" if getattr(self, "_embedded_raw", False) else "'none'"))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def send_json(self, value, status: int = 200):
            self.send_bytes(_json_bytes(value), "application/json; charset=utf-8", status)

        def arg(self, query: dict, name: str, default: str = "", *, bound: int = 300) -> str:
            values = query.get(name, [default])
            if len(values) != 1 or len(values[0]) > bound:
                raise ValueError("参数不合法。")
            return values[0]

        def do_GET(self):
            if not self.authorized():
                return
            parsed = urlsplit(self.path)
            if parsed.path == "/raw":
                embedded = parse_qs(parsed.query).get("embedded")
                self._embedded_raw = embedded in (["1"], ["files"], ["download"])
                classes = {"files": "raw-embedded raw-files", "download": "raw-embedded raw-download"}.get(
                    embedded[0] if self._embedded_raw else "", "raw-embedded")
                body = PAGE.replace("<body>", f'<body class="{classes}">', 1) if self._embedded_raw else PAGE
                self.send_bytes(body.encode("utf-8"), "text/html; charset=utf-8")
                return
            if parsed.path == "/defense":
                index.refresh()
                self.send_bytes(defense_page(index, jobs), "text/html; charset=utf-8")
                return
            assets = {"/assets/raw-recovery.js": "text/javascript", "/assets/raw-console.css": "text/css"}
            if parsed.path in assets:
                asset = Path(__file__).parent / "static" / Path(parsed.path).name
                self.send_bytes(asset.read_bytes(), assets[parsed.path] + "; charset=utf-8")
                return
            if parsed.path in {"/api/raw-files", "/api/raw-page"}:
                self.send_json({"error": "请从原始数据页查看本机文件与已获准的内容。", "url": "/raw"}, 410)
                return
            query = parse_qs(parsed.query, keep_blank_values=True)
            try:
                if parsed.path == "/api/info":
                    result = {"app": "raed-agritrust-raw-only", "mode": "raw-only",
                              "root": str(index.root), "raw": str(index.raw),
                              "files": len(index.files), "bytes": index.total_bytes,
                              "groups": len(index.groups), "run_id": run_id,
                              "research_run_id": snapshot.run_id if snapshot else None}
                elif parsed.path == "/api/capabilities":
                    result = capabilities()
                elif parsed.path == "/api/raw/overview":
                    result = index.overview()
                elif parsed.path == "/api/raw/files":
                    prefix = self.arg(query, "prefix")
                    text = self.arg(query, "q")
                    offset = int(self.arg(query, "offset", "0"))
                    limit = int(self.arg(query, "limit", str(_PAGE)))
                    if offset < 0 or not 1 <= limit <= _MAX_PAGE:
                        raise ValueError("分页参数超出范围。")
                    result = index.page(prefix, text, offset, limit, self.arg(query, "source"),
                                        family=self.arg(query, "family"), kind=self.arg(query, "type"),
                                        preview_only=self.arg(query, "preview") == "yes")
                elif parsed.path == "/api/raw/preview":
                    result = index.preview(self.arg(query, "path", bound=4096), self.arg(query, "member", bound=4096))
                elif parsed.path == "/api/raw/media":
                    offset = int(self.arg(query, "offset", "0"))
                    limit = int(self.arg(query, "limit", "50"))
                    if offset < 0 or not 1 <= limit <= 50:
                        raise ValueError("影像分页参数超出范围。")
                    result = index.media(offset, limit)
                elif parsed.path == "/api/raw/image":
                    image, mime = index.image(self.arg(query, "path", bound=4096))
                    self.send_bytes(image, mime)
                    return
                elif parsed.path == "/api/raw/pdf":
                    pdf = index.pdf(self.arg(query, "path", bound=4096))
                    self._embedded_raw = True
                    try:
                        self.send_bytes(pdf, "application/pdf")
                    finally:
                        self._embedded_raw = False
                    return
                elif parsed.path == "/api/raw/png":
                    image = index.png(self.arg(query, "path", bound=4096))
                    self.send_bytes(image, "image/png")
                    return
                elif parsed.path == "/api/raw/detail":
                    result = index.detail(self.arg(query, "path", bound=4096))
                elif parsed.path == "/api/raw/source-review":
                    report = index.root / "configs/acquisition/dashboard-source-review.json"
                    result = json.loads(report.read_text()) if report.is_file() else {}
                elif parsed.path in {"/api/project-knowledge/archives", "/api/project-knowledge/task"}:
                    from .. import project_tasks

                    read = project_tasks.archives if parsed.path.endswith("/archives") else project_tasks.status
                    result = read(index.root)
                elif parsed.path == "/api/project-knowledge":
                    from ..project_knowledge import Knowledge, STAT_FIELDS

                    try:
                        knowledge = Knowledge(index.root)
                    except FileNotFoundError:
                        self.send_json({"error": "本机项目知识库尚未发布。"}, 404)
                        return
                    dataset = self.arg(query, "dataset")
                    food_id = self.arg(query, "food")
                    text = self.arg(query, "q")
                    if food_id:
                        result = knowledge.food(int(food_id), dataset)
                    elif dataset:
                        result = knowledge.statistics(dataset, {key: self.arg(query, key) for key in STAT_FIELDS})
                    elif "q" in query:
                        result = {"items": knowledge.query(text)}
                    else:
                        result = knowledge.summary()
                elif parsed.path == "/api/pipeline-download/sources":
                    result = jobs.sources()
                    file_states = index.file_states
                    for source in result["items"]:
                        source["verified"] = sum(file_states.get(obj["path"]) == "verified"
                                                 for obj in source["objects"])
                        source["missing"] = sum(obj["path"] not in file_states for obj in source["objects"])
                        if source.get("alignment_release"):
                            pins = source["reviewed_previews"]
                            source["aligned"] = sum(
                                file_states.get(path) == "verified"
                                and index.by_path.get(path.removeprefix("data/raw/"), {}).get("sha256") == pin["sha256"]
                                for path, pin in pins.items()
                            )
                elif parsed.path == "/api/raw/restore":
                    result = restore_summary(index.root)
                elif parsed.path == "/api/pipeline-download/status":
                    result = jobs.status(self.arg(query, "job"))
                elif parsed.path == "/api/pipeline-download/jobs":
                    amount = self.arg(query, "target_limit")
                    target_limit = int(amount) if amount else None
                    if target_limit is not None and not 0 <= target_limit <= 200:
                        raise ValueError("对象预览数超出范围。")
                    result = {"jobs": jobs.jobs(target_limit=target_limit)}
                else:
                    self._research_response = True
                    try:
                        super().do_GET()
                    finally:
                        self._research_response = False
                    return
                self.send_json(result)
            except (ValueError, FileNotFoundError, BadZipFile) as error:
                self.send_json({"error": str(error)}, 400)
            except OSError:
                self.send_json({"error": "本地原始文件不可读取。"}, 503)

        def do_POST(self):
            if not self.authorized():
                return
            parsed = urlsplit(self.path)
            knowledge_task = parsed.path == "/api/project-knowledge/task"
            if not knowledge_task and not parsed.path.startswith("/api/pipeline-download/"):
                self.send_json({"error": "原始数据看板只提供只读浏览；下载走采集流水线接口。"}, 405)
                return
            try:
                if self.headers.get_content_type() != "application/json":
                    raise ValueError("请求必须使用 application/json。")
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError as error:
                    raise ValueError("请求长度无效。") from error
                if not 1 <= length <= 4096:
                    raise ValueError("请求体为空或过大。")
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if parsed.path in {"/api/pipeline-download/cancel", "/api/pipeline-download/retry"}:
                    if not isinstance(body, dict) or set(body) != {"job_id"} or not isinstance(body["job_id"], str):
                        raise ValueError("只接受任务 ID。")
                if not isinstance(body, dict):
                    raise ValueError("请求必须是 JSON 对象。")
                if knowledge_task:
                    from ..project_tasks import start

                    if set(body) != {"mode"} or not isinstance(body["mode"], str):
                        raise ValueError("只接受登记的清洗任务类型。")
                    result = start(index.root, body["mode"])
                elif parsed.path == "/api/pipeline-download/refresh":
                    if body:
                        raise ValueError("刷新不接受参数。")
                    index.refresh()
                    result = {"ok": True}
                elif parsed.path == "/api/pipeline-download/start":
                    if set(body) - {"source_id", "object_id"} or any(not isinstance(v, str) for v in body.values()):
                        raise ValueError("只接受登记的来源与对象 ID。")
                    source_id = str(body.get("source_id", ""))
                    object_id = body.get("object_id")
                    object_id = str(object_id) if object_id else None
                    result = jobs.start(source_id, object_id)
                elif parsed.path == "/api/pipeline-download/cancel":
                    result = jobs.cancel(str(body.get("job_id", "")))
                elif parsed.path == "/api/pipeline-download/retry":
                    result = jobs.retry(str(body.get("job_id", "")))
                else:
                    self.send_json({"error": "没有这个采集接口。"}, 404)
                    return
                self.send_json(result)
            except (PipelineDownloadError, ValueError) as error:
                self.send_json({"error": str(error)}, 400)
            except OSError:
                self.send_json({"error": "本机采集服务暂时不可用。"}, 503)

        def log_message(self, format, *args):
            pass

    return RawHandler


def serve_raw(root: Path, port: int, run_id: str = "rebuild-20261020-01-full"):
    index = RawIndex(root)
    jobs = PipelineDownloadManager(index.root)
    snapshot = None
    if RUN_RE.fullmatch(run_id) and (index.root / "data/processed/full-unification" / run_id / "COMPLETED").is_file():
        try:
            snapshot = Snapshot(index.root, run_id)
            snapshot.start_index()
        except (DashboardError, OSError, ValueError, KeyError, TypeError):
            print(f"研究快照 {run_id} 无法载入，原始数据与下载入口仍可使用。", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler_for(index, jobs, snapshot, run_id=run_id))
    server.daemon_threads = True
    print(f"原始数据观测台：http://127.0.0.1:{server.server_port}", flush=True)
    print(f"开题答辩总览：http://127.0.0.1:{server.server_port}/defense", flush=True)
    print(f"只读目录：{index.raw}；{len(index.files)} 个文件，{index.total_bytes} 字节。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
