"""Typed GOV.UK Content API projection for quarantined agricultural material.

API JSON pointers and HTML hashes retain the source of each projection. This
module grants no indexing rights and does not classify UK rules as universal
agronomic advice. Attachments, images and external links are not fetched.
"""
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

from .data_pipeline.contract import digest, text_hash

VERSION = 'govuk-content-quarantine-v1'


def content_path(value):
    """Accept canonical local GOV.UK page paths, never arbitrary API targets."""
    if not isinstance(value, str) or not re.fullmatch(r'/[A-Za-z0-9/_-]+', value):
        raise ValueError('unsupported GOV.UK content path')
    if '..' in value or '//' in value or value.startswith('/api/'):
        raise ValueError('unsafe GOV.UK content path')
    return value


def search_paths(payload):
    paths = []
    for item in payload['results']:
        value = item.get('link', '')
        if value.startswith('https://www.gov.uk/'):
            value = urlsplit(value).path
        try:
            paths.append(content_path(value))
        except ValueError:
            continue
    return sorted(set(paths))


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pieces = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self.hidden += 1
        if not self.hidden and tag in ('p', 'div', 'li', 'tr', 'br', 'h1', 'h2', 'h3', 'h4', 'td', 'th'):
            self.pieces.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self.hidden:
            self.hidden -= 1
        if not self.hidden and tag in ('p', 'div', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'td', 'th'):
            self.pieces.append('\n')

    def handle_data(self, data):
        if not self.hidden:
            self.pieces.append(data)


def html_text(value):
    parser = _Text()
    parser.feed(value)
    parser.close()
    return '\n'.join(' '.join(line.split()) for line in ''.join(parser.pieces).splitlines() if line.strip())


def project(payload, *, requested_path, source_path, source_sha256):
    requested_path = content_path(requested_path)
    actual = content_path(payload['base_path'])
    if actual != requested_path:
        raise ValueError('Content API returned another canonical page')
    if not payload.get('content_id') or payload.get('locale') != 'en':
        raise ValueError('missing identity or unsupported language')
    details = payload.get('details') or {}
    fields = []
    if isinstance(details.get('body'), str):
        fields.append(('/details/body', details['body']))
    for i, part in enumerate(details.get('parts') or []):
        if isinstance(part, dict) and isinstance(part.get('body'), str):
            fields.append((f'/details/parts/{i}/body', part['body']))
    bodies = [dict(json_pointer=pointer, html_sha256=text_hash(value), text=html_text(value))
              for pointer, value in fields]
    bodies = [body for body in bodies if body['text']]
    text = '\n\n'.join(body['text'] for body in bodies)
    return dict(schema_version=VERSION, record_id=digest([payload['content_id'], source_sha256, VERSION]),
                source_family='govuk:' + payload['content_id'], content_id=payload['content_id'],
                canonical_url='https://www.gov.uk' + actual, title=payload.get('title'),
                document_type=payload.get('document_type'), language='en',
                public_updated_at=payload.get('public_updated_at'),
                first_published_at=payload.get('first_published_at'),
                withdrawn_notice=payload.get('withdrawn_notice'),
                national_applicability=details.get('national_applicability'),
                source_path=source_path, source_sha256=source_sha256,
                text=text, text_sha256=text_hash(text), body_fields=bodies,
                attachments_discovered=len(details.get('attachments') or []),
                attachments_downloaded=0, region_scope='UK source; exact nations and effective dates require review',
                split='unassigned_pending_global_family_and_near_duplicate_review',
                rights={key: ('yes' if key == 'download' else 'unknown') for key in
                        ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')},
                quality_status='unreviewed_typed_projection',
                role='official_content_quarantined' if text else 'discovery_metadata_only',
                formal_R1=0, formal_R3=0, formal_R4=0)
