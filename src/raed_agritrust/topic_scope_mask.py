"""Corrected candidate mask for the frozen topic-scope releases (v2 adapter).

``topic_scope.py`` is bound as frozen evidence by five immutable releases
(``topic-scope-20261105-01/02/03`` and
``paragraph-topic-remediation-20261105-01/02``) and must not be edited.

That module imports ``verify`` from ``selection_view`` -- a binding-ref helper
that returns a verified Path -- but later defines its own module-level
``verify(root, manifest)`` for release verification. Python binds the later
definition, so the original ``apply_candidate_mask`` passed a binding *dict*
to the release verifier and raised ``TypeError`` in the live dashboard.

This adapter supplies the fixed implementation without modifying any frozen
producer. It uses the same immutable ``candidate-flags.sqlite``, the same
mask ordering (before BM25 N/DF, scoring, pagination, detail and parent
context merge), the same foreign-member fail-closed check and the same
support for a review-only view. Only binding resolution is corrected.
"""
import json
from pathlib import Path
import re

from .data_completion import verify_binding
from .selection_view import verify as verify_ref
from .topic_scope import CANDIDATE_DB, VERSION


def apply_candidate_mask(view, manifest_ref, review=False):
    """Mask ``selected`` before any statistics/search/context work."""
    root = view.root
    verify_binding(root, manifest_ref)
    manifest_path = verify_ref(root, manifest_ref)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('schema_version') != VERSION or manifest.get('formal_R1_granted') is not False:
        raise ValueError('topic mask not bound to the frozen topic scope release')
    ref = next((r for r in manifest['outputs'] if Path(r['path']).name == CANDIDATE_DB), None)
    if ref is None:
        raise ValueError('frozen topic candidate-flag database missing')
    dbpath = verify_ref(root, ref)
    view.db.execute('ATTACH DATABASE ? AS topicscopedb', (dbpath.as_uri() + '?mode=ro',))
    attached = {row[1] for row in view.db.execute('PRAGMA database_list')}
    source_table = 'frozen.selected' if 'frozen' in attached else 'main.selected'
    if view.db.execute('SELECT count(*) FROM topicscopedb.flags f WHERE NOT EXISTS('
                       'SELECT 1 FROM ' + source_table + ' s WHERE s.cid=f.cid AND s.pkey=f.pkey AND s.row_sha=f.row_sha)').fetchone()[0]:
        raise ValueError('foreign topic flagged members')
    view.db.execute('PRAGMA query_only=OFF')
    sql = view.db.execute("SELECT sql FROM sqlite_temp_master WHERE type='view' AND name='selected'").fetchone()
    if sql is None:
        raise ValueError('candidate view has no maskable selected view')
    view.db.execute('CREATE TEMP VIEW pre_topic_selected AS ' + re.split(r'\bAS\b', sql[0], maxsplit=1, flags=re.I)[1])
    view.db.execute('DROP VIEW selected')
    view.db.execute('CREATE TEMP VIEW selected AS SELECT s.* FROM pre_topic_selected s WHERE '
                    + ('' if review else 'NOT ') + 'EXISTS(SELECT 1 FROM topicscopedb.flags f WHERE f.cid=s.cid)')
    view.db.execute('PRAGMA query_only=ON')
    view.allowed = {}
    view.n, view.total_length = view.db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone()
    view.topic_manifest = manifest_ref
    return view
