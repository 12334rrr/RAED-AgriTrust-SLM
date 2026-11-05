"""Fail-closed active-pointer binding for the frozen R1 qualification release.

The frozen producer ``r1_auto_qualification.active()`` returns only a path and
does not verify the pointer's own bytes/mtime_ns/SHA-256 binding. Because that
module is bound as immutable evidence by the released manifest, this versioned
guard is used by every consumer instead; no frozen file is edited.
"""
import json
from pathlib import Path

from .data_completion import verify_binding

POINTER = 'data/manifests/active-r1-auto-qualification.json'
SCHEMA = 'active-r1-auto-qualification-v1'


def checked_ref(root):
    root = Path(root).resolve()
    ptr = root / POINTER
    if not ptr.is_file():
        raise ValueError('R1 auto qualification is not activated')
    data = json.loads(ptr.read_text(encoding='utf-8'))
    if data.get('schema_version') != SCHEMA:
        raise ValueError('unknown active R1 qualification pointer')
    ref = data.get('manifest')
    if not isinstance(ref, dict) or not all(
            k in ref for k in ('path', 'sha256', 'bytes', 'mtime_ns')):
        raise ValueError('malformed active R1 qualification pointer')
    verify_binding(root, ref)
    return ref


def open_qualification(root):
    from .r1_auto_qualification import Qualification
    root = Path(root).resolve()
    return Qualification(root, checked_ref(root))
