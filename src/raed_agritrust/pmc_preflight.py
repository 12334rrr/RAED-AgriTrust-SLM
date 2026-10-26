"""Partition verified PMC assets before strict full-body normalization.

Missing/invalid scientific bodies are quarantined per asset. Their XML is
preserved, never converted into fabricated full text or a permission grant.
"""
from pathlib import Path
import xml.etree.ElementTree as ET

from .data_pipeline.contract import digest, file_hash
from .data_pipeline.jats import read, content


def partition(root, objects, state):
    root=Path(root).resolve();verified={o['id']:o for o in state['objects'] if o['state']=='downloaded_verified'}
    accepted=[];excluded=[]
    for obj in objects:
        row=verified.get(obj['object_id']);path=(root/obj['path']).resolve()
        reason=None
        if row is None:
            reason='asset_not_downloaded_verified'
        elif not path.is_relative_to(root) or not path.is_file():
            reason='verified_asset_path_missing_or_outside_project'
        elif digest(row['spec'])!=digest(obj) or file_hash(path)!=row['sha256'] or path.stat().st_size!=row['bytes']:
            reason='verified_asset_binding_changed'
        else:
            try:
                record=read(path);content(record)
                body=ET.fromstring(record['original_xml']).find('body')
                if body is None or not ''.join(body.itertext()).strip():
                    raise ValueError('JATS body is absent or empty')
            except (ValueError,ET.ParseError)as exc:
                reason='normalization_preflight: '+str(exc)
        if reason:
            excluded.append(dict(object_id=obj['object_id'],path=obj['path'],sha256=row['sha256']if row else None,
                                 reason=reason,role='quarantined_not_fulltext_knowledge'))
        else:
            accepted.append(obj)
    return accepted,excluded
