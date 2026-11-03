"""Import controlled expert decisions into a new immutable review result."""
import json
from datetime import datetime
from pathlib import Path
from .data_completion import binding, dump, review_verdict, verify_binding
from .data_pipeline.contract import digest


def import_reviews(root, package, reviews, roster, output):
    root=Path(root).resolve()
    output=Path(output)
    # Inputs remain local; roster credentials and personal details never enter Git.
    refs=[binding(root,Path(p)) for p in (package,reviews,roster)]
    packet={}
    for line in Path(package).read_text().splitlines():
        row=json.loads(line);item=row['item'];iid=item['item_id']
        if iid in packet or digest(item)!=row['item_sha256']:
            raise ValueError('duplicate item or package content drift')
        packet[iid]=row
    people=json.loads(Path(roster).read_text())
    for identity, person in people.items():
        verify_binding(root,person['authorization_evidence'])
        if not person.get('independent_identity_ref'):
            raise ValueError('controlled independent identity record required')
        verify_binding(root,person['independent_identity_ref'])
    grouped={}
    for line in Path(reviews).read_text().splitlines():
        row=json.loads(line)
        if row.get('item_id') not in packet: raise ValueError('review refers to unknown item')
        dt=datetime.fromisoformat(row.get('reviewed_at',''))
        if dt.tzinfo is None: raise ValueError('review timestamp requires timezone')
        if dt>datetime.now(dt.tzinfo): raise ValueError('future review date')
        grouped.setdefault(row['item_id'],[]).append(row)
    result=[]
    for iid,row in packet.items():
        status=review_verdict(row['item'],grouped.get(iid,[]),people,row['item_sha256'])
        result.append(dict(item_id=iid,item_sha256=row['item_sha256'],review_status=status,reviews=grouped.get(iid,[])))
    for ref in refs: verify_binding(root,ref)
    output.mkdir(parents=True,exist_ok=False)
    dump(output/'results.json',result)
    dump(output/'manifest.json',dict(schema_version='controlled-expert-import-v1',inputs=refs,
                                    results=binding(root,output/'results.json'),reviewed=sum(r['review_status']=='expert_verified' for r in result),
                                    limitation='Review import does not establish rights, safety coverage or full R4 acceptance. Controlled roster provenance must be independently checked.'))
    return result
