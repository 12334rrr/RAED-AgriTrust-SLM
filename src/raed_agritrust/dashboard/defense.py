"""Presentation-facing catalog, acquisition preflight and receipt-backed inventory."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import secrets
import shutil
import time
from urllib.parse import urlsplit

from .pipeline_download import PipelineDownloadError, _objects, _source_plan, build_plan
from .registration import raw_path

PAGES = {
    "/": "overview", "/defense": "overview", "/get-data": "download",
    "/browse": "browse", "/research-materials": "research", "/help": "help",
}
DEMO = ("pmc-metadata-20261024", "cgspace-frozen-demo", "govuk-frozen-demo")
LABELS = {
    "pmc-inventory-20261023": "PMC 历史每日清单",
    "pmc-metadata-20261024": "PMC 文章元数据",
    "pmc-frozen-20261211": "PMC 固定版本文章",
    "cgspace-frozen-demo": "CGSpace 开放许可文献",
    "cgspace-frozen-20261211": "CGSpace 固定版本文献",
    "govuk-frozen-demo": "GOV.UK 渔业公开报表模板",
    "figshare-current": "Figshare 公共题录索引",
    "worldbank-current": "世界银行公开指标主题",
    "worldbank-documents-current": "世界银行文档查询入口",
    "ilri-current": "ILRI 权利与权限说明",
    "benchmark-the-crop": "The Crop 固定评测归档",
    "benchmark-agrieval": "AgriEval 固定评测归档",
    "benchmark-agmmu": "AgMMU 固定评测归档",
    "benchmark-lived": "LIVED 固定评测归档",
    "govuk-frozen-20261211": "GOV.UK 固定版本指导附件",
    "hse-authorisation-products-20261104-01": "HSE 专业用途登记（第一批复本）",
    "hse-authorisation-products-20261104-02": "HSE 专业用途登记（第二批复本）",
    "hse-authorisation-notices-20261104-01": "HSE 授权公告（复本）",
    "hse-original-products-01": "HSE 专业用途登记（第一批）",
    "hse-original-products-02": "HSE 专业用途登记（第二批）",
    "hse-original-notices": "HSE 授权公告",
    "hse-frozen-20261211": "HSE 公共程序与许可证据",
    "faostat-20261024": "FAOSTAT 农业统计归档",
    "agris-ods-historical": "AGRIS 历史开放数据",
    "agris-ods-20261026": "AGRIS 固定版书目元数据",
    "wikimedia-20261001": "Wikimedia 百科导出",
    "agrovoc-20261007": "AGROVOC 农业主题词表",
    "mxode-afaf-frozen-20261211": "Mxode 中文农业问答",
    "hf-frozen-20261211": "Hugging Face 固定版本评测材料",
}
BLOCKED = {
    "pmc-inventory-20261023": "历史每日清单返回 HTTP 404。可改选 PMC 文章元数据。",
}
ARCHIVES = {"zip", "gzip", "xml.bz2", "tar", "tar.gz", "gz", "bz2", "7z", "xz"}
ACTIVE = {"queued", "starting", "running", "cancelling", "validating"}
QUOTE_SECONDS = 600
MAX_COUNT = 200
MAX_SOURCES = 8
MAX_SAVE = 32 << 20


def safe_name(value):
    return re.split(r"[/\\]", str(value))[-1] or "原件"


def version_label(value):
    match = re.search(r"(?<![0-9])(20[0-9]{2})([01][0-9])([0-3][0-9])(?![0-9])", value or "")
    return "-".join(match.groups()) + " 登记批次" if match else None


def display_name(item):
    if item.get("name"):
        return safe_name(item["name"])
    name = safe_name(item["path"])
    stem = name.split(".", 1)[0]
    if not re.fullmatch(r"[0-9a-f-]{24,}", stem):
        return name
    url = urlsplit(item.get("upstream") or "")
    filename = safe_name(url.path)
    if filename != "原件" and "." in filename and not re.fullmatch(r"[0-9a-f-]{24,}", filename.split(".", 1)[0]):
        return filename
    label = item.get("dataset", "").split("[", 1)[0].strip()
    return label or "来源原件"


def https_url(url):
    if not isinstance(url, str):
        return None
    value = urlsplit(url)
    return url if value.scheme == "https" and value.hostname and not (value.username or value.password) else None


def file_id(path):
    return hashlib.sha256(path.encode()).hexdigest()


def error_message(error):
    value = str(error or "").lower()
    for clues, message in (
        (("已取消",), "任务已取消。重试时会复用已校验文件和可续传分片。"),
        (("服务已重启",), "服务重启时任务尚未结束。可按原选择重试。"),
        (("disk", "reserve", "no space", "磁盘"), "本机空间不足。请释放空间或减少下载数量。"),
        (("429", "rate limit"), "源站正在限流。稍后重试，或选择其他来源。"),
        (("403", "401", "blocked_access", "权限"), "源站拒绝访问。请选择其他获准来源或核对授权。"),
        (("404", "410", "version", "mismatch", "etag"), "版本不可用或完整性校验失败。请核对来源版本后重试。"),
        (("timeout", "timed out", "nodename", "dns", "network", "connection", "urlerror"), "无法连接源站。请检查网络，或改选其他来源。"),
        (("exceeded", "budget", "boundary"), "响应超出登记上限。请核对源站版本或换用其他来源。"),
        (("lock", "already running"), "相同原件正在由其他任务处理。稍后重试。"),
    ):
        if any(clue in value for clue in clues):
            return message
    return "源站获取或文件校验未完成。可重试或改选其他来源。" if value else ""


class Defense:
    def __init__(self, index, jobs):
        self.index = index
        self.jobs = jobs
        self.root = index.root
        self.secret = secrets.token_bytes(32)
        self.inventory_revision = None
        self.paths = {}
        self._indexed_files = None
        self.catalog_data = None

    def _catalog(self):
        if self.catalog_data is not None:
            return self.catalog_data
        path = self.root / "configs/acquisition/dashboard-source-review.json"
        review = json.loads(path.read_text()) if path.is_file() else {}
        families = review.get("families", {})
        samples = review.get("frozen_get_samples", {})
        result = {}
        current_checks = review.get("current_checks", {})
        for item in self.jobs.sources()["items"]:
            source_id, family = item["id"], item["family"]
            audit = (current_checks.get(source_id) or current_checks.get(family)
                     or review.get("objects", {}).get(source_id) or families.get(family, {}))
            sample = samples.get(family, {})
            checks = list(dict.fromkeys(obj["format"] for obj in item["objects"]))
            blocked = BLOCKED.get(source_id)
            state = "暂不可用" if blocked else "可下载" if source_id in DEMO else "部分可下载"
            reason = blocked or ("冻结样例有回取证据，可按登记校验。" if source_id in DEMO else
                                 "可试取已登记对象，逐件确认版本与校验结果。")
            result[source_id] = {"id": source_id, "family": family, "name": LABELS.get(source_id, families.get(family, {}).get("name", item["name"])),
                                 "publisher": families.get(family, {}).get("name", family),
                                 "entry": https_url(families.get(family, {}).get("entry")) or next(iter(item["entries"]), None),
                                 "version": version_label(item["run_id"]), "formats": checks, "counts": dict(Counter(o["format"] for o in item["objects"])),
                                 "count": item["object_count"], "available": not blocked,
                                 "state": state, "reason": reason, "checked_at": audit.get("at", review.get("checked_at")), "audit": audit.get("state"),
                                 "check_method": audit.get("method"),
                                 "http": audit.get("http"), "historical_sample": sample.get("state")}
        for family, item in families.items():
            if any(row["family"] == family for row in result.values()):
                continue
            audit = current_checks.get(family, item)
            result[family] = {"id": family, "family": family, "name": item["name"], "entry": https_url(item.get("entry")),
                              "count": 0, "available": False, "formats": [], "state": "暂不可用",
                              "checked_at": audit.get("at", review.get("checked_at")), "audit": audit.get("state"), "http": audit.get("http"),
                              "check_method": audit.get("method"),
                              "reason": "已有来源入口。当前缺少获准、可执行的看板对象，可访问来源主页核对。"}
        self.catalog_data = {"items": list(result.values()), "demo": [key for key in DEMO if key in result],
                             "limit": MAX_COUNT, "source_limit": MAX_SOURCES, "families": families}
        return self.catalog_data

    def sources(self):
        data = self._catalog()
        return {key: data[key] for key in ("items", "demo", "limit", "source_limit")}

    def _plan(self, body):
        if set(body) - {"sources", "quantity", "format", "first", "quote", "confirm"}:
            raise PipelineDownloadError("仅接受来源、格式、数量和预估确认。")
        sources, count, kind = body.get("sources"), body.get("quantity"), body.get("format", "")
        if (not isinstance(sources, list) or not 1 <= len(sources) <= MAX_SOURCES or
                any(not isinstance(s, str) for s in sources) or len(set(sources)) != len(sources)):
            raise PipelineDownloadError(f"请选择 1 至 {MAX_SOURCES} 个不同来源。")
        if type(count) is not int or not 1 <= count <= MAX_COUNT:
            raise PipelineDownloadError(f"每个来源的数量必须是 1 至 {MAX_COUNT} 的整数。")
        if not isinstance(kind, str):
            raise PipelineDownloadError("格式无效。")
        first = body.get("first", 1)
        if type(first) is not int or first < 1:
            raise PipelineDownloadError("起始序号必须是正整数。")
        self.refresh()
        catalog = {s["id"]: s for s in self._catalog()["items"]}
        current = self.index.by_path
        groups, plans, seen = [], [], {}
        for sid in sources:
            row = catalog.get(sid)
            if not row or not row["available"]:
                raise PipelineDownloadError("来源暂不可用，请从目录另选来源。")
            source = _source_plan(self.root, sid)
            available = [obj for obj in _objects(sid, source) if not kind or obj["format"] == kind]
            available.sort(key=lambda obj: obj["object_id"] != source.entry.get("demo"))
            if first - 1 + count > len(available):
                raise PipelineDownloadError(f"{row['name']}当前仅可选 {len(available)} 个对象，请调整起始序号、数量或格式。")
            selection = []
            group = {"name": row["name"], "first": first, "count": 0, "archives": 0, "deduplicated": 0,
                     "reuse": 0, "reuse_bytes": 0, "min_bytes": 0, "max_bytes": 0, "unknown_sizes": 0, "known_members": 0}
            for obj in available[first - 1:first - 1 + count]:
                rel = obj["path"].removeprefix("data/raw/")
                path = raw_path(self.root, obj["path"])
                identity = (obj.get("expected_sha256") or obj["url"], obj.get("expected_bytes"))
                if obj["path"] in seen:
                    if seen[obj["path"]] != identity:
                        raise PipelineDownloadError("所选来源含同名的不同版本，请分批选择。")
                    group["deduplicated"] += 1
                    continue
                seen[obj["path"]] = identity
                group["count"] += 1
                group["archives"] += obj["format"] in ARCHIVES
                group["known_members"] += obj.get("known_archive_members", 0)
                selection.append(obj["object_id"])
                local = current.get(rel)
                try:
                    stamp = path.stat()
                except FileNotFoundError:
                    stamp = None
                if local and local["status"] == "verified" and stamp and (
                        local["mtime_ns"], local["bytes"]) == (stamp.st_mtime_ns, stamp.st_size) and (
                        local["sha256"] == obj.get("expected_sha256") or
                        (not obj.get("expected_sha256") and local["upstream"] == obj["url"] and
                         local["version"] == source.plan["run_id"])):
                    group["reuse"] += 1
                    group["reuse_bytes"] += local["bytes"]
                else:
                    expected = obj.get("expected_bytes")
                    group["min_bytes"] += expected or 0
                    group["max_bytes"] += expected if expected is not None else obj["max_bytes"]
                    group["unknown_sizes"] += expected is None
            if selection:
                path, plan = build_plan(self.root, sid, selected=tuple(selection))
                if group["min_bytes"] > plan["max_transfer_bytes"]:
                    raise PipelineDownloadError("所选对象超出来源下载配额，请减少数量。")
                group["max_bytes"] = min(group["max_bytes"], plan["max_transfer_bytes"])
                plans.append((sid, path, plan))
            groups.append(group)
        keys = ("count", "archives", "deduplicated", "reuse", "reuse_bytes", "min_bytes", "max_bytes", "unknown_sizes", "known_members")
        totals = {k: sum(g[k] for g in groups) for k in keys}
        reserve = max(p["reserve_bytes"] for _, _, p in plans)
        disk_free = shutil.disk_usage(self.root).free
        needed = totals["max_bytes"] + reserve if totals["count"] > totals["reuse"] else 0
        return groups, plans, {**totals, "reserve": reserve, "disk_needed": needed, "disk_free": disk_free,
                               "ok": disk_free >= needed, "confirm": totals["count"] > 10 or totals["max_bytes"] > 50 << 20}

    def _token(self, plans, totals, until):
        payload = json.dumps([until, [p.name for _, p, _ in plans], totals["reuse"], totals["reuse_bytes"],
                              totals["min_bytes"], totals["max_bytes"]], separators=(",", ":"))
        return f"{until}." + hmac.new(self.secret, payload.encode(), hashlib.sha256).hexdigest()

    def quote(self, body):
        groups, plans, totals = self._plan(body)
        until = int(time.time()) + QUOTE_SECONDS
        return {**totals, "groups": groups, "quote": self._token(plans, totals, until), "expires": until}

    def start(self, body):
        token = body.get("quote", "")
        if not isinstance(token, str) or not re.fullmatch(r"[0-9]{1,12}\.[a-f0-9]{64}", token):
            raise PipelineDownloadError("请先取得有效的下载预估。")
        until = int(token.split(".", 1)[0])
        if until < time.time():
            raise PipelineDownloadError("预估已过期，请重新预估。")
        groups, plans, totals = self._plan(body)
        request_ids = [hashlib.sha256(f"{token}:{sid}".encode()).hexdigest()[:12] for sid, _, _ in plans]
        if not hmac.compare_digest(token, self._token(plans, totals, until)):
            # Receipt totals can change between duplicate submissions.
            known = {job["job_id"] for job in self.jobs.jobs(target_limit=0)}
            if set(request_ids) <= known:
                return {"jobs": request_ids}
            raise PipelineDownloadError("来源或本机库存已变化，请重新预估。")
        if not totals["ok"]:
            raise PipelineDownloadError("磁盘空间不足，请减少数量或释放空间后重新预估。")
        if totals["confirm"] and body.get("confirm") is not True:
            raise PipelineDownloadError("请确认预计下载量和磁盘占用。")
        created = [self.jobs.start_plan(sid, None, path, plan, request_id=request_id)["job_id"]
                   for (sid, path, plan), request_id in zip(plans, request_ids)]
        return {"jobs": created}

    def refresh(self):
        revision = tuple((j["id"], j["status"]) for j in self.jobs.jobs(target_limit=0) if j["status"] not in ACTIVE)
        if revision != self.inventory_revision:
            self.index.refresh()
            self.inventory_revision = revision

    def job(self, row, include_items=False):
        items = row.get("targets", [])
        number = row.get("target_count", len(items))
        completed = sum(t["state"] == "verified" for t in items)
        failed = sum(bool(t.get("error")) for t in items)
        source_id = row["source_id"]
        name = next((s["name"] for s in self._catalog()["items"] if s["id"] == source_id), "历史库存恢复")
        data = {"id": row["job_id"], "name": name,
                "status": row["status"], "created": row["created_at"], "finished": row["finished_at"],
                "count": number, "completed": completed, "failed": failed, "received_or_reused": row.get("transferred_bytes", 0),
                "received": row.get("received_bytes", 0) + row.get("inflight_bytes", 0),
                "error": error_message(row["error"]), "byte_percent": row.get("percent")}
        if include_items:
            data["items"] = [{"name": display_name({"path": t["relative_path"], "dataset": t["dataset"]}), "state": t["state"],
                              "error": error_message(t.get("error"))} for t in items[:MAX_COUNT]]
        return data

    def recent_jobs(self):
        return [self.job(self.jobs.status(row["id"])) for row in reversed(self.jobs.jobs(target_limit=0, recent=30))]

    def _views(self):
        files = self.index.files
        if files is not self._indexed_files:
            self.paths = {file_id(item["path"]): item["path"] for item in files}
            self._indexed_files = files

    def _public_file(self, item):
        name = display_name(item)
        family = item["family"]
        labels = self._catalog()["families"]
        return {"id": file_id(item["path"]), "name": name, "family": family,
                "source": labels.get(family, {}).get("name", family), "upstream": https_url(item["upstream"]),
                "bytes": item["bytes"], "date": item.get("registered_at") or datetime.fromtimestamp(
                    item["mtime_ns"] / 10**9, tz=timezone.utc).isoformat(timespec="seconds"),
                "status": item["status"], "format": item["format"], "kind": item["type"],
                "version": version_label(item["version"]), "scope": item["scope"], "preview": item["previewable"],
                "licence": item.get("licence"), "source_title": item.get("source_title"),
                "save": item.get("save", False) and item["bytes"] <= MAX_SAVE, "sha256": item["sha256"]}

    def overview(self):
        self.refresh()
        groups, formats = {}, Counter()
        bytes_count = verified = records = archives = historical = unverified = 0
        for item in self.index.files:
            status = item["status"]
            historical += status == "historical"
            unverified += status in {"unverified", "changed"}
            if status != "verified":
                continue
            family = item["family"]
            group = groups.setdefault(family, {"files": 0, "bytes": 0,
                "name": self._catalog()["families"].get(family, {}).get("name", family)})
            group["files"] += 1
            group["bytes"] += item["bytes"]
            bytes_count += item["bytes"]
            verified += 1
            formats[item["format"]] += 1
            records += item["previewable"] and item.get("preview_kind") == "pmc-fields"
            archives += item["type"] == "archive"
        return {"verified": verified, "bytes": bytes_count, "groups": groups, "formats": formats,
                "records": records, "archives": archives, "historical": historical, "unverified": unverified,
                "jobs": Counter(j["status"] for j in self.jobs.jobs(target_limit=0)),
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    def page(self, *, query, family, fmt, offset, job_id, state):
        self.refresh()
        paths = None
        if job_id:
            paths = {t["relative_path"].removeprefix("data/raw/"): t.get("sha256")
                     for t in self.jobs.status(job_id).get("targets", []) if t["state"] == "verified"}
        needle = query.strip().casefold()
        items = [item for item in self.index.files
                 if (paths is None or (
                      item["status"] == "verified" and item["path"] in paths
                      and (not paths[item["path"]] or paths[item["path"]] == item["sha256"])))
                 and (not family or item["family"] == family) and (not fmt or item["format"] == fmt)
                 and (not state or item["status"] == state)
                 and (not needle or needle in display_name(item).casefold()
                      or needle in item["dataset"].casefold())]
        limit = 24
        return {"total": len(items), "limit": limit, "offset": offset,
                "items": [self._public_file(item) for item in items[offset:offset + limit]]}

    def detail(self, key):
        self.refresh()
        self._views()
        path = self.paths.get(key)
        if not path:
            raise FileNotFoundError("文件未列入当前本机库存。")
        item = self._public_file(self.index.detail(path))
        return path, item

    def preview(self, key):
        path, _ = self.detail(key)
        preview = self.index.preview(path)
        return {k: preview[k] for k in ("text", "truncated", "mode", "rows") if k in preview}

    def save(self, key):
        path, item = self.detail(key)
        if item["status"] != "verified" or not item["save"]:
            raise PipelineDownloadError("该来源只提供文件信息或获准的预览。")
        with raw_path(self.root, "data/raw/" + path).open("rb") as handle:
            body = handle.read(MAX_SAVE + 1)
        if len(body) != item["bytes"] or hashlib.sha256(body).hexdigest() != item["sha256"]:
            raise PipelineDownloadError("文件内容已变化，请重新校验。")
        return item["name"], body
