"""Reversible per-batch aliases avoid copying long hashes in model responses."""
from copy import deepcopy
import json

from .data_completion import binding,verify_binding,dump
from .data_pipeline.contract import digest


def normalize_ids(response,aliases):
    items=response.get('items',[])
    ids=[item.get('id')for item in items]
    if len(ids)!=len(aliases) or len(set(ids))!=len(ids) or set(ids)!=set(aliases):
        raise ValueError('model alias membership differs')
    result=deepcopy(response)
    for item in result['items']:item['id']=aliases[item['id']]
    return result


def invoke_resolved(original_invoke,root,out,packet,stage,data,model,proxy):
    resolution=out/'receipts'/f'{packet}-{stage}.resolved.json'
    data_hash=digest(data)
    if resolution.exists():
        saved=json.loads(resolution.read_text())
        if saved['input_sha256']!=data_hash:raise ValueError('resolved input changed')
        return verified_resolution(root,saved)
    # Reuse a completed old full-ID call only after exact input/result checks.
    receipt_path=out/'receipts'/f'{packet}-{stage}.receipt.json'
    request_path=out/'receipts'/f'{packet}-{stage}.request.json'
    if receipt_path.exists()and request_path.exists():
        old=json.loads(receipt_path.read_text());request=json.loads(request_path.read_text())
        if old.get('status')=='succeeded' and request.get('input')==data:
            verify_binding(root,old['result'])
            raw=json.loads((root/old['result']['path']).read_text())
            aliases={item['id']:item['id']for item in data}
            try:normalized=normalize_ids(raw,aliases)
            except ValueError:pass
            else:
                saved=dict(input_sha256=data_hash,aliases=aliases,receipt=binding(root,receipt_path),
                           result=old['result'],normalized=normalized)
                dump(resolution,saved);return normalized
    aliases={f'r{i:03d}':item['id']for i,item in enumerate(data)}
    inputs=deepcopy(data)
    for alias,item in zip(aliases,inputs):item['id']=alias
    real_packet=digest([packet,stage,data_hash,model,'short-alias-v1'])[:24]
    raw=original_invoke(out,real_packet,stage,inputs,model,proxy)
    normalized=normalize_ids(raw,aliases)
    actual=out/'receipts'/f'{real_packet}-{stage}.receipt.json'
    receipt=json.loads(actual.read_text())
    saved=dict(input_sha256=data_hash,aliases=aliases,receipt=binding(root,actual),
               result=receipt['result'],normalized=normalized)
    dump(resolution,saved)
    return normalized


def verified_resolution(root,saved):
    verify_binding(root,saved['receipt']);verify_binding(root,saved['result'])
    receipt=json.loads((root/saved['receipt']['path']).read_text())
    if receipt['status']!='succeeded'or receipt['result']!=saved['result']:
        raise ValueError('resolved receipt mismatch')
    raw=json.loads((root/saved['result']['path']).read_text())
    normalized=normalize_ids(raw,saved['aliases'])
    if normalized!=saved['normalized']:raise ValueError('alias resolution changed')
    return normalized
