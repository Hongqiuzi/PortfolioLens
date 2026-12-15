"""Small local cache: delivered events, not a log of everything returned by RSS."""
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from scripts.dataset import ROOT

CHINA_TIME = timezone(timedelta(hours=8))
RETENTION = timedelta(days=14)


def _moment(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError('Local history must contain time zones.')
    return stamp


class BriefHistory:
    """Keep one dated snapshot and a two-week delivery ledger per topic on this device."""

    def __init__(self, directory=None):
        self.directory = Path(directory or os.getenv('PORTFOLIOLENS_CACHE_DIR') or ROOT / '.runtime/briefs')
        self.lock = Lock()

    def _load(self, path, topic, now):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            previous = data['brief']
            if (data['version'] == 1 and previous['topic'] == topic and previous['items']
                    and all(isinstance(item, dict) and 'event_id' in item for item in previous['items'])
                    and isinstance(data['ledger'], dict)
                    and now - _moment(previous['fetched_at']) <= RETENTION):
                return previous, data['ledger']
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            pass
        return None, {}

    def _write(self, path, brief, ledger):
        temp = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf-8', delete=False) as handle:
                temp = Path(handle.name)
                json.dump({'version': 1, 'brief': brief, 'ledger': ledger}, handle,
                          ensure_ascii=False, allow_nan=False)
            temp.replace(path)
        except OSError:
            brief['history_note'] = '本机记录暂时无法保存。'
        finally:
            if temp:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    def finish(self, brief, stories, now, select):
        topic = brief['topic']
        path = self.directory / (hashlib.sha256(topic.encode()).hexdigest() + '.json')
        with self.lock:
            previous, ledger = self._load(path, topic, now)
            if previous and _moment(previous['fetched_at']) > now:
                # Never roll back the cache if two simultaneous refreshes finish out of order.
                brief['items'] = select(stories)
                return brief
            if previous and (not brief['seen'] or (not stories and brief['unavailable'])):
                # Only a failed/incomplete fetch is eligible, not a valid "nothing relevant" or a different topic.
                return {**previous, 'cached': True, 'cached_at': previous['fetched_at'], 'status': 'partial',
                        'refresh_attempt_at': now.isoformat(), 'unavailable': brief['unavailable'],
                        'source_health': brief['source_health'], 'ranker_note': '本次没有可用更新，显示上次成功简报。'}

            day = now.astimezone(CHINA_TIME).date().isoformat()
            cutoff = (now - RETENTION).astimezone(CHINA_TIME).date().isoformat()
            ledger = {key: entry for key, entry in ledger.items()
                      if isinstance(entry, dict) and isinstance(entry.get('day'), str)
                      and cutoff <= entry['day'] <= day and 'stage' in entry}
            for story in stories:
                old = ledger.get(story['event_id'])
                if old:
                    if old['stage'] != story['event_stage']:
                        story['change'] = 'update'
                        story['previous_stage'] = old['stage']
                    else:
                        story['change'] = 'seen'
                        story['shown_on'] = old['day']
            brief['items'] = select(stories)
            if brief['items']:
                for item in brief['items']:
                    if item['change'] != 'seen':
                        ledger[item['event_id']] = {'day': day, 'stage': item['event_stage']}
                self._write(path, brief, ledger)
            return brief
