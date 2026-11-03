"""Durable reservations for single-attempt teacher transports.

All monetary values are integer micro-units in the declared currency. A timeout
may have been billed: its reservation is retained. A crash never authorizes an
automatic replay. This module does not grant data rights or enable providers.
"""
from __future__ import annotations
import json
import sqlite3
from pathlib import Path
from .data_pipeline.contract import digest


class BudgetError(ValueError):
    pass


class TransportFailure(RuntimeError):
    """Explicit transport/rate-limit failure; the call may still be billable."""


class RequestLedger:
    def __init__(self, path: Path, *, currency: str, max_micro: int, max_requests: int):
        if not currency or type(max_micro) is not int or max_micro <= 0 or type(max_requests) is not int or max_requests <= 0:
            raise BudgetError('positive integer budget/request limits and currency required')
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db=sqlite3.connect(path, timeout=30)
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS policy(id INTEGER PRIMARY KEY CHECK(id=1),currency TEXT,max_micro INTEGER,max_requests INTEGER);
        CREATE TABLE IF NOT EXISTS requests(request_id TEXT PRIMARY KEY,binding TEXT NOT NULL,provider TEXT NOT NULL,model TEXT NOT NULL,reserved_micro INTEGER NOT NULL,actual_micro INTEGER,state TEXT NOT NULL,usage TEXT,result TEXT);
        ''')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row=self.db.execute('SELECT currency,max_micro,max_requests FROM policy WHERE id=1').fetchone()
            policy=(currency,max_micro,max_requests)
            if row is None:self.db.execute('INSERT INTO policy VALUES(1,?,?,?)',policy)
            elif row!=policy:raise BudgetError('immutable budget policy differs; explicit new budget ledger required')
            self.db.commit()
        except BaseException:self.db.rollback();self.db.close();raise

    def close(self):
        self.db.close()

    def summary(self):
        n,committed=self.db.execute('SELECT count(*),coalesce(sum(coalesce(actual_micro,reserved_micro)),0) FROM requests').fetchone()
        currency,cap,limit=self.db.execute('SELECT currency,max_micro,max_requests FROM policy WHERE id=1').fetchone()
        return dict(requests=n,committed_micro=committed,currency=currency,max_micro=cap,max_requests=limit,
                    budget_exceeded=committed>cap,states=dict(self.db.execute('SELECT state,count(*) FROM requests GROUP BY state')))

    def reserve(self, request_id, binding, provider, model, estimate):
        if not request_id or provider not in ('ark','deepseek') or not model or type(estimate) is not int or estimate<=0:
            raise BudgetError('invalid reservation')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            old=self.db.execute('SELECT binding,state,result FROM requests WHERE request_id=?',(request_id,)).fetchone()
            if old:
                if old[0]!=binding:raise BudgetError('request ID reused with changed input/model/rate')
                if old[1]=='succeeded':
                    self.db.commit();return json.loads(old[2])
                raise BudgetError('request already attempted or reserved; reconcile before any explicit new attempt')
            s=self.summary()
            if s['requests']>=s['max_requests'] or s['committed_micro']+estimate>s['max_micro']:
                raise BudgetError('request or currency budget exhausted')
            self.db.execute('INSERT INTO requests VALUES(?,?,?,?,?,NULL,?,NULL,NULL)',(request_id,binding,provider,model,estimate,'reserved'))
            self.db.commit();return None
        except BaseException:self.db.rollback();raise

    def finish(self, request_id, *, state, actual_micro=None, usage=None, result=None):
        if state not in ('succeeded','uncertain') or (actual_micro is not None and (type(actual_micro) is not int or actual_micro<0)):
            raise BudgetError('invalid settlement')
        if state=='succeeded' and (actual_micro is None or not isinstance(usage,dict) or result is None):
            raise BudgetError('success requires actual cost, usage and result')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row=self.db.execute('SELECT state,reserved_micro FROM requests WHERE request_id=?',(request_id,)).fetchone()
            if not row or row[0]!='reserved':raise BudgetError('only a reserved attempt can settle')
            # Persist even underestimated actual liabilities; never hide them by rolling back.
            self.db.execute('UPDATE requests SET state=?,actual_micro=?,usage=?,result=? WHERE request_id=?',
                            (state,actual_micro,json.dumps(usage),json.dumps(result),request_id))
            self.db.commit()
        except BaseException:self.db.rollback();raise


def run_attempt(ledger, *, request_id, payload, provider, model, rate_version,
                max_cost_micro, gate_open, rights, transport):
    """Transport MUST perform exactly one HTTP attempt, without hidden retry/fallback.

    Legacy provider adapters are not connected here until they expose one-attempt
    usage/cost metadata. ``rights`` is an already audited per-purpose decision.
    """
    if gate_open is not True:raise BudgetError('teacher gate closed')
    if any(rights.get(p,{}).get('eligible') is not True for p in ('train','distill','external_teacher')):
        raise BudgetError('train/distill/external_teacher permission required')
    if not rate_version:raise BudgetError('fixed rate version required')
    key=digest([payload,provider,model,rate_version,max_cost_micro])
    cached=ledger.reserve(request_id,key,provider,model,max_cost_micro)
    if cached is not None:return cached
    try:
        response=transport(payload)
        cost=response['actual_micro'];usage=response['usage'];result=response['result']
        if type(cost) is not int or cost<0 or not isinstance(usage,dict) or result is None:
            raise ValueError('missing actual usage/cost')
    except BaseException:
        ledger.finish(request_id,state='uncertain')
        raise
    ledger.finish(request_id,state='succeeded',actual_micro=cost,usage=usage,result=result)
    return result
