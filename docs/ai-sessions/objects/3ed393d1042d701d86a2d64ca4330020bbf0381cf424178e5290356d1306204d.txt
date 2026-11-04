"""Exact-version official terms for local original-text training only."""
import json
from .data_completion import verify_binding
from .source_bound_training import Plain

VERSION='local-open-license-training-terms-v2'
URLS={**{f'CC-BY-{v}':f'https://creativecommons.org/licenses/by/{v}/legalcode.en' for v in ('2.0','2.5','3.0')},
      'CC0-1.0':'https://creativecommons.org/publicdomain/zero/1.0/legalcode.en'}
AI='https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/'


def check(root,ref):
    verify_binding(root,ref);e=json.loads((root/ref['path']).read_text())
    if e.get('schema_version')!=VERSION or set(e.get('licenses',{}))!=set(URLS) or e.get('human_review_performed')is not False:
        raise ValueError('unsupported local training license scope')
    texts={};refs={}
    for page in e['pages']:
        label=page['label'];url=URLS.get(label,AI if label=='ai-guidance' else None)
        if url is None or page['url']!=url or label in texts:raise ValueError('unknown/duplicate official terms page')
        verify_binding(root,page);p=Plain();p.feed((root/page['path']).read_text());texts[label]=' '.join(' '.join(p.parts).split()).casefold();refs[label]=page
    if set(texts)!=set(URLS)|{'ai-guidance'}:raise ValueError('missing official training evidence')
    for label,url in URLS.items():
        required=['to reproduce the work','to create and reproduce '+('adaptations' if label=='CC-BY-3.0' else 'derivative works'),'give the original author credit' if label=='CC-BY-2.0' else 'name of the original author','title of the work'] if label.startswith('CC-BY') else ['waives, abandons, and surrenders','public license fallback','no trademark or patent rights']
        if any(s not in texts[label] for s in required):raise ValueError('actual versioned grant/attribution/limits absent')
        if e['licenses'][label]!=dict(legal=refs[label],local_purposes=['download','index','train'],other_purposes='unknown'):
            raise ValueError('training terms grant broadened or mismatched')
    if any(s not in texts['ai-guidance']for s in ('all cc licenses require attribution','for ai model training')):raise ValueError('actual AI attribution guidance absent')
    return e
