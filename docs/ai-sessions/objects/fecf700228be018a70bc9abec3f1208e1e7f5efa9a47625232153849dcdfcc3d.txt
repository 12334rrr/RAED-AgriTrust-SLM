"""Acquire every discovered CC BY 4.0 catalog item in declared document types.

One serial article controller per window. Catalog metadata is not qualified
knowledge; each item and attachment is rechecked by the acquisition controller.
"""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.catalog_assets import selected_items
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import atomic_json,now


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--config',type=Path,required=True)
    ap.add_argument('--run-id',required=True);ap.add_argument('--max-hours',type=float,default=24)
    args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be in (0,24]')
    cfg=json.loads(args.config.read_text());directory=ROOT/'data/interim'/args.run_id
    database=ROOT/cfg['catalog_database'];deadline=time.time()+3600*args.max_hours
    with lease(directory/'_worker.lock'):
        db=sqlite3.connect(directory/'_windows.sqlite')
        db.executescript('CREATE TABLE IF NOT EXISTS binding(hash TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS assigned(uuid TEXT PRIMARY KEY,window INTEGER); CREATE TABLE IF NOT EXISTS windows(number INTEGER PRIMARY KEY,search TEXT,run_id TEXT,state TEXT,attempts INTEGER DEFAULT 0,exit_code INTEGER);')
        old=db.execute('SELECT hash FROM binding').fetchone()
        if old and old[0]!=digest(cfg):raise ValueError('catalog window configuration changed')
        db.execute('INSERT OR IGNORE INTO binding VALUES (?)',(digest(cfg),))
        for ref in cfg['excluded_item_plans']:
            for obj in json.loads((ROOT/ref).read_text())['objects']:
                db.execute('INSERT OR IGNORE INTO assigned VALUES (?,-1)',(obj['object_id'],))
        db.commit()
        while time.time()<deadline:
            # A catalog-level host limit also defers new article windows.
            source=sqlite3.connect((ROOT/cfg['catalog_queue']).resolve().as_uri()+'?mode=ro',uri=True)
            blocked,cooldown=source.execute('SELECT MAX(blocked),MAX(next_retry) FROM source').fetchone();source.close()
            if blocked:
                atomic_json(directory/'_status.json',dict(status='host_access_blocked',at=now(),pid=os.getpid()));return
            if cooldown>time.time():
                atomic_json(directory/'_status.json',dict(status='host_cooldown',next_retry_at=cooldown,at=now(),pid=os.getpid()));time.sleep(30);continue
            pending=db.execute("SELECT number,search,run_id,attempts FROM windows WHERE state!='processed' AND attempts<3 ORDER BY number LIMIT 1").fetchone()
            if not pending:
                excluded={r[0] for r in db.execute('SELECT uuid FROM assigned')};items=[];refs={}
                with sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True) as catalog:
                    catalog.execute('BEGIN')
                    for kind in cfg['document_type_priority']:
                        for item in selected_items(catalog,exclude=excluded,types=[kind]):
                            if item['uuid'] in excluded:continue
                            excluded.add(item['uuid']);items.append(item)
                            refs[item['uuid']]=[dict(page=p,path=path,sha256=sha,ordinal=ordinal) for p,path,sha,ordinal in catalog.execute('SELECT o.page,p.path,p.sha256,o.ordinal FROM occurrences o JOIN pages p ON p.page=o.page WHERE o.uuid=? AND o.sha256=?',(item['uuid'],digest(item)))]
                            if len(items)>=cfg['window_size']:break
                        if len(items)>=cfg['window_size']:break
                if not items:
                    atomic_json(directory/'_status.json',dict(status='waiting_for_more_catalog_items',at=now(),pid=os.getpid(),assigned=len(excluded)))
                    time.sleep(30);continue
                number=db.execute('SELECT COALESCE(MAX(number),0)+1 FROM windows').fetchone()[0]
                run_id=cfg['window_prefix']+f'-{number:03d}';search=directory/f'_search-{number:03d}.json'
                atomic_json(search,dict(_embedded={'searchResult':{'_embedded':{'objects':[{'_embedded':{'indexableObject':i}} for i in items]}}},
                    _derivation=dict(role='frozen_catalog_item_selection_not_original_response',source_database=cfg['catalog_database'],source_refs=refs,at=now())))
                with db:
                    db.execute('INSERT INTO windows VALUES (?,?,?,?,0,NULL)',(number,str(search),run_id,'queued'))
                    db.executemany('INSERT INTO assigned VALUES (?,?)',[(i['uuid'],number) for i in items])
                pending=(number,str(search),run_id,0)
            number,search,run_id,attempts=pending
            command=[sys.executable,'-u',str(ROOT/'scripts/acquire_cgspace_articles.py'),'--search',search,'--run-id',run_id,'--max-hours','24']
            log=directory/f'_window-{number:03d}.log'
            db.execute('UPDATE windows SET attempts=attempts+1,state=\'running\' WHERE number=?',(number,));db.commit()
            with log.open('ab') as output:
                child=subprocess.Popen(command,cwd=ROOT,stdout=output,stderr=subprocess.STDOUT)
                atomic_json(directory/'_status.json',dict(status='acquiring_window',window=number,run_id=run_id,pid=child.pid,command=command,at=now(),log=str(log.relative_to(ROOT))))
                code=child.wait()
            completed=(ROOT/'data/manifests'/run_id/'consumption.json').exists()
            with db:db.execute('UPDATE windows SET state=?,exit_code=? WHERE number=?',('processed' if code==0 and completed else 'failed',code,number))
            with (directory/'_exits.jsonl').open('a') as f:f.write(json.dumps(dict(window=number,pid=child.pid,exit_code=code,at=now()))+'\n')
            # Stop this host if a window actually observed an access denial.
            for phase in ('items','bundles','bitstreams','assets'):
                path=ROOT/'data/interim'/(run_id+'-'+phase)/'_queue.sqlite'
                if path.exists():
                    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as q:
                        if q.execute('SELECT COUNT(*) FROM source WHERE blocked=1').fetchone()[0]:
                            atomic_json(directory/'_status.json',dict(status='host_access_blocked',window=number,at=now()));return
            if code:time.sleep(30)
        atomic_json(directory/'_status.json',dict(status='time_cap_checkpoint',at=now(),pid=os.getpid()))


if __name__=='__main__':main()
