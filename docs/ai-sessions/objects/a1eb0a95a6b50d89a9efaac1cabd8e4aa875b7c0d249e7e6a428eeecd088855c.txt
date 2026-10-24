"""Bounded views of original primary files; never accept an arbitrary path."""
from __future__ import annotations

from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import time
import xml.etree.ElementTree as ET

from .data import DashboardError, MAX_RECORD_BYTES, clip_tree
from ..data_pipeline.adapters import RESOURCE


def json_array(path: Path):
    decoder = json.JSONDecoder()
    with path.open(encoding="utf-8-sig") as stream:
        buffer, eof, first, required_value = "", False, True, False
        while True:
            buffer = buffer.lstrip()
            if not buffer and not eof:
                block = stream.read(65536)
                buffer += block
                eof = not block
            if first:
                if not buffer.startswith("["):
                    raise DashboardError("原文件不是 JSON 数组。")
                buffer = buffer[1:].lstrip()
                first = False
            if buffer.startswith("]"):
                if required_value:
                    raise DashboardError("原始 JSON 数组包含尾随逗号。")
                return
            try:
                item, end = decoder.raw_decode(buffer)
            except json.JSONDecodeError:
                if eof or len(buffer) > MAX_RECORD_BYTES:
                    raise DashboardError("原文件存在不完整 JSON 或超出单条预览上限；请核对解析失败台账。")
                block = stream.read(65536)
                buffer += block
                eof = not block
                continue
            if isinstance(item, (int, float)) and end == len(buffer) and not eof:
                block = stream.read(65536)
                buffer += block
                eof = not block
                continue
            if end > MAX_RECORD_BYTES:
                raise DashboardError("原始 JSON 单条超过预览上限。")
            yield item
            buffer = buffer[end:].lstrip()
            while not buffer and not eof:
                block = stream.read(65536)
                buffer += block
                eof = not block
                buffer = buffer.lstrip()
            if buffer.startswith(","):
                buffer = buffer[1:]
                required_value = True
            elif buffer.startswith("]"):
                return
            else:
                raise DashboardError("原始 JSON 数组缺少逗号或结束符。")


def xml_tree(element):
    return {"tag": element.tag, "attributes": dict(element.attrib), "text": element.text,
            "children": [xml_tree(child) for child in element], "tail": element.tail}


def original_rows(path: Path, adapter: str):
    if adapter == "file_asset":
        yield {"original_format": "file_asset", "filename": path.name,
               "bytes": path.stat().st_size, "preview_kind": "file_metadata_only",
               "note": "原始资产登记；不是正文记录分页，解析状态见获取清单。"}
    elif adapter == "json_array":
        yield from json_array(path)
    elif adapter == "jsonl":
        with path.open("rb") as handle:
            while line := handle.readline(MAX_RECORD_BYTES + 1):
                if len(line) > MAX_RECORD_BYTES:
                    raise DashboardError("原始 JSONL 单行超过预览上限。")
                try:
                    yield json.loads(line.decode("utf-8-sig"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    yield {"parse_error": "invalid_json_line", "raw_line": line.decode("utf-8", errors="replace")}
    elif adapter == "agris":
        with path.open("rb") as handle:
            context = ET.iterparse(handle, events=("start", "end"))
            stack = []
            for event, element in context:
                if event == "start":
                    stack.append(element)
                else:
                    if element.tag == RESOURCE:
                        yield xml_tree(element)
                        element.clear()
                        if len(stack) > 1:
                            stack[-2].remove(element)
                    stack.pop()
    elif adapter == "html":
        with path.open("rb") as handle:
            body = handle.read(MAX_RECORD_BYTES + 1)
        yield {"original_format": "html", "text": body[:MAX_RECORD_BYTES].decode("utf-8-sig", errors="replace"),
               "byte_preview_truncated": len(body) > MAX_RECORD_BYTES,
               "encoding_note": "UTF-8 文本视图；无法解码的字节显示替换字符。"}
    else:
        raise DashboardError("该原始格式暂不支持记录分页。")


def _matches(item, q: str) -> bool:
    """Filter helper: q = case-insensitive substring over the serialized row."""
    if q:
        try:
            haystack = json.dumps(item, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            haystack = str(item)
        if q.lower() not in haystack.lower():
            return False
    return True


def _filter_items(items, q: str, skip: int):
    """Post-filter an already-materialized page (parquet path)."""
    kept, dropped = [], 0
    for row in items:
        if not _matches(row.get("json"), q):
            continue
        if dropped < skip:
            dropped += 1
            continue
        kept.append(row)
    return kept, None


class RawReader:
    def __init__(self, root: Path, manifest: dict):
        self.root = root.resolve()
        self.files = {}
        self.paths = {}
        for entry in manifest["files"]:
            if entry.get("role") != "primary":
                continue
            path = (self.root / entry["path"]).resolve()
            if not path.is_relative_to(self.root / "data/raw"):
                raise DashboardError("原始输入清单包含数据目录以外的路径。")
            key = hashlib.sha256(entry["path"].encode()).hexdigest()[:24]
            format_name = {"json_array": "JSON", "jsonl": "JSONL", "mxode": "Parquet → JSON", "agris": "XML → JSON", "html": "HTML → JSON文本", "file_asset": "原件文件元数据"}.get(entry.get("adapter"), "未支持格式")
            self.files[key] = {"key": key, "name": path.name, "format": format_name, **entry}
            self.paths[entry["path"]] = key

    def list_files(self, source="", query="", page=1, limit=20):
        if not 1 <= limit <= 50 or page < 1 or len(query) > 120:
            raise DashboardError("原始文件分页参数不合法。")
        values = [item for item in self.files.values() if (not source or item.get("dataset") == source)
                  and query.lower() in item["path"].lower()]
        start = (page - 1) * limit
        default = next((item for item in values if item.get("dataset") == "AgriEval" and item["adapter"] == "json_array"), values[0] if values else None)
        return {"items": values[start:start + limit], "total": len(values), "page": page, "limit": limit,
                "default_file": default, "next_page": page + 1 if start + limit < len(values) else None}

    def origin(self, locator: dict):
        key = self.paths.get(locator.get("path", ""))
        if not key:
            return None
        return {"file": self.files[key], "offset": locator.get("position", 0)}

    def page(self, key: str, offset=0, limit=5, q: str = "", skip: int = 0):
        if key not in self.files or offset < 0 or not 1 <= limit <= 20:
            raise DashboardError("原始记录分页参数不合法。")
        entry = self.files[key]
        path = (self.root / entry["path"]).resolve()
        if not path.is_relative_to(self.root / "data/raw"):
            raise DashboardError("不允许访问数据目录以外的文件。")
        stat = path.stat()
        if stat.st_size != entry["bytes"] or stat.st_mtime_ns != entry.get("mtime_ns", stat.st_mtime_ns):
            raise DashboardError("原始文件的体积或修改时间已变化，无法把当前内容当作完成快照原文。")
        q = (q or "").strip()
        skip = max(0, int(skip or 0))
        if entry["adapter"] == "mxode":
            if q or skip:
                items, total, scanned, exhausted = self._parquet_scan(path, offset, limit, q, skip)
            else:
                items, total = self._parquet(path, offset, limit)
                scanned = limit
                exhausted = len(items) <= limit
        else:
            deadline = time.monotonic() + 8
            items = []
            total = 1 if entry["adapter"] in ("html", "file_asset") else entry.get("parsed_records")
            generator = original_rows(path, entry["adapter"])
            scanned = 0
            skipped_matches = 0
            exhausted = False
            try:
                for index, item in enumerate(generator):
                    if time.monotonic() > deadline:
                        raise DashboardError("原始文件分页超过时间预算，请选择更靠前的页或更小的文件。")
                    if index >= offset:
                        scanned += 1
                        if q or skip:
                            if not _matches(item, q):
                                continue
                            if skipped_matches < skip:
                                skipped_matches += 1
                                continue
                        items.append({"row_index": index, "json": clip_tree(item, 4000)})
                    if len(items) >= limit + 1:
                        break
                else:
                    exhausted = True
            except ET.ParseError as error:
                raise DashboardError("原始 XML 文件无法解析，请核对解析失败台账。") from error
            finally:
                generator.close()
        more = len(items) > limit
        next_offset = None
        if more:
            # with filtering, resume AFTER every scanned row so no match is
            # skipped on the next page
            next_offset = offset + scanned if (q or skip) else offset + limit
        return {"file": entry, "offset": offset, "limit": limit, "total": total,
                "items": items[:limit], "next_offset": next_offset,
                "filter": {"q": q, "skip": skip}, "scanned": scanned,
                "exhausted": exhausted,
                "field_character_limit": 4000, "scope": "original_file_bounded_json_view",
                "notice": "JSON / JSONL 保留原始字段；Parquet、XML、HTML 是 JSON 转换视图。长字段截断，未改写原文件。筛选时在预算内前向扫描，下一页接续进度。"}

    def _parquet_scan(self, path: Path, offset: int, limit: int, q: str, skip: int):
        """Filtered parquet read: scan rows forward from ``offset`` within a
        time/row budget, keeping rows that match ``q`` (after ``skip``
        matches), until ``limit + 1`` matches are collected or the file ends.
        Returns (items, total, rows_scanned, exhausted)."""
        try:
            import pyarrow.parquet as pq
        except ImportError as error:
            raise DashboardError("Parquet 预览需要已安装的 pyarrow；本机清洗环境使用 21.0.0。") from error
        parquet = pq.ParquetFile(path)
        total = parquet.metadata.num_rows
        deadline = time.monotonic() + 6
        items: list = []
        cursor = 0
        scanned = 0
        skipped = 0
        exhausted = False
        for group in range(parquet.num_row_groups):
            size = parquet.metadata.row_group(group).num_rows
            if cursor + size <= offset:
                cursor += size
                continue
            within = 0
            for batch in parquet.iter_batches(batch_size=512, row_groups=[group], use_threads=False):
                first = max(0, offset - cursor - within)
                if first >= batch.num_rows:
                    within += batch.num_rows
                    continue
                rows = batch.slice(first).to_pylist()
                for index, row in enumerate(rows):
                    if time.monotonic() > deadline:
                        return items[:limit], total, scanned, exhausted
                    scanned += 1
                    converted = json.loads(json.dumps(row, ensure_ascii=False, default=lambda value: value.isoformat() if isinstance(value, (date, datetime)) else str(value)))
                    converted = clip_tree(converted, 4000)
                    if not _matches(converted, q):
                        continue
                    if skipped < skip:
                        skipped += 1
                        continue
                    items.append({"row_index": cursor + within + first + index, "json": converted})
                    if len(items) >= limit + 1:
                        return items, total, scanned, False
                within += batch.num_rows
            cursor += size
        exhausted = True
        return items[:limit], total, scanned, exhausted

    def _parquet(self, path: Path, offset: int, limit: int):
        try:
            import pyarrow.parquet as pq
        except ImportError as error:
            raise DashboardError("Parquet 预览需要已安装的 pyarrow；本机清洗环境使用 21.0.0。") from error
        parquet = pq.ParquetFile(path)
        total, cursor, items = parquet.metadata.num_rows, 0, []
        for group in range(parquet.num_row_groups):
            size = parquet.metadata.row_group(group).num_rows
            if cursor + size <= offset:
                cursor += size
                continue
            within = 0
            for batch in parquet.iter_batches(batch_size=512, row_groups=[group], use_threads=False):
                first = max(0, offset - cursor - within)
                if first < batch.num_rows:
                    take = min(batch.num_rows - first, limit + 1 - len(items))
                    for index, row in enumerate(batch.slice(first, take).to_pylist()):
                        converted = json.loads(json.dumps(row, ensure_ascii=False, default=lambda value: value.isoformat() if isinstance(value, (date, datetime)) else str(value)))
                        items.append({"row_index": cursor + within + first + index, "json": clip_tree(converted, 4000)})
                    if len(items) >= limit + 1:
                        return items, total
                within += batch.num_rows
            cursor += size
        return items, total
