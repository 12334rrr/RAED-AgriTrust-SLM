"""Loopback-only HTTP server; no external service or runtime CDN is used."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import zlib
from urllib.parse import parse_qs, urlsplit

from .data import DashboardError, Snapshot, load_json
from .pipeline_download import PipelineDownloadError, PipelineDownloadManager
from .qualification import QualificationView
from .release import ReleaseView
from .pilot import PAGES as PILOT_PAGES

STATIC = Path(__file__).parent / "static"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/research": ("index.html", "text/html; charset=utf-8"),
          "/library": ("library.html", "text/html; charset=utf-8"),
          "/library.js": ("library.js", "text/javascript; charset=utf-8"),
          "/library.css": ("library.css", "text/css; charset=utf-8"),
          "/quality-data": ("quality-data.html", "text/html; charset=utf-8"),
          "/quality-data.js": ("quality-data.js", "text/javascript; charset=utf-8"),
          "/quality-data.css": ("quality-data.css", "text/css; charset=utf-8"),
          "/training-data": ("training-data.html", "text/html; charset=utf-8"),
          "/training-data.js": ("training-data.js", "text/javascript; charset=utf-8"),
          "/training-data.css": ("training-data.css", "text/css; charset=utf-8"),
          "/text-training": ("text-training.html", "text/html; charset=utf-8"),
          "/text-training.js": ("text-training.js", "text/javascript; charset=utf-8"),
          "/data-foundation": ("data-foundation.html", "text/html; charset=utf-8"),
          "/data-foundation.js": ("data-foundation.js", "text/javascript; charset=utf-8"),
          "/r1-qualification": ("r1-qualification.html", "text/html; charset=utf-8"),
          "/r1-qualification.js": ("r1-qualification.js", "text/javascript; charset=utf-8"),
          "/expert-review": ("expert-review.html", "text/html; charset=utf-8"),
          "/expert-review.js": ("expert-review.js", "text/javascript; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/charts.mjs": ("charts.mjs", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/workspace-tool.css": ("workspace-tool.css", "text/css; charset=utf-8"),
          "/qualification": ("qualification.html", "text/html; charset=utf-8"),
          "/acquisition.js": ("acquisition.js", "text/javascript; charset=utf-8"),
          "/download": ("index.html", "text/html; charset=utf-8"),
          "/download.js": ("download.js", "text/javascript; charset=utf-8"),
          "/design.css": ("design.css", "text/css; charset=utf-8"),
          "/shell.js": ("shell.js", "text/javascript; charset=utf-8"),
          "/tool-shell.js": ("tool-shell.js", "text/javascript; charset=utf-8"),
          "/qualification.js": ("qualification.js", "text/javascript; charset=utf-8"),
          "/media.js": ("media.js", "text/javascript; charset=utf-8"),
          "/icon-sprite.svg": ("icon-sprite.svg", "image/svg+xml"),
          "/download.css": ("download.css", "text/css; charset=utf-8"),
          "/vendor/echarts.min.js": ("vendor/echarts.min.js", "text/javascript; charset=utf-8")}

ASSETS.update({path: ASSETS["/"] for path in (*PILOT_PAGES, "/defense")})
ASSETS.update({
    "/pilot.js": ("pilot.js", "text/javascript; charset=utf-8"),
    "/pilot-charts.js": ("pilot-charts.js", "text/javascript; charset=utf-8"),
    "/pilot.css": ("pilot.css", "text/css; charset=utf-8"),
})

_WORKSPACE_TOOLS = (
    "/library", "/download", "/qualification", "/quality-data", "/data-foundation",
    "/r1-qualification", "/expert-review", "/training-data", "/text-training",
)


def historical_charts(root: Path) -> dict:
    run_id = "rebuild-20261020-01-full"
    reports = root / "docs/research"
    audit = load_json(reports / "2026-10-20-full-unification-completion-audit.json")
    summary = load_json(reports / "full-unification" / run_id / "reviewed-summary.json")
    if (audit.get("run_id") != run_id or audit.get("all_reconciliations_passed") is not True
            or audit.get("config_sha256") != summary.get("config_sha256")
            or audit.get("input_sha256") != summary.get("input_manifest_sha256")
            or audit.get("input_terminal_states") != summary.get("validation", {}).get("input_terminal_states")):
        raise DashboardError("历史报告与审核汇总不匹配。")
    invocation = audit["resources"]["final_invocation"]
    finished_at = invocation["finished_at"]
    return {"run_id": run_id, "run": {"client_date": finished_at[:10], "finished_at": finished_at},
            "summary": summary, "audit": {"split_family_distribution": audit["split_family_distribution"],
                                           "final_storage": audit["resources"]["final_storage"],
                                           "resources": {"final_invocation": {"started_at": invocation["started_at"],
                                                                              "finished_at": finished_at}}}}


_SNAPSHOT_APIS = {
    "/api/summary", "/api/status", "/api/records", "/api/samples",
    "/api/raw-files", "/api/raw-page", "/api/record", "/api/preview",
}


def snapshot_capability(snapshot: Snapshot | None) -> dict:
    if snapshot is not None:
        return {"status": "ready", "run_id": snapshot.run_id}
    return {
        "status": "not_mounted", "code": "SNAPSHOT_NOT_MOUNTED", "retryable": True,
        "action": "挂载通过核验的本机加工快照后重新检查",
    }


def handler_for(snapshot: Snapshot | None, *, root: Path | None = None,
                pipeline_jobs: PipelineDownloadManager | None = None, index_path: str = "/"):
    if snapshot is not None:
        root = snapshot.root
    if root is None:
        raise ValueError("缺少本机研究目录。")
    qualification = QualificationView(root)
    release = ReleaseView(root)
    if pipeline_jobs is None:
        pipeline_jobs = PipelineDownloadManager(root)
    class Handler(BaseHTTPRequestHandler):
        server_version = "AgriTrustLocal/1"

        def authorized(self):
            allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            if self.headers.get("Host", "") not in allowed:
                self.send_json({"error": "仅支持本机访问。"}, 403)
                return False
            origin = self.headers.get("Origin")
            if origin and origin not in {"http://" + host for host in allowed}:
                self.send_json({"error": "不接受其他站点读取本地数据。"}, 403)
                return False
            return True

        def read_json_body(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise DashboardError("请求长度无效。")
            if length <= 0 or length > 4096:
                raise DashboardError("请求体过大或为空。")
            raw = self.rfile.read(length)
            value = json.loads(raw.decode("utf-8"))
            if not isinstance(value, dict):
                raise DashboardError("请求必须是 JSON 对象。")
            return value

        def send_bytes(self, body: bytes, content_type: str, status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if self.path.startswith("/api/") else "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            ancestors = "'self'" if getattr(self, "_workspace_tool", False) else "'none'"
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors " + ancestors)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def send_json(self, value, status=200):
            self.send_bytes(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8"), "application/json; charset=utf-8", status)

        def send_file(self, path, content_type):
            # Large training exports stream from disk; never read_bytes().
            with path.open('rb') as source:
                self.send_response(200)
                self.send_header('Content-Type', content_type)
                self.send_header('Content-Length', str(path.stat().st_size))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.end_headers()
                try:
                    while block := source.read(1024*1024): self.wfile.write(block)
                except (BrokenPipeError,ConnectionResetError): pass

        def send_download(self, path, filename, limit=0):
            """Stream a frozen export as an attachment. limit<=0 means full file; never loads it whole."""
            from ..dashboard.download_center import iter_lines
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            try:
                for block in iter_lines(path, limit):
                    self.wfile.write(block)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            if not self.authorized():
                return
            parsed = urlsplit(self.path)
            if parsed.path == '/acquisition':
                self.send_response(302)
                self.send_header('Location', index_path + '#acquisition')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            asset = "/" if parsed.path == index_path else parsed.path
            if asset in ASSETS:
                filename, content_type = ASSETS[asset]
                body = (STATIC / filename).read_bytes()
                if filename == "index.html":
                    body = body.replace(b"<!-- DOWNLOAD_CONTENT -->", (STATIC / "download.html").read_bytes(), 1)
                if asset in _WORKSPACE_TOOLS and asset != "/download" and parse_qs(parsed.query).get("workspace") == ["1"]:
                    page = body.decode("utf-8").replace('<body>', '<body class="in-workspace">', 1)
                    page = page.replace('</head>', '<link rel="stylesheet" href="/workspace-tool.css"></head>', 1)
                    for tool in _WORKSPACE_TOOLS:
                        page = page.replace(f'href="{tool}"', f'href="/#workbench{tool}" target="_top"')
                    page = page.replace('href="/"', 'href="/" target="_top"')
                    body = page.encode("utf-8")
                    self._workspace_tool = True
                try:
                    self.send_bytes(body, content_type)
                finally:
                    self._workspace_tool = False
                return
            if not parsed.path.startswith("/api/"):
                self.send_bytes((STATIC / "not-found.html").read_bytes(), "text/html; charset=utf-8", 404)
                return
            if snapshot is None and parsed.path in _SNAPSHOT_APIS:
                self.send_json({"error": "本机尚未挂载通过核验的加工快照。"}, 503)
                return
            query = parse_qs(parsed.query, keep_blank_values=True)
            def arg(name, default=""):
                if len(query.get(name, [])) > 1:
                    raise DashboardError("参数不能重复。")
                value = query.get(name, [default])[0]
                if len(str(value)) > 120:
                    raise DashboardError("参数过长。")
                return value
            try:
                if parsed.path == "/api/info":
                    result = {"app": "raed-data-dashboard", "run_id": snapshot.run_id if snapshot is not None else None, "root": str(root)}
                elif parsed.path == "/api/capabilities":
                    result = {"snapshot": snapshot_capability(snapshot)}
                elif parsed.path == "/api/pipeline-download/sources":
                    result = pipeline_jobs.sources()
                elif parsed.path == "/api/pipeline-download/status":
                    result = pipeline_jobs.status(arg("job"))
                elif parsed.path == "/api/pipeline-download/jobs":
                    result = {"jobs": pipeline_jobs.jobs()}
                elif parsed.path == "/api/download-catalog":
                    from .download_center import catalog
                    result = catalog(root)
                elif parsed.path == "/api/download-sample":
                    from .download_center import sample
                    result = sample(root, arg('dataset'),
                                    int(arg('after', '0')), int(arg('limit', '10')))
                elif parsed.path in ('/api/download-file', '/api/download-limited'):
                    from .download_center import export_path
                    dataset = arg('dataset')
                    path, name, count = export_path(root, dataset)
                    if parsed.path == '/api/download-file':
                        self.send_download(path, name, 0)
                    else:
                        limit = int(arg('limit', '10'))
                        if not 1 <= limit <= 2_000_000:
                            raise DashboardError('单次下载数量须在 1–2,000,000 之间。')
                        self.send_download(path, name, limit)
                    return
                elif parsed.path in ('/api/text-training','/api/text-training-records','/api/text-training-record','/api/text-training-export'):
                    from ..paragraph_data import ParagraphData
                    paragraphs = None
                    try:
                        paragraphs = ParagraphData(root)
                        if parsed.path == '/api/text-training': result = paragraphs.summary()
                        elif parsed.path == '/api/text-training-records': result = paragraphs.page(arg('view'),arg('q'),int(arg('after','0')),int(arg('limit','10')))
                        elif parsed.path == '/api/text-training-record': result = paragraphs.detail(arg('id'),arg('view'))
                        else:
                            self.send_file(paragraphs.export(arg('role','cpt_train'),arg('view')),'application/x-ndjson; charset=utf-8')
                            return
                    except (ValueError,OSError,KeyError,StopIteration):
                        raise DashboardError('正文训练出口未发布或完整性校验失败，请刷新；不会使用未放行候选。')
                    finally:
                        if paragraphs is not None: paragraphs.close()
                elif parsed.path in ('/api/training-data','/api/training-data-records','/api/training-data-record','/api/training-data-export'):
                    from ..training_data import TrainingData
                    training = None
                    try:
                        training = TrainingData(root)
                        if parsed.path == '/api/training-data': result = training.summary()
                        elif parsed.path == '/api/training-data-records': result = training.page(arg('view'),arg('q'),int(arg('after','0')),int(arg('limit','10')))
                        elif parsed.path == '/api/training-data-record': result = training.detail(arg('id'),arg('view'))
                        else:
                            self.send_bytes(training.export(arg('role','messages_train'),arg('view')).read_bytes(),'application/x-ndjson; charset=utf-8')
                            return
                    except (ValueError,OSError,KeyError,StopIteration):
                        raise DashboardError('训练数据版本未通过核验或已变化，请刷新；不会使用未放行候选。')
                    finally:
                        if training is not None: training.close()
                elif parsed.path in ('/api/quality-data', '/api/quality-data-records', '/api/quality-data-record'):
                    from ..quality_view import QualityView
                    quality = None
                    try:
                        quality = QualityView(root, arg('purpose', 'index'), arg('scope', 'machine_screened'))
                        if parsed.path == '/api/quality-data':
                            result = quality.summary()
                        elif parsed.path == '/api/quality-data-record':
                            result = quality.detail(arg('id'), arg('view'))
                        else:
                            result = quality.page(arg('view'), arg('q'), int(arg('after', '0')), int(arg('limit', '10')))
                    except (ValueError, OSError, KeyError, StopIteration):
                        raise DashboardError('资格数据或版本不可用，请刷新；不会退回未筛查语料。')
                    finally:
                        if quality is not None: quality.close()
                elif parsed.path in ('/api/library', '/api/library-records', '/api/library-record', '/api/library-export'):
                    from ..reference_library import Library
                    lib = None
                    try:
                        lib = Library(root)
                        if parsed.path == '/api/library': result = lib.summary()
                        elif parsed.path == '/api/library-records':
                            if arg('view') != lib.view: raise ValueError('reference view changed')
                            result = lib.page(arg('q'), arg('language'), int(arg('after', '0')), int(arg('limit', '10')))
                        elif parsed.path == '/api/library-record': result = lib.detail(arg('id'), arg('view'))
                        else:
                            if arg('view') != lib.view: raise ValueError('reference view changed')
                            self.send_bytes((lib.base/'records.jsonl').read_bytes(), 'application/x-ndjson; charset=utf-8')
                            return
                    except (ValueError, OSError, KeyError, StopIteration):
                        raise DashboardError('资料库版本已变化或尚未发布，请刷新；不会退回未核验原始材料。')
                    finally:
                        if lib is not None: lib.close()
                elif parsed.path in ('/api/r1-auto-qualification',
                                     '/api/r1-auto-qualification-records',
                                     '/api/r1-auto-qualification-record',
                                     '/api/r1-auto-qualification-report',
                                     '/api/r1-auto-qualification-export'):
                    from ..r1_auto_qualification import REPORTS as R1_REPORTS
                    from ..r1_active_guard import open_qualification
                    qv = None
                    try:
                        qv = open_qualification(root)
                        if parsed.path == '/api/r1-auto-qualification':
                            result = qv.summary()
                        elif parsed.path == '/api/r1-auto-qualification-report':
                            name = arg('name', 'report.json')
                            if name not in R1_REPORTS:
                                raise ValueError('unknown R1 qualification report')
                            result = dict(view=qv.view, name=name,
                                          content=json.loads((qv.base / name).read_text(encoding='utf-8')))
                        elif parsed.path == '/api/r1-auto-qualification-record':
                            if arg('view') != qv.view: raise ValueError('R1 qualification view changed')
                            result = qv.detail(arg('id'))
                        elif parsed.path == '/api/r1-auto-qualification-records':
                            if arg('view') != qv.view: raise ValueError('R1 qualification view changed')
                            result = qv.query(arg('state'), arg('cid'),
                                              int(arg('limit', '10')), int(arg('after', '0')))
                        else:
                            if arg('view') != qv.view: raise ValueError('R1 qualification view changed')
                            self.send_file(qv.export(arg('role', 'qualified_ids')),
                                           'application/x-ndjson; charset=utf-8')
                            return
                    except (ValueError, OSError, KeyError, StopIteration,
                            sqlite3.DatabaseError, json.JSONDecodeError):
                        raise DashboardError('R1 自动资格版本未发布或完整性校验失败，请刷新；不退回未核验候选计数。')
                    finally:
                        if qv is not None: qv.close()
                elif parsed.path in ('/api/data-foundation', '/api/data-foundation-records',
                                     '/api/data-foundation-record', '/api/data-foundation-report',
                                     '/api/data-foundation-export'):
                    from ..data_foundation import Foundation, REPORTS
                    f = None
                    try:
                        f = Foundation(root)
                        if parsed.path == '/api/data-foundation':
                            result = f.summary()
                        elif parsed.path == '/api/data-foundation-report':
                            name = arg('name', 'report.json')
                            if name not in REPORTS:
                                raise ValueError('unknown foundation report')
                            result = dict(view=f.view, name=name,
                                          content=json.loads((f.base / name).read_text(encoding='utf-8')))
                        elif parsed.path == '/api/data-foundation-record':
                            if arg('view') != f.view: raise ValueError('foundation view changed')
                            result = f.detail(arg('id'))
                        elif parsed.path == '/api/data-foundation-records':
                            if arg('view') != f.view: raise ValueError('foundation view changed')
                            result = f.query(arg('state'), arg('family'), arg('split'), arg('cid'),
                                             arg('purpose'), int(arg('limit', '10')), int(arg('after', '0')))
                        else:
                            if arg('view') != f.view: raise ValueError('foundation view changed')
                            self.send_file(f.export(arg('role', 'members')), 'application/x-ndjson; charset=utf-8')
                            return
                    except (ValueError, OSError, KeyError, StopIteration, sqlite3.DatabaseError, json.JSONDecodeError):
                        raise DashboardError('统一逐用途交付版本未发布或完整性校验失败，请刷新；不会退回未核验候选。')
                    finally:
                        if f is not None: f.close()
                elif parsed.path in ('/api/expert-review', '/api/expert-review-records',
                                     '/api/expert-review-record', '/api/expert-review-report',
                                     '/api/expert-review-export', '/api/expert-review-batch'):
                    from .. import expert_review_package as erp
                    v = None
                    try:
                        v = erp.Package(root)
                        if parsed.path == '/api/expert-review':
                            result = v.summary()
                        elif parsed.path == '/api/expert-review-report':
                            name = arg('name', 'report.json')
                            if name not in erp.REPORTS:
                                raise ValueError('unknown expert review report')
                            result = dict(view=v.view, name=name,
                                          content=json.loads((v.base / name).read_text(encoding='utf-8')))
                        elif parsed.path == '/api/expert-review-record':
                            if arg('view') != v.view: raise ValueError('review package view changed')
                            result = v.detail(int(arg('ordinal', '0')))
                        elif parsed.path == '/api/expert-review-records':
                            if arg('view') != v.view: raise ValueError('review package view changed')
                            result = v.query(arg('cohort'), arg('r1_state'), arg('language'),
                                             int(arg('limit', '10')), int(arg('after', '0')))
                        elif parsed.path == '/api/expert-review-export':
                            if arg('view') != v.view: raise ValueError('review package view changed')
                            self.send_file(v.export(arg('role', 'review_items')),
                                           'application/x-ndjson; charset=utf-8')
                            return
                        else:
                            if arg('view') != v.view: raise ValueError('review package view changed')
                            offset = int(arg('offset', '0'))
                            limit = int(arg('limit', '500'))
                            if not 0 <= offset or not 1 <= limit <= 2000:
                                raise ValueError('invalid review batch window')
                            body = b''.join(
                                (json.dumps(item, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')
                                for item in v.review_batch(offset, limit))
                            self.send_bytes(body, 'application/x-ndjson; charset=utf-8')
                            return
                    except (ValueError, OSError, KeyError, StopIteration,
                            sqlite3.DatabaseError, json.JSONDecodeError):
                        raise DashboardError('送审包版本未发布或完整性校验失败，请刷新；不退回未核验候选。')
                    finally:
                        if v is not None: v.close()
                elif parsed.path == '/api/acquisition':
                    from .acquisition import status
                    result = status(root)
                elif parsed.path == '/api/global-index':
                    from .global_index import current
                    try:result=current(root,arg('q'))
                    except (ValueError,OSError,KeyError):raise DashboardError('统一索引尚不可用或版本校验未通过。')
                elif parsed.path == '/api/evidence-roles':
                    from .evidence_roles import current
                    try:result=current(root,arg('q'),arg('scope','original_evidence'))
                    except (ValueError,OSError,KeyError):raise DashboardError('来源角色审查未就绪或版本校验未通过。')
                elif parsed.path == '/api/title-review':
                    from .title_scope import current
                    try:result=current(root,arg('q'),arg('scope','agri_candidate'))
                    except (ValueError,OSError,KeyError):raise DashboardError('标题复核未就绪或版本校验未通过。')
                elif parsed.path == '/api/source-integrity':
                    from .source_integrity import current
                    try:result=current(root,arg('q'),arg('scope','agri_candidate'))
                    except (ValueError,OSError,KeyError):raise DashboardError('原文质量复核未就绪或版本校验未通过。')
                elif parsed.path == '/api/source-math':
                    from .source_math import current
                    try:result=current(root)
                    except (ValueError,OSError,KeyError,StopIteration):raise DashboardError('原始数学标记复核未就绪或版本校验未通过。')
                elif parsed.path == '/api/evaluation-candidates':
                    from .evaluation_candidates import current
                    try:result=current(root)
                    except (ValueError,OSError,KeyError,StopIteration):raise DashboardError('评测候选审计未就绪、版本变化或尚未通过。')
                elif parsed.path == '/api/pesticide-evidence':
                    from ..pesticide_sources import current
                    try:result=current(root,arg('product'),arg('notice'),int(arg('page','1')),arg('view'))
                    except (ValueError,OSError,KeyError,StopIteration):raise DashboardError('农药来源复核包未就绪、记录不在范围或版本已变化，请刷新。')
                elif parsed.path == '/api/candidate-records':
                    from .candidates import records
                    try:result=records(root,arg('scope','math_safe_candidate'),arg('q'),int(arg('after','0')),int(arg('limit','10')),arg('run'),arg('view'))
                    except (ValueError,OSError,KeyError,StopIteration):raise DashboardError('候选/复核记录不可读取或版本校验未通过，请刷新。')
                elif parsed.path == '/api/candidate-context':
                    from .candidates import context
                    try:result=context(root,arg('id'),arg('scope','math_safe_candidate'),int(arg('offset','0')),int(arg('limit','12000')),arg('run'),arg('view'),arg('json','0')=='1')
                    except (ValueError,OSError,KeyError,StopIteration):raise DashboardError('该片段不在当前范围，或候选/复核版本已变化，请刷新。')
                elif parsed.path == '/api/global-records':
                    from .global_index import records_page
                    try:result=records_page(root,int(arg('after','0')),int(arg('limit','10')),arg('run'))
                    except (ValueError,OSError,KeyError):raise DashboardError('统一语料不可读取或版本校验未通过。')
                elif parsed.path == '/api/wiki':
                    from .wiki import overview
                    result=overview(root)
                elif parsed.path == '/api/global-quality':
                    from .quality_review import detail
                    result=detail(root,arg('id'),arg('run'))
                elif parsed.path == '/api/global-context':
                    from .context import page
                    result=page(root,arg('id'),int(arg('offset','0')),int(arg('limit','12000')),arg('run'),arg('json','0')=='1')
                elif parsed.path == '/api/global-parent':
                    from .context import archived_parent
                    result=archived_parent(root,arg('id'),int(arg('offset','0')),int(arg('limit','12000')),arg('run'))
                elif parsed.path == '/api/wiki-records':
                    from .wiki import page
                    result=page(root,int(arg('after','0')),int(arg('limit','10')),arg('language'),arg('q'),arg('run'))
                elif parsed.path == '/api/wiki-record':
                    from .wiki import detail
                    result=detail(root,arg('id'),arg('view','parsed'),int(arg('offset','0')),int(arg('limit','12000')),arg('run'))
                elif parsed.path == "/api/historical-charts":
                    result = historical_charts(root)
                elif parsed.path == "/api/summary":
                    result = snapshot.overview()
                elif parsed.path == "/api/status":
                    result = snapshot.index_status()
                elif parsed.path == "/api/records":
                    result = snapshot.records_page(source=arg("source"), state=arg("state"), risk=arg("risk"),
                                                   benchmark=arg("benchmark"), prefix=arg("prefix"),
                                                   after=int(arg("after", "0")), limit=int(arg("limit", "20")), include_json=arg("json", "0") == "1")
                elif parsed.path == "/api/samples":
                    result = snapshot.samples(source=arg("source"))
                elif parsed.path == "/api/raw-files":
                    snapshot.refresh_raw_extensions()
                    result = snapshot.raw.list_files(source=arg("source"), query=arg("q"), page=int(arg("page", "1")), limit=int(arg("limit", "20")))
                elif parsed.path == "/api/raw-page":
                    snapshot.refresh_raw_extensions()
                    result = snapshot.raw.page(arg("file"), int(arg("offset", "0")),
                                               int(arg("limit", "5")),
                                               q=arg("q", ""), skip=int(arg("skip", "0")))
                elif parsed.path == "/api/record":
                    result = snapshot.record_detail(arg("id"),arg('full','0')=='1')
                elif parsed.path == "/api/preview":
                    result = snapshot.output_preview(arg("file"), int(arg("cursor", "0")), int(arg("limit", "5")))
                elif parsed.path == "/api/qual-runs":
                    result = qualification.runs()
                elif parsed.path == "/api/qual-overview":
                    result = qualification.overview(arg("run"))
                elif parsed.path == "/api/release-runs":
                    result = release.runs()
                elif parsed.path == "/api/release-overview":
                    result = release.overview(arg("run"))
                elif parsed.path == "/api/release-files":
                    result = release.files(arg("run"))
                elif parsed.path == "/api/release-preview":
                    fparams = [(k[2:], v[0]) for k, v in query.items()
                               if k.startswith("f.") and k[2:] and len(k) <= 60]
                    result = release.preview(arg("run"), arg("file"),
                                             int(arg("cursor", "0")), int(arg("limit", "10")),
                                             filters=fparams, q=arg("q", ""),
                                             skip=int(arg("skip", "0")))
                elif parsed.path == "/api/release-sources":
                    result = release.sources(arg("run"))
                elif parsed.path == "/api/release-requirements":
                    result = release.requirements(arg("run"))
                elif parsed.path == "/api/release-quarantine":
                    result = release.quarantine(arg("run"))
                else:
                    self.send_json({"error": "没有这个接口。"}, 404)
                    return
                self.send_json(result)
            except PipelineDownloadError as error:
                self.send_json({"error": str(error)}, 400)
            except (DashboardError, ValueError) as error:
                self.send_json({"error": str(error) if isinstance(error, DashboardError) else "参数不是有效整数。"}, 400)
            except sqlite3.OperationalError:
                self.send_json({"error": "这组筛选超出查询时间预算，请缩小来源或使用记录 ID。"}, 503)
            except (OSError, KeyError, TypeError, json.JSONDecodeError, zlib.error):
                self.send_json({"error": "本地数据不可读取，请核对完成快照。"}, 503)

        def do_POST(self):
            if not self.authorized():
                return
            parsed = urlsplit(self.path)
            if not parsed.path.startswith("/api/pipeline-download/"):
                self.send_json({"error": "看板只提供只读浏览；下载请走采集流水线接口。"}, 405)
                return
            try:
                body = self.read_json_body()
                if parsed.path == "/api/pipeline-download/start":
                    source_id = str(body.get("source_id", ""))
                    object_id = body.get("object_id") or None
                    if object_id is not None:
                        object_id = str(object_id)
                    result = pipeline_jobs.start(source_id, object_id)
                elif parsed.path == "/api/pipeline-download/cancel":
                    result = pipeline_jobs.cancel(str(body.get("job_id", "")))
                elif parsed.path == "/api/pipeline-download/retry":
                    result = pipeline_jobs.retry(str(body.get("job_id", "")))
                else:
                    self.send_json({"error": "没有这个采集接口。"}, 404)
                    return
                self.send_json(result)
            except PipelineDownloadError as error:
                self.send_json({"error": str(error)}, 400)
            except (DashboardError, ValueError) as error:
                self.send_json({"error": str(error)}, 400)
            except OSError:
                self.send_json({"error": "本机采集服务暂时不可用。"}, 503)

        def log_message(self, format, *args):
            # Record neither dataset text nor query/record IDs in access logs.
            pass

    return Handler


def serve(snapshot: Snapshot, port: int):
    server = ThreadingHTTPServer(("127.0.0.1", port), handler_for(snapshot))
    server.daemon_threads = True
    snapshot.start_index()
    print(f"农业数据观测台：http://127.0.0.1:{server.server_port}", flush=True)
    print(f"快照：{snapshot.run_id}；图表立即可用，记录浏览索引在本机后台准备。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
