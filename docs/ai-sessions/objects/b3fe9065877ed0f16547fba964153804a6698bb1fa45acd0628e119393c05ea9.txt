"""Retain canonical failed attempts and respect subscription reset messages."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from uuid import uuid4
from zoneinfo import ZoneInfo

CANONICAL_RECEIPT = re.compile(r'[0-9a-f]{24}-(?:generate|review)\.receipt\.json')


def archive_failed_attempts(directory):
    directory = Path(directory)
    moved = []
    for path in sorted(directory.glob('*.receipt.json')):
        if not CANONICAL_RECEIPT.fullmatch(path.name):
            continue
        receipt = json.loads(path.read_text())
        if receipt.get('status') == 'succeeded':
            continue
        target = directory / 'failed-attempts' / uuid4().hex
        target.mkdir(parents=True, exist_ok=False)
        prefix = path.name.removesuffix('.receipt.json')
        for kind in ('receipt.json', 'request.json', 'result.json'):
            old = directory / (prefix + '.' + kind)
            if old.exists():
                new = target / old.name
                old.rename(new)
                moved.append(dict(original=str(old), retained=str(new)))
    return moved


def recovery_delay(reason, failed_at, now, attempt):
    fallback = min(1800, 60 * 2 ** min(max(attempt - 1, 0), 5))
    if 'usage limit' not in reason.lower():
        return fallback
    match = re.search(r'try again at\s+(\d{1,2}):(\d{2})\s*([AP]M)', reason, re.I)
    if match is None:
        return max(300, fallback)
    failed = datetime.fromisoformat(failed_at).astimezone(ZoneInfo('Asia/Shanghai'))
    local_now = now.astimezone(ZoneInfo('Asia/Shanghai'))
    hour = int(match[1]) % 12 + (12 if match[3].upper() == 'PM' else 0)
    reset = failed.replace(hour=hour, minute=int(match[2]), second=0, microsecond=0)
    if reset < failed:
        reset += timedelta(days=1)
    seconds = (reset - local_now).total_seconds()
    if seconds <= 0:
        return 0
    return int(seconds) + 30
