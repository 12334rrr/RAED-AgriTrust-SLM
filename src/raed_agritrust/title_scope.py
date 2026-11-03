"""Source-title risk evidence, not semantic relevance or expert decisions."""
import re
from .data_pipeline.contract import digest,text_hash

VERSION='source-title-risk-review-v2'
GROUPS={'human','clinical_design','laboratory_biomed','medical_outcome','agricultural_context','agricultural_safety','food_background','industrial_homonym'}


class TitlePolicy:
    def __init__(self,config):
        if config.get('schema_version')!='source-title-risk-policy-v1' or set(config.get('groups',{}))!=GROUPS:
            raise ValueError('unsupported title risk policy')
        self.sha=digest(config)
        self.patterns={g:[re.compile(p,re.I) for p in patterns] for g,patterns in config['groups'].items()}

    def review(self,parent):
        title=parent['content'].get('title')
        if title is None:title=''
        if not isinstance(title,str):raise ValueError('title is not text')
        hits={}
        for group,patterns in self.patterns.items():
            evidence=[]
            for i,pattern in enumerate(patterns):
                for match in pattern.finditer(title):
                    evidence.append(dict(pattern_index=i,title_span=list(match.span()),surface=match.group(),field_path='content.title',coordinate_system='frozen_parent_title_unicode_characters'))
            hits[group]=evidence
        medical=bool(hits['medical_outcome'] and (hits['human'] or hits['clinical_design'] or hits['laboratory_biomed']))
        interface=bool(hits['agricultural_context'] or hits['agricultural_safety'])
        industrial=bool(hits['industrial_homonym'])
        # Food/radiological contamination around an industrial plant can be an
        # agricultural safety interface. Human dietary trials still need their
        # own clinical scope review; a commodity word alone does not exempt one.
        blocked=(medical and not interface) or (industrial and not interface and not hits['food_background'])
        if blocked:status='clinical_food_title_review' if medical and hits['food_background'] else 'clinical_title_review' if medical else 'industrial_title_review'
        elif medical or industrial:status='mixed_agricultural_interface_review'
        elif hits['agricultural_context'] or hits['agricultural_safety']:status='agricultural_title_signals_only'
        elif hits['food_background']:status='food_background_signals_only'
        else:status='unresolved_title_scope'
        return dict(schema_version=VERSION,title_sha256=text_hash(title),policy_sha256=self.sha,status=status,provisional_default_query_block=bool(blocked),
                    evidence=hits,agricultural_relevance='not_measured',expert_review_status='none',formal_R1=False,
                    scope='Literal frozen-title clues only. Review block is reversible; no missing clue proves irrelevance, no crop mention proves agricultural applicability.')
