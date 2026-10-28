"""Scope a specific GOV.UK narrative edition for local research retrieval.

This is automatic source/edition/rights and conservative text screening, not
expert factual validation or current-law certification. No other purpose is
inferred, and a proposed split is never a training grant.
"""
from datetime import datetime
from html.parser import HTMLParser
import re
import unicodedata

from .data_pipeline.contract import text_hash
from .data_pipeline.quality import PII
from .govuk_content import html_text

VERSION = 'govuk-guidance-purpose-review-v2'
OGL = 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
TYPES = {'guide', 'guidance', 'detailed_guide', 'statutory_guidance'}
AGRI = re.compile(r'\b(?:agricultur\w*|farm\w*|livestock|cattle|sheep|poultry|pig(?:s)?|wheat|barley|maize|crop\w*|soil\w*|irrigat\w*|horticultur\w*|fertilis\w*|fertiliz\w*|fisher\w*|aquacultur\w*|forestr\w*|woodland\w*|animal welfare|rural|dairy|milk)\b', re.I)
RISK = re.compile(r'\b(?:pesticid\w*|insecticid\w*|herbicid\w*|fungicid\w*|acaricid\w*|nematicid\w*|biocid\w*|veterinary|medicin\w*|vaccin\w*|dosage\w*|LD50|glyphosate|chlorpyrifos|imidacloprid|abamectin|spray\w*|slaughter\w*|euthan\w*|cull\w*|disinfect\w*)\b', re.I)
EXCEPTION = re.compile(r'copyright|third[- ]party|©|all rights reserved|licensed under|Getty|Shutterstock|photo credit|reproduced (?:from|with)|courtesy of', re.I)
CONTACT = re.compile(r'\b(?:contact|telephone|phone|email|named person|minister|secretary of state)\b|mailto:|tel:', re.I)


def key(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.canonical = set()
        self.licenses = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        rel = set(attrs.get('rel', '').split())
        if tag == 'link' and 'canonical' in rel:
            self.canonical.add(attrs.get('href', ''))
        if 'license' in rel:
            self.licenses.add(attrs.get('href', ''))


def dated(value, cutoff):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')) <= cutoff
    except (ValueError, AttributeError, TypeError):
        return False


def review(payload, landing, *, canonical_url, checked_at):
    """Return edition-bound per-purpose decisions and exact body-field references.

    Caller must verify raw bytes, landing receipt and official OGL terms before
    using the result. Every unresolved page is a normal quarantine outcome.
    """
    cutoff = datetime.fromisoformat(checked_at.replace('Z', '+00:00'))
    if cutoff.tzinfo is None:
        raise ValueError('review time requires timezone')
    parser = Page()
    parser.feed(landing)
    parser.close()
    reasons = []
    base_path = payload.get('base_path')
    if (not isinstance(base_path, str) or not re.fullmatch(r'/[A-Za-z0-9/_-]+', base_path)
            or '//' in base_path or canonical_url != 'https://www.gov.uk' + base_path
            or parser.canonical != {canonical_url}):
        reasons.append('canonical_edition_not_bound')
    if parser.licenses != {OGL}:
        reasons.append('exact_ogl_v3_scope_not_bound')
    if payload.get('locale') != 'en' or payload.get('document_type') not in TYPES or not payload.get('content_id'):
        reasons.append('unsupported_identity_language_or_type')
    if payload.get('withdrawn_notice'):
        reasons.append('withdrawn_source')
    if not all(dated(payload.get(field), cutoff) for field in ('public_updated_at', 'first_published_at')):
        reasons.append('unresolved_or_future_publication_date')
    orgs = payload.get('links', {}).get('primary_publishing_organisation', [])
    if not orgs or any(not isinstance(o, dict) or o.get('document_type') != 'organisation'
                       or not str(o.get('base_path', '')).startswith('/government/organisations/')
                       or o.get('withdrawn') is not False
                       or o.get('details', {}).get('organisation_govuk_status', {}).get('status') != 'live'
                       for o in orgs):
        reasons.append('live_official_publisher_not_bound')
    details = payload.get('details') or {}
    fields = []
    if isinstance(details.get('body'), str):
        fields.append(('/details/body', details['body']))
    for n, part in enumerate(details.get('parts') or []):
        if isinstance(part, dict) and isinstance(part.get('body'), str):
            fields.append((f'/details/parts/{n}/body', part['body']))
    body_fields = [dict(pointer=p, html_sha256=text_hash(h), text=html_text(h)) for p, h in fields]
    text = '\n\n'.join(f['text'] for f in body_fields if f['text'])
    body_html = '\n'.join(h for _, h in fields)
    visible = key(html_text(landing))
    if not body_fields or not all(key(f['text']) in visible for f in body_fields if f['text']):
        reasons.append('api_narrative_not_exact_in_landing')
    if re.search(r'<(?:table|img|picture|figure|figcaption|blockquote|svg|iframe|video|audio)\b', body_html, re.I):
        reasons.append('media_table_or_quotation_scope_unresolved')
    if EXCEPTION.search(body_html):
        reasons.append('body_rights_exception_signal')
    if PII.search(text) or CONTACT.search(body_html):
        reasons.append('personal_or_contact_scope_unresolved')
    if RISK.search(text):
        reasons.append('high_risk_application_scope_unresolved')
    if len(text) < 200 or not AGRI.search(text):
        reasons.append('insufficient_agricultural_narrative')
    if (details.get('attachments') and len(text) < 500
            and re.search(r'\b(?:information notes|guidance from|this (?:publication|document|report)|download (?:the|this))\b', text, re.I)):
        reasons.append('attachment_landing_not_substantive_guidance')
    if '\x00' in text or '\ufffd' in text:
        reasons.append('damaged_text_signal')
    reasons = sorted(set(reasons))
    purposes = {p: {'eligible': False, 'reason_codes': ['purpose_not_reviewed']} for p in
                ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')}
    purposes['download'] = {'eligible': True, 'reason_codes': []}
    purposes['index'] = {'eligible': not reasons, 'reason_codes': reasons}
    return dict(protocol_version=VERSION, status='accepted_auto_for_scoped_index' if not reasons else 'quarantine',
                content_id=payload.get('content_id'), canonical_url=canonical_url, purposes=purposes,
                body_fields=body_fields, text=text, public_updated_at=payload.get('public_updated_at'),
                first_published_at=payload.get('first_published_at'),
                national_applicability=details.get('national_applicability'),
                publisher_names=[o.get('title') for o in orgs if isinstance(o, dict)],
                review_basis=['official_source_checked', 'exact_span_checked', 'structured_rule_checked'],
                human_review_performed=False, license='OGL-UK-3.0', license_url=OGL,
                scope='This published UK guidance narrative edition only; original nations/date metadata retained. Not current-law certification, worldwide applicability, individual agronomic prescription, expert factual calibration or a training/teacher grant.',
                formal_R1=0, formal_R3=0, formal_R4=0)
