"""Read-only reconciliation against frozen local snapshots before splitting.

Exact content, verified work aliases and exact passages carry split constraints.
Cross-snapshot near/translation recall remains explicitly unmeasured.
"""
import json
from pathlib import Path
import sqlite3
from .contract import digest, file_hash, text_hash
from .quality import chunk_ranges
from .store import Store


def reconcile(root,cfg,store):
    refs=cfg['inputs'].get('baseline_snapshots',[])
    if not refs:
        return
    db=store.db
    db.executescript('''
        CREATE TABLE IF NOT EXISTS baseline_links(rid TEXT,snapshot TEXT,other_rid TEXT,
          group_id TEXT,split TEXT,benchmark INTEGER,kind TEXT,
          PRIMARY KEY(rid,snapshot,other_rid,kind));
        CREATE TABLE IF NOT EXISTS baseline_passages(hash TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS baseline_groups(group_id TEXT PRIMARY KEY,family TEXT);
    ''')
    for ref in refs:
        path=root/ref['path']
        if not path.resolve().is_relative_to((root/'data/quarantine/full-unification').resolve()) or path.is_symlink():
            raise ValueError('baseline must be a local frozen full-unification database')
        if file_hash(path)!=ref['sha256']:
            raise ValueError('frozen baseline SHA256 changed')
        baseline=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            for rid,family,key,payload in db.execute('SELECT rid,family,exact_key,payload FROM records'):
                record=Store.unpack(payload);matches={}
                other=baseline.execute('SELECT representative FROM exact_groups WHERE key=?',(key,)).fetchone()
                if other:
                    matches[other[0]]='exact'
                for alias in record['dedup'].get('work_aliases',[]):
                    found=baseline.execute('SELECT family FROM aliases WHERE key=?',(alias,)).fetchone()
                    if found:
                        other=baseline.execute('SELECT rid FROM records WHERE family=? LIMIT 1',found).fetchone()
                        if other:
                            matches.setdefault(other[0],'work_alias')
                if record['quality']['terminal_state']=='content_candidate':
                    for start,end in chunk_ranges(record['content']['text'],cfg['chunking']):
                        sha=text_hash(record['content']['text'][start:end])
                        hit=baseline.execute('SELECT payload FROM chunks WHERE text_hash=?',(sha,)).fetchone()
                        if hit:
                            chunk=json.loads(hit[0]);matches.setdefault(chunk['record_id'],'exact_passage')
                            db.execute('INSERT OR IGNORE INTO baseline_passages VALUES(?)',(sha,))
                for other_rid,kind in matches.items():
                    found=baseline.execute('''SELECT s.group_id,s.split,s.benchmark FROM records r
                        JOIN split_groups s ON s.family=r.family WHERE r.rid=?''',(other_rid,)).fetchone()
                    if not found:
                        raise ValueError('baseline record has no frozen split')
                    group,split,benchmark=found
                    prior=db.execute('SELECT family FROM baseline_groups WHERE group_id=?',(group,)).fetchone()
                    if prior:
                        store.union(family,prior[0])
                    else:
                        db.execute('INSERT INTO baseline_groups VALUES(?,?)',(group,family))
                    db.execute('INSERT OR IGNORE INTO baseline_links VALUES(?,?,?,?,?,?,?)',
                               (rid,ref['path'],other_rid,group,split,benchmark,kind))
        finally:
            baseline.close()
    store.set('cross_snapshot_metrics',{'baseline_snapshots':len(refs),
        'matched_records':db.execute('SELECT COUNT(DISTINCT rid) FROM baseline_links').fetchone()[0],
        'exact_duplicate_records':db.execute("SELECT COUNT(DISTINCT rid) FROM baseline_links WHERE kind='exact'").fetchone()[0],
        'exact_passage_hashes':db.execute('SELECT COUNT(*) FROM baseline_passages').fetchone()[0],
        'near_duplicate_recall':'not_measured','translation_recall':'not_measured'})
    db.commit()


def constrain_splits(store):
    db=store.db
    groups={}
    for family,group in db.execute('SELECT family,group_id FROM split_groups'):
        rows=db.execute('''SELECT DISTINCT b.group_id,b.split,b.benchmark FROM baseline_links b
            JOIN records r ON r.rid=b.rid WHERE r.family=?''',(family,)).fetchall()
        groups.setdefault(group,set()).update(rows)
    for group,rows in groups.items():
        if not rows:
            continue
        if len(rows)==1:
            frozen,split,benchmark=next(iter(rows))
        else:
            frozen,split,benchmark=digest(['conflicting_frozen_groups',sorted(rows)]),'test',1
        # Frozen test evidence is conservatively excluded from production and training.
        benchmark=int(benchmark or split=='test')
        db.execute('UPDATE split_groups SET group_id=?,split=?,benchmark=? WHERE group_id=?',
                   (frozen,split,benchmark,group))


def external_exact(store,rid):
    return bool(store.db.execute("SELECT 1 FROM baseline_links WHERE rid=? AND kind='exact' LIMIT 1",(rid,)).fetchone())
