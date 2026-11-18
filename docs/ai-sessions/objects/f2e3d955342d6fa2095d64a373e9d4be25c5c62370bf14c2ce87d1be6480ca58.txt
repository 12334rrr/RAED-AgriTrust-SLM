"""Durable control state for the complete data-preparation goal.

Worker completion and product completion are intentionally separate. A finished
pilot, exhausted source, missing report or dead process cannot complete the goal.
"""
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .data_pipeline.contract import digest

VERSION='continuous-data-preparation-v1'
TASKS=[
 ('source_acquisition','接续原件、失败恢复与看板登记',[], 'worker'),
 ('source_permissions','逐版本、逐文件、逐用途许可', ['source_acquisition'],'worker'),
 ('source_screening','原件回放、结构、数学与安全筛查',['source_permissions'],'worker'),
 ('existing_inventory','接续全部现有原件及两个R1待处理队列',[],'product'),
 ('r1_semantics','逐条证据语义审核、条件和风险分层',['existing_inventory','source_screening'],'product'),
 ('global_dedup_split','来源族、精确/近重复与跨集泄漏闭包',['r1_semantics'],'product'),
 ('r1_release','百万知识片段、实际索引与成员对账',['global_dedup_split'],'product'),
 ('r2_model_review','盲序模型相关性与分歧隔离',[],'worker'),
 ('r2_completion','补缺证/池外证据、可答性、问题独立性与全池标签',['r2_model_review'],'product'),
 ('r2_release','冻结检索数据与独立评测证据索引',['r2_completion','global_dedup_split'],'product'),
 ('r3_generation','证据问答持续生成与三重过滤',[],'worker'),
 ('r3_release','两万条去重问答、逐主张证据与加载',['r3_generation','global_dedup_split'],'product'),
 ('r4_pesticide','农药原始行、脚注与历史/现行范围核对',[],'worker'),
 ('r4_pesticide_repair','返查错误解析、隔离分歧',['r4_pesticide'],'worker'),
 ('r4_general','普通题实质审核、独立场景、四维与缺证题',[],'product'),
 ('r4_release','至少500题且至少100农药题的独立数据包',['r4_general','r4_pesticide_repair','global_dedup_split'],'product'),
 ('snapshot_publication','持续发布经回执与原件核验的不可变快照',[],'worker'),
 ('final_bundle','所有数据产品、数据卡、权限、拆分及完整消费验证',['r1_release','r2_release','r3_release','r4_release'],'product')]


def now():return datetime.now(timezone.utc).isoformat()


class PipelineState:
    def __init__(self,path):
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(path,timeout=30)
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS stages(id TEXT PRIMARY KEY,title TEXT,dependencies TEXT,kind TEXT,state TEXT,details TEXT,updated_at TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,stage TEXT,state TEXT,details TEXT,at TEXT);''')
        signature=digest([VERSION,TASKS])
        old=self.db.execute("SELECT value FROM metadata WHERE key='contract'").fetchone()
        if old and old[0]!=signature:raise ValueError('pipeline contract changed; use a new run')
        self.db.execute("INSERT OR IGNORE INTO metadata VALUES('contract',?)",(signature,))
        for sid,title,deps,kind in TASKS:
            self.db.execute('INSERT OR IGNORE INTO stages VALUES(?,?,?,?,?,?,?)',
                (sid,title,json.dumps(deps),kind,'pending','{}',now()))
        self.db.commit()

    def close(self):self.db.close()

    def set(self,sid,state,details):
        old=self.db.execute('SELECT state,details FROM stages WHERE id=?',(sid,)).fetchone()
        if old is None:raise ValueError('unknown pipeline stage')
        encoded=json.dumps(details,ensure_ascii=False,sort_keys=True)
        if old==(state,encoded):return
        with self.db:
            self.db.execute('UPDATE stages SET state=?,details=?,updated_at=? WHERE id=?',(state,encoded,now(),sid))
            self.db.execute('INSERT INTO events(stage,state,details,at)VALUES(?,?,?,?)',(sid,state,encoded,now()))

    def snapshot(self):
        rows=[dict(id=sid,title=title,dependencies=json.loads(deps),kind=kind,state=state,
                   details=json.loads(details),updated_at=at)
              for sid,title,deps,kind,state,details,at in self.db.execute('SELECT * FROM stages ORDER BY rowid')]
        # Product verification is an explicit later action, never inferred from a
        # worker's source_queue_processed/candidate_target_reached status.
        products=[r for r in rows if r['kind']=='product']
        complete=bool(products)and all(r['state']=='verified_product'for r in products)
        unfinished=[r['id']for r in products if r['state']!='verified_product']
        return dict(version=VERSION,status='complete'if complete else'in_progress',
          full_data_preparation_complete=complete,formal_project_acceptance=False,
          next_required_products=unfinished,stages=rows,at=now())


def worker_state(live,terminal,reported_status):
    if terminal:return 'worker_batch_finished'
    if live:return 'waiting_quota'if reported_status in('retry_wait','backoff_before_logged_retry')else'running'
    return 'not_running'
