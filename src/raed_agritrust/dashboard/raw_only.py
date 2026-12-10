"""Raw-only loopback viewer: browse data/raw without derived artifacts."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .pipeline_download import PipelineDownloadError, PipelineDownloadManager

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
        if not self.raw.is_dir():
            raise FileNotFoundError("data/raw 不存在，无法启动原始数据看板。")
        self.files: list[dict] = []
        for folder, _dirs, names in os.walk(self.raw):
            for name in names:
                path = Path(folder) / name
                try:
                    stat = path.stat()
                except OSError:
                    continue
                try:
                    rel = path.relative_to(self.raw).as_posix()
                except ValueError:
                    continue
                self.files.append({"path": rel, "bytes": stat.st_size,
                                   "mtime_ns": stat.st_mtime_ns})
        self.files.sort(key=lambda item: item["path"])
        self.total_bytes = sum(item["bytes"] for item in self.files)
        self.groups = self._build_groups()

    def _build_groups(self) -> dict:
        groups: dict[str, dict] = {}
        for item in self.files:
            rel = item["path"]
            key = rel.split("/", 1)[0] if "/" in rel else "__ROOT__"
            entry = groups.setdefault(key, {"name": key, "files": 0, "bytes": 0})
            entry["files"] += 1
            entry["bytes"] += item["bytes"]
        return dict(sorted(groups.items(), key=lambda kv: kv[1]["bytes"], reverse=True))

    def page(self, prefix: str, query: str, offset: int, limit: int) -> dict:
        prefix = prefix.strip("/")
        needle = query.strip().lower()
        items = self.files
        if prefix == "__ROOT__":
            items = [item for item in items if "/" not in item["path"]]
        elif prefix:
            base = prefix.rstrip("/") + "/"
            items = [item for item in items if item["path"].startswith(base)]
        if needle:
            items = [item for item in items if needle in item["path"].lower()]
        total = len(items)
        selected = items[offset:offset + limit]
        return {"total": total, "offset": offset, "limit": limit, "items": selected}

    def preview(self, rel: str) -> dict:
        rel = unquote(rel).strip()
        if not rel or rel.startswith("/") or "\\" in rel or ".." in rel.split("/"):
            raise ValueError("文件路径不合法。")
        path = (self.raw / rel).resolve()
        if not path.is_relative_to(self.raw):
            raise ValueError("文件路径不在原始数据目录内。")
        if not path.is_file():
            raise FileNotFoundError("原始文件不存在。")
        stat = path.stat()
        if stat.st_size > _MAX_PREVIEW_FILE:
            raise ValueError("文件过大，仅支持浏览 4MB 以内的文本原文。")
        if path.suffix.lower() not in _TEXT_SUFFIXES:
            raise ValueError("该文件不是可预览的文本格式。")
        with path.open("rb") as handle:
            body = handle.read(_PREVIEW_BYTES)
        return {"path": rel, "bytes": stat.st_size,
                "truncated": len(body) == _PREVIEW_BYTES or stat.st_size > _PREVIEW_BYTES,
                "text": body.decode("utf-8", errors="replace")}


PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>原始数据观测台 · RAED-AgriTrust-SLM</title>
<style>
:root{--bg:#f5f7f6;--card:#fff;--ink:#17241f;--muted:#65756e;--line:#dce4df;--green:#236b56;--soft:#eaf2ee}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
header{background:var(--green);color:#fff;padding:22px 32px}header h1{margin:0;font-size:22px;font-weight:600}header p{margin:4px 0 0;opacity:.85}
main{max-width:1240px;margin:0 auto;padding:24px 32px 64px}.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-bottom:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}.card b{display:block;font-size:24px;font-weight:600;color:var(--green)}.card span{color:var(--muted)}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:18px}h2{margin:0 0 12px;font-size:16px;font-weight:600}
table{width:100%;border-collapse:collapse}th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{color:var(--muted);font-weight:500}
.bar{height:6px;border-radius:4px;background:var(--soft);overflow:hidden}.bar i{display:block;height:100%;background:var(--green)}
button,select,input{font:inherit;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:#fff;color:var(--ink)}button{cursor:pointer;background:var(--green);color:#fff;border-color:var(--green)}
button.ghost{background:#fff;color:var(--green)}.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px}.muted{color:var(--muted)}
pre{white-space:pre-wrap;word-break:break-word;max-height:420px;overflow:auto;background:#f7faf8;border:1px solid var(--line);border-radius:8px;padding:12px;font-size:12px}
.grid{display:grid;grid-template-columns:1.2fr .8fr;gap:18px}.row{cursor:pointer}.row:hover{background:var(--soft)}
.pill{display:inline-block;background:var(--soft);color:var(--green);border-radius:999px;padding:2px 8px;font-size:12px}
@media(max-width:900px){.cards,.grid{grid-template-columns:1fr}main{padding:18px}header{padding:18px}}
</style></head><body>
<header><h1>原始数据观测台</h1><p>只读浏览 data/raw；加工数据已移除，采集与加工代码保留在仓库中。</p></header>
<main>
<div class="cards"><div class="card"><span>原始文件</span><b id="fileCount">—</b></div><div class="card"><span>原始总字节</span><b id="totalBytes">—</b></div><div class="card"><span>顶层来源/目录</span><b id="groupCount">—</b></div></div>
<section><h2>原始数据来源分布</h2><div id="groups">正在读取…</div></section>
<section><h2>原始文件浏览</h2><div class="toolbar"><select id="prefix"><option value="">全部文件</option></select><input id="query" placeholder="按路径搜索" size="28"><button id="search">搜索</button><button class="ghost" id="prev">上一页</button><span id="pageInfo" class="muted"></span><button class="ghost" id="next">下一页</button></div><div id="files">正在读取…</div></section>
<section><h2>原文预览 <span id="previewPath" class="pill">未选择</span></h2><pre id="preview">点击上表中的文本文件进行预览。</pre></section>
<section id="download"><h2>从原始 HTTPS 源下载</h2><p class="muted">这里调用项目自身的采集流水线；不经过看板数据库，不导出加工数据。命令行可用 <code>scripts/download_pipeline_source.py</code> 下载并自动校验。</p><div id="sources">正在读取…</div></section>
</main>
<script>
const fmt = n => n >= 1024**3 ? (n/1024**3).toFixed(2)+' G' : n >= 1024**2 ? (n/1024**2).toFixed(1)+' M' : n >= 1024 ? (n/1024).toFixed(1)+' K' : n+' B';
let state={prefix:'',query:'',offset:0,limit:50};
const $=id=>document.getElementById(id);
async function api(path,opts){const r=await fetch(path,opts);const d=await r.json();if(!r.ok||d.error)throw new Error(d.error||'请求失败');return d}
async function loadInfo(){const d=await api('/api/info');$('fileCount').textContent=d.files.toLocaleString();$('totalBytes').textContent=fmt(d.bytes);$('groupCount').textContent=d.groups}
async function loadGroups(){const d=await api('/api/raw/overview');const sel=$('prefix');sel.innerHTML='<option value="">全部文件</option>'+Object.values(d.groups).map(g=>{const v=g.name==='__ROOT__'?'__ROOT__':g.name;const n=g.name==='__ROOT__'?'根目录文件':g.name;return '<option value="'+v+'">'+n+' ('+g.files+')</option>'}).join('');const max=Math.max(...Object.values(d.groups).map(g=>g.bytes),1);$('groups').innerHTML='<table><tr><th>来源/目录</th><th>文件数</th><th>字节</th><th style="width:36%">占比</th></tr>'+Object.values(d.groups).map(g=>{const n=g.name==='__ROOT__'?'根目录文件':g.name;return '<tr><td>'+n+'</td><td>'+g.files.toLocaleString()+'</td><td>'+fmt(g.bytes)+'</td><td><div class="bar"><i style="width:'+(100*g.bytes/max).toFixed(1)+'%"></i></div></td></tr>'}).join('')+'</table>'}
async function loadFiles(){const q=new URLSearchParams({prefix:state.prefix,q:state.query,offset:state.offset,limit:state.limit});const d=await api('/api/raw/files?'+q);$('pageInfo').textContent=(d.total?state.offset+1:0)+'–'+Math.min(state.offset+d.limit,d.total)+' / '+d.total.toLocaleString();$('files').innerHTML='<table><tr><th>相对路径</th><th>大小</th><th>修改时间</th></tr>'+d.items.map(f=>'<tr class="row" data-path="'+encodeURIComponent(f.path)+'"><td>'+f.path+'</td><td>'+fmt(f.bytes)+'</td><td>'+new Date(f.mtime_ns/1e6).toLocaleString()+'</td></tr>').join('')+'</table>';document.querySelectorAll('.row').forEach(tr=>tr.onclick=()=>preview(tr.dataset.path))}
async function preview(path){try{const d=await api('/api/raw/preview?path='+path);$('previewPath').textContent=d.path;$('preview').textContent=d.text+(d.truncated?'\\n\\n[… 仅显示前 64KB …]':'')}catch(e){$('previewPath').textContent='预览失败';$('preview').textContent=e.message}}
async function loadSources(){try{const d=await api('/api/pipeline-download/sources');$('sources').innerHTML='<table><tr><th>来源 ID</th><th>对象数</th><th>主机</th><th>操作</th></tr>'+d.items.map(s=>'<tr><td>'+s.id+'</td><td>'+s.object_count+'</td><td>'+(s.hosts||[]).join(', ')+'</td><td><button data-source="'+s.id+'">下载全部</button></td></tr>').join('')+'</table>';document.querySelectorAll('[data-source]').forEach(b=>b.onclick=()=>start(b.dataset.source))}catch(e){$('sources').textContent=e.message}}
async function start(source){const d=await api('/api/pipeline-download/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source_id:source})});$('sources').insertAdjacentHTML('afterbegin','<p class="pill">任务 '+d.job_id+' 已提交</p>');poll(d.job_id)}
async function poll(id){try{const d=await api('/api/pipeline-download/status?job='+encodeURIComponent(id));if(d.status==='completed'||d.status==='failed'||d.status==='cancelled'){$('previewPath').textContent='任务 '+id;$('preview').textContent=JSON.stringify(d,null,2);return}setTimeout(()=>poll(id),1500)}catch(e){$('preview').textContent=e.message}}
$('prefix').onchange=e=>{state.prefix=e.target.value;state.offset=0;loadFiles()};$('search').onclick=()=>{state.query=$('query').value;state.offset=0;loadFiles()};$('prev').onclick=()=>{state.offset=Math.max(0,state.offset-state.limit);loadFiles()};$('next').onclick=()=>{state.offset+=state.limit;loadFiles()};
Promise.all([loadInfo(),loadGroups(),loadFiles(),loadSources()]).catch(e=>{$('groups').textContent=e.message});
</script></body></html>"""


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
                             "default-src 'self'; script-src 'self' 'unsafe-inline'; "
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
                self.send_bytes(PAGE.encode("utf-8"), "text/html; charset=utf-8")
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
                              "bytes": index.total_bytes, "groups": index.groups}
                elif parsed.path == "/api/raw/files":
                    prefix = self.arg(query, "prefix")
                    text = self.arg(query, "q")
                    offset = int(self.arg(query, "offset", "0"))
                    limit = int(self.arg(query, "limit", str(_PAGE)))
                    if offset < 0 or not 1 <= limit <= _MAX_PAGE:
                        raise ValueError("分页参数超出范围。")
                    result = index.page(prefix, text, offset, limit)
                elif parsed.path == "/api/raw/preview":
                    result = index.preview(self.arg(query, "path"))
                elif parsed.path == "/api/pipeline-download/sources":
                    from .pipeline_download import catalog
                    result = catalog(index.root)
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
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError as error:
                    raise ValueError("请求长度无效。") from error
                if not 1 <= length <= 4096:
                    raise ValueError("请求体为空或过大。")
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("请求必须是 JSON 对象。")
                if parsed.path == "/api/pipeline-download/start":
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
    print(f"只读目录：{index.raw}；{len(index.files)} 个文件，{index.total_bytes} 字节。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
