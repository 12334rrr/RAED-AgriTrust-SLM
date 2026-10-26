"""Hash-checked local page/fragment reader. No consultation approval implied."""
import json
from pathlib import Path
from .data_pipeline.contract import digest,file_hash,text_hash


def local(root,relative,prefix):
    if not isinstance(relative,str) or not relative.startswith(prefix) or '..' in Path(relative).parts or '\\' in relative:
        raise ValueError('invalid local PDF artifact reference')
    path=root/relative
    if not path.resolve().is_relative_to(root.resolve()) or any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('PDF artifact escaped local root')
    return path


def page_view(root,manifest_ref,pdf_id,page_number):
    root=Path(root).resolve()
    manifest=json.loads(local(root,manifest_ref,'data/manifests/').read_text())
    record=manifest['records'][pdf_id]
    if not 1<=page_number<=record['pages']:raise ValueError('page number outside document')
    source=local(root,record['source_path'],'data/raw/')
    if file_hash(source)!=record['source_sha256']:raise ValueError('PDF original hash changed')
    pages=local(root,record['output']+'/pages.jsonl','data/quarantine/pdf-pages/')
    if file_hash(pages)!=record['pages_sha256']:raise ValueError('PDF page view hash changed')
    with pages.open(encoding='utf-8') as f:
        for number,line in enumerate(f,1):
            if number!=page_number:continue
            if len(line)>16*2**20:raise ValueError('PDF page view response budget exceeded')
            page=json.loads(line)
            if (page['page_number']!=page_number or page['source_sha256']!=record['source_sha256']
                    or page['text_sha256']!=text_hash(page['text'])
                    or page['page_id']!=digest([record['source_sha256'],page['parser_version'],page_number,page['text_sha256']])):
                raise ValueError('PDF page identity/text mismatch')
            for fragment in page['fragments']:
                if page['visitor_text'][fragment['char_start']:fragment['char_end']]!=fragment['text']:
                    raise ValueError('PDF visitor fragment span mismatch')
            if page['fragment_mapping_exact'] and page['visitor_text']!=page['text']:
                raise ValueError('claimed exact PDF visitor mapping does not match page text')
            return dict(page=page,source_path=record['source_path'],item_uuid=record['item_uuid'],
                        rights=record['rights'],formal_R1=0,
                        notice='Read-only source inspection; tables, rendered geometry and consultation/training use not approved. Fragment offsets address visitor_text; they address page text only when exact mapping is true.')
    raise ValueError('PDF manifest/page count mismatch')
