"""Raw-only loopback viewer: browse data/raw without derived artifacts."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import Counter
import html
import json
import os
import subprocess
from pathlib import Path
from threading import RLock
from urllib.parse import parse_qs, urlsplit

from .pipeline_download import (PipelineDownloadError, PipelineDownloadManager, catalog,
                                coverage, restore_summary)
from .registration import raw_path, runtime_receipts
from ..data_pipeline.contract import file_hash

_TEXT_SUFFIXES = {
    ".txt", ".json", ".jsonl", ".ndjson", ".html", ".htm", ".shtml", ".xml",
    ".csv", ".tsv", ".md", ".log", ".yaml", ".yml", ".ini", ".cfg", ".py",
    ".js", ".css", ".jsp", ".php", ".rdf", ".owl", ".n3", ".ttl",
}
_PAGE = 50
_MAX_PAGE = 200
_PREVIEW_BYTES = 64 * 1024
_MAX_PREVIEW_FILE = 4 * 1024 * 1024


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
        manifest = self.root / "data/manifests/dashboard-raw-extensions.json"
        if any(self.raw.iterdir()):
            try:
                payload = manifest.read_bytes() if manifest.is_file() else subprocess.check_output(
                    ["git", "show", "HEAD:data/manifests/dashboard-raw-extensions.json"],
                    cwd=self.root, stderr=subprocess.DEVNULL, timeout=10)
                self._historical = {entry["path"]: entry for entry in json.loads(payload)["files"]}
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                pass
        self.refresh()

    def refresh(self):
        with self._lock:
            planned = {obj["path"]: (source["family"], source["run_id"])
                       for source in catalog(self.root)["items"] for obj in source["objects"]}
            receipts = {}
            for path in runtime_receipts(self.root).glob("*/*.json"):
                try:
                    entry = json.loads(path.read_text())
                    receipts[entry["path"], entry["mtime_ns"], entry["bytes"]] = entry
                except (OSError, ValueError, KeyError):
                    continue
            files, entries, formats, groups = [], {}, Counter(), {}
            for folder, _dirs, names in os.walk(self.raw):
                for name in names:
                    if name.endswith((".part", ".tmp", ".lock")) or name in {".DS_Store", "Thumbs.db", "desktop.ini"}:
                        continue
                    path = Path(folder) / name
                    if path.is_symlink() or not path.is_file():
                        continue
                    try:
                        info = path.stat()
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
                    group, version = planned.get(rel, (self._fallback_family(path.relative_to(self.raw)), None))
                    source_id = entry.get("source_id") or group
                    item = {"path": path.relative_to(self.raw).as_posix(), "bytes": info.st_size,
                            "mtime_ns": info.st_mtime_ns, "source_id": source_id,
                            "version": entry.get("version") or version, "upstream": entry.get("upstream"),
                            "format": self._format(path),
                            "status": "verified" if receipt else "historical" if frozen else "unverified"}
                    files.append(item)
                    if receipt and receipt.get("display"):
                        entries[item["path"]] = receipt
                    stat = groups.setdefault(source_id, {"name": source_id, "files": 0, "bytes": 0, "verified": 0})
                    stat["files"] += 1
                    stat["bytes"] += info.st_size
                    stat["verified"] += receipt is not None
                    formats[item["format"]] += 1
            self._preview = entries
            self.files = sorted(files, key=lambda entry: entry["path"])
            self.total_bytes = sum(item["bytes"] for item in files)
            self.groups = dict(sorted(groups.items(), key=lambda kv: kv[1]["bytes"], reverse=True))
            self.formats = formats.most_common()
            self.file_states = {f"data/raw/{item['path']}": item["status"] for item in files}

    @staticmethod
    def _format(path: Path) -> str:
        if path.suffix.lower() in {".gz", ".bz2", ".xz"}:
            return "".join(path.suffixes[-2:]).lower()
        return path.suffix.lower() or "无扩展名"

    @staticmethod
    def _fallback_family(path: Path) -> str:
        parts = path.parts
        if len(parts) > 1 and parts[0] in {"external", "pipeline-download"}:
            return parts[1]
        return parts[0] if len(parts) > 1 else "__ROOT__"

    def page(self, prefix: str, query: str, offset: int, limit: int, source: str = "") -> dict:
        prefix = prefix.strip("/")
        needle = query.strip().lower()
        items = self.files
        if prefix == "__ROOT__":
            items = [item for item in items if "/" not in item["path"]]
        elif prefix:
            base = prefix.rstrip("/") + "/"
            items = [item for item in items if item["path"].startswith(base)]
        if source:
            items = [item for item in items if item["source_id"] == source]
        if needle:
            items = [item for item in items if needle in item["path"].lower()]
        total = len(items)
        selected = items[offset:offset + limit]
        return {"total": total, "offset": offset, "limit": limit, "items": selected}

    def preview(self, rel: str) -> dict:
        path = raw_path(self.root, "data/raw/" + rel)
        stat = path.stat()
        entry = self._preview.get(rel)
        if not entry:
            raise ValueError("此对象尚无获准的本机原文预览，文件表可查看元数据。")
        if (entry["bytes"], entry["mtime_ns"]) != (stat.st_size, stat.st_mtime_ns):
            raise ValueError("原件与本机冻结登记不一致。")
        if stat.st_size > _MAX_PREVIEW_FILE:
            raise ValueError("文件过大，仅支持浏览 4MB 以内的文本原文。")
        if path.suffix.lower() not in _TEXT_SUFFIXES:
            raise ValueError("该文件不是可预览的文本格式。")
        with path.open("rb") as handle:
            body = handle.read(_PREVIEW_BYTES)
        if file_hash(path) != entry["sha256"] or path.stat().st_mtime_ns != stat.st_mtime_ns:
            raise ValueError("原件内容已变化。")
        return {"path": rel, "bytes": stat.st_size,
                "truncated": len(body) == _PREVIEW_BYTES or stat.st_size > _PREVIEW_BYTES,
                "text": body.decode("utf-8", errors="replace")}


DEFENSE_PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>开题答辩总览 · RAED-AgriTrust-SLM</title>
<style>
:root{--bg:#f5f7f6;--card:#fff;--ink:#17241f;--muted:#65756e;--line:#dce4df;--green:#236b56;--soft:#eaf2ee;--warn:#8a5a00;--warnbg:#fff7e6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.7 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
header{background:var(--green);color:#fff;padding:22px 32px}header h1{margin:0;font-size:22px;font-weight:600}header p{margin:4px 0 0;opacity:.88}header nav{margin-top:10px;display:flex;gap:16px}header nav a{color:#fff;text-decoration:none;font-size:13px;opacity:.85;border-bottom:1px solid transparent}header nav a:hover{opacity:1;border-color:#fff}
main{max-width:1180px;margin:0 auto;padding:24px 32px 64px}.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-bottom:18px}
.card,.sec{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px}.card b{display:block;font-size:24px;font-weight:600;color:var(--green)}.card span{color:var(--muted)}
.sec{margin-bottom:18px}h2{margin:0 0 12px;font-size:16px;font-weight:600}h3{margin:18px 0 8px;font-size:14px;color:var(--green)}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{color:var(--muted);font-weight:500;white-space:nowrap}
.note{background:var(--warnbg);border:1px solid #f0dcae;color:var(--warn);border-radius:10px;padding:12px 14px;margin-bottom:18px}
code{background:var(--soft);border-radius:4px;padding:1px 5px;color:var(--green)}pre{white-space:pre-wrap;word-break:break-word;background:#f7faf8;border:1px solid var(--line);border-radius:8px;padding:12px;font-size:12px}
.tag{display:inline-block;background:var(--soft);color:var(--green);border-radius:999px;padding:2px 9px;font-size:12px;margin-right:6px}
ul,ol{padding-left:22px;margin:8px 0}a{color:var(--green)}.muted{color:var(--muted)}
@media(max-width:900px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}main{padding:18px}header{padding:18px}}
</style></head><body>
<header><h1>开题答辩 · 研究与系统总览</h1><p>RAED-AgriTrust-SLM：可追溯农业知识库与可信咨询小模型的数据基础</p><nav><a href="/">原始数据</a><a href="/defense">答辩总览</a></nav></header>
<main>
<div class="note"><b>口径说明：</b>本页的“历史盘点”数字来自仓库已提交文档，是当前本机加工数据清理前的记录；现场可用数据以 <code>/api/info</code> 和 <code>data/raw</code> 实测为准。正式 R1–R4 验收均未完成，不能把历史机器口径当作合格结论。</div>
<div class="cards">
<div class="card"><span>本机原始文件</span><b>__FILE_COUNT__</b></div>
<div class="card"><span>本机原始字节</span><b>__RAW_BYTES__</b></div>
<div class="card"><span>来源组</span><b>__GROUP_COUNT__</b></div>
<div class="card"><span>可下载采集对象</span><b>__OBJECT_COUNT__</b></div>
</div>
<section class="sec"><h2>1. 研究目标与当前状态</h2>
<table><tr><th>编号</th><th>任务书目标</th><th>当前状态</th></tr>__REQUIREMENTS__</table></section>
<section class="sec"><h2>2. 数据基础：历史盘点规模</h2>
<p>2026-12-10 物理基线 __BASELINE__。文件数包含原始取得的页面、元数据、归档、展开成员和本地证据附件。</p>
<p>2026-12-04 冻结候选快照 <code>unified-candidates-57d39633c8caa4e7755b</code>，12 月 7 日复核。R1 1,992 条、R2 1,046 条、R3 3,730 条、R4 545 道，含 143 道历史农药题。均为候选快照计数。</p>
<p>2026-11-03 的 1,011,524 条为 41 批工程片段快照。2026-11-05 的 802,956 条资格行中，682,513 条通过当时的机器规则，正式资格仍需实质审核。</p>
</section>
<section class="sec"><h2>3. 技术路线</h2>
<ol>
<li><b>官方/公开来源优先采集</b>：AGRIS ODS、PMC、ILRI/CGSPACE、World Bank、GOV.UK、FAOSTAT、Wikipedia、HSE 等；保留许可、版本与哈希链路。</li>
<li><b>18 阶段统一流水线</b>：清洗、资格、用途隔离、去重、切块、索引、送审、评测导出，每轮保留 run_id 与 manifest，fail-closed 可追溯。</li>
<li><b>检索与生成</b>：结构感知切分 → BGE-M3 dense 与中文 BM25 混合召回 → RRF 融合 → reranker → 教师证据约束生成 → 三重过滤 → ≤14B 学生 SFT。</li>
<li><b>独立评测</b>：事实/实体、数值/单位、适用条件/时效、证据/引用至少四维；农药剂量与安全为其中子集，需金标与复核。</li>
</ol>
<p class="muted">详细流程见 <a href="https://github.com/12334rrr/RAED-AgriTrust-SLM/blob/main/docs/data/continuous-preparation-pipeline.zh-CN.md">continuous-preparation-pipeline.zh-CN.md</a> 与 <code>docs/research/2026-10-05-rag-research.md</code>。</p>
</section>
<section class="sec"><h2>4. 现场演示</h2>
<ol><li><a href="/#download">前往下载区</a>，选择小型样例。</li>
<li>查看校验状态、相对路径与 SHA-256。</li>
<li>点击落盘原件，核对来源、统计更新与原文。历史登记页仅供来源核验，现行农药建议需另核有效登记。</li></ol>
</section>
</main></body></html>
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
    ]
    requirements = index.root / "docs/requirements.md"
    rows = []
    if requirements.is_file():
        for line in requirements.read_text().splitlines():
            cols = [part.strip() for part in line.strip("|").split("|")]
            if len(cols) >= 3 and cols[0] in {f"R{i}" for i in range(1, 8)}:
                row = [cols[0], cols[1], statuses[int(cols[0][1:]) - 1]]
                rows.append("<tr>" + "".join(f"<td>{html.escape(value)}</td>" for value in row) + "</tr>")
    if not rows:
        rows = ['<tr><td>R1–R7</td><td colspan="2">请查阅 docs/requirements.md</td></tr>']
    baseline = coverage(index.root)
    physical = f"{baseline.get('baseline_files', 0):,} 个文件 / {baseline.get('baseline_bytes', 0):,} B"
    page = (DEFENSE_PAGE
            .replace("__REQUIREMENTS__", "".join(rows))
            .replace("__BASELINE__", physical)
            .replace("__FILE_COUNT__", f"{len(index.files):,}")
            .replace("__RAW_BYTES__", _fmt_bytes(index.total_bytes))
            .replace("__GROUP_COUNT__", str(len(index.groups)))
            .replace("__OBJECT_COUNT__", str(object_count)))
    return page.encode("utf-8")


PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>原始数据观测台 · RAED-AgriTrust-SLM</title>
<style>
:root{--bg:#f5f7f6;--card:#fff;--ink:#17241f;--muted:#65756e;--line:#dce4df;--green:#236b56;--soft:#eaf2ee}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
header{background:var(--green);color:#fff;padding:22px 32px}header h1{margin:0;font-size:22px;font-weight:600}header p{margin:4px 0 0;opacity:.85}header nav{margin-top:10px;display:flex;gap:16px}header nav a{color:#fff;text-decoration:none;font-size:13px;opacity:.85;border-bottom:1px solid transparent;padding-bottom:2px}header nav a:hover{opacity:1;border-color:#fff}
main{max-width:1240px;margin:0 auto;padding:24px 32px 64px}.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-bottom:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}.card b{display:block;font-size:24px;font-weight:600;color:var(--green)}.card span{color:var(--muted)}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:18px}h2{margin:0 0 12px;font-size:16px;font-weight:600}
table{width:100%;border-collapse:collapse}th,td{overflow-wrap:anywhere;padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{color:var(--muted);font-weight:500}
.bar{height:6px;border-radius:4px;background:var(--soft);overflow:hidden}.bar i{display:block;height:100%;background:var(--green)}
button,select,input{font:inherit;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:#fff;color:var(--ink)}button{cursor:pointer;background:var(--green);color:#fff;border-color:var(--green)}
button.ghost{background:#fff;color:var(--green)}.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px}.muted{color:var(--muted)}
pre{white-space:pre-wrap;word-break:break-word;max-height:420px;overflow:auto;background:#f7faf8;border:1px solid var(--line);border-radius:8px;padding:12px;font-size:12px}
.grid{display:grid;grid-template-columns:1.2fr .8fr;gap:18px}.row{cursor:pointer}.row:hover{background:var(--soft)}
.pill{display:inline-block;background:var(--soft);color:var(--green);border-radius:999px;padding:2px 8px;font-size:12px}
@media(max-width:900px){.cards,.grid{grid-template-columns:1fr}main{padding:18px}header{padding:18px}}
</style></head><body>
<header><h1>原始数据观测台</h1><p>查看本机原件与校验状态，从登记来源获取冻结版本。</p><nav><a href="/">原始数据</a><a href="/defense">开题答辩总览</a></nav></header>
<main>
<div class="cards"><div class="card"><span>原始文件</span><b id="fileCount">—</b></div><div class="card"><span>原始总字节</span><b id="totalBytes">—</b></div><div class="card"><span>来源组</span><b id="groupCount">—</b></div></div>
<section><h2>原始数据来源分布</h2><div id="groups">正在读取…</div><details><summary>格式分布</summary><div id="formats"></div></details></section>
<section><h2>原始文件浏览</h2><div class="toolbar"><select id="prefix"><option value="">全部文件</option></select><input id="query" placeholder="按路径搜索" size="28"><button id="search">搜索</button><button class="ghost" id="prev">上一页</button><span id="pageInfo" class="muted"></span><button class="ghost" id="next">下一页</button></div><div id="files">正在读取…</div></section>
<section><h2>原文预览 <span id="previewPath" class="pill">未选择</span></h2><pre id="preview">点击上表中的文本文件进行预览。</pre></section>
<section id="download"><h2>从原始 HTTPS 源下载</h2><p class="muted">这里调用项目自身的采集流水线；不经过看板数据库，不导出加工数据。命令行可用 <code>scripts/download_pipeline_source.py</code> 下载并自动校验。</p><div class="toolbar"><button id="restore">恢复全部原始数据</button><button class="ghost" id="refresh">刷新本机库存</button></div>
<p id="coverage"></p><details><summary>冻结基线与来源缺口</summary><div id="coverageTable"></div></details>
<div id="sources">正在读取…</div><h3>下载任务</h3><div id="jobs" aria-live="polite"></div></section>
</main>
<script src="/assets/raw-recovery.js" defer></script></body></html>"""


def handler_for(index: RawIndex, jobs: PipelineDownloadManager):
    class RawHandler(BaseHTTPRequestHandler):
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
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'self'; "
                             "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                             "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def send_json(self, value, status: int = 200):
            self.send_bytes(_json_bytes(value), "application/json; charset=utf-8", status)

        def arg(self, query: dict, name: str, default: str = "") -> str:
            values = query.get(name, [default])
            if len(values) != 1 or len(values[0]) > 300:
                raise ValueError("参数不合法。")
            return values[0]

        def do_GET(self):
            if not self.authorized():
                return
            parsed = urlsplit(self.path)
            if parsed.path in ("/", "/raw"):
                index.refresh()
                self.send_bytes(PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if parsed.path == "/defense":
                index.refresh()
                self.send_bytes(defense_page(index, jobs), "text/html; charset=utf-8")
                return
            if parsed.path == "/assets/raw-recovery.js":
                asset = Path(__file__).parent / "static/raw-recovery.js"
                self.send_bytes(asset.read_bytes(), "text/javascript; charset=utf-8")
                return
            if not parsed.path.startswith("/api/"):
                self.send_json({"error": "没有这个页面。"}, 404)
                return
            query = parse_qs(parsed.query, keep_blank_values=True)
            try:
                if parsed.path == "/api/info":
                    result = {"app": "raed-agritrust-raw-only", "mode": "raw-only",
                              "root": str(index.root), "raw": str(index.raw),
                              "files": len(index.files), "bytes": index.total_bytes,
                              "groups": len(index.groups)}
                elif parsed.path == "/api/raw/overview":
                    result = {"schema": "raw-overview-v1", "files": len(index.files),
                              "bytes": index.total_bytes, "groups": index.groups, "formats": index.formats}
                elif parsed.path == "/api/raw/files":
                    prefix = self.arg(query, "prefix")
                    text = self.arg(query, "q")
                    offset = int(self.arg(query, "offset", "0"))
                    limit = int(self.arg(query, "limit", str(_PAGE)))
                    if offset < 0 or not 1 <= limit <= _MAX_PAGE:
                        raise ValueError("分页参数超出范围。")
                    result = index.page(prefix, text, offset, limit, self.arg(query, "source"))
                elif parsed.path == "/api/raw/preview":
                    result = index.preview(self.arg(query, "path"))
                elif parsed.path == "/api/pipeline-download/sources":
                    result = jobs.sources()
                    file_states = index.file_states
                    for source in result["items"]:
                        source["verified"] = sum(file_states.get(obj["path"]) == "verified"
                                                 for obj in source["objects"])
                        source["missing"] = sum(obj["path"] not in file_states for obj in source["objects"])
                elif parsed.path == "/api/raw/restore":
                    result = restore_summary(index.root)
                elif parsed.path == "/api/pipeline-download/status":
                    result = jobs.status(self.arg(query, "job"))
                elif parsed.path == "/api/pipeline-download/jobs":
                    result = {"jobs": jobs.jobs()}
                else:
                    self.send_json({"error": "没有这个接口。"}, 404)
                    return
                self.send_json(result)
            except (ValueError, FileNotFoundError) as error:
                self.send_json({"error": str(error)}, 400)
            except OSError:
                self.send_json({"error": "本地原始文件不可读取。"}, 503)

        def do_POST(self):
            if not self.authorized():
                return
            parsed = urlsplit(self.path)
            if not parsed.path.startswith("/api/pipeline-download/"):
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
                if not isinstance(body, dict):
                    raise ValueError("请求必须是 JSON 对象。")
                if parsed.path == "/api/pipeline-download/refresh":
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


def serve_raw(root: Path, port: int):
    index = RawIndex(root)
    jobs = PipelineDownloadManager(index.root)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler_for(index, jobs))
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
