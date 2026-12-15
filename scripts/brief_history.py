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
EARLY_STAGES = {'拟议', '计划 / 预期', '尚未确认', '报道线索', '股东会通知'}
CONFIRMED_STAGES = {'获批', '董事会已通过', '股东会已通过', '中标', '签约', '交付'}


def _moment(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError('Local history must contain time zones.')
    return stamp


class BriefHistory:
    """Keep one dated snapshot and a two-week delivery ledger per topic on this device."""

    def __init__(self, directory=None, *, day_zone=CHINA_TIME):
        self.directory = Path(directory or os.getenv('PORTFOLIOLENS_CACHE_DIR') or ROOT / '.runtime/briefs')
        self.day_zone = day_zone
        self.lock = Lock()

    def _load(self, path, topic, now):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            previous = data['brief']
            if (data['version'] == 2 and previous['topic'] == topic and isinstance(previous['items'], list)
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
                json.dump({'version': 2, 'brief': brief, 'ledger': ledger}, handle,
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
            if previous and previous['items'] and (not brief['seen'] or (not stories and brief['unavailable'])):
                # Only a failed/incomplete fetch is eligible, not a valid "nothing relevant" or a different topic.
                return {**previous, 'cached': True, 'cached_at': previous['fetched_at'], 'status': 'partial',
                        'refresh_attempt_at': now.isoformat(), 'unavailable': brief['unavailable'],
                        'source_health': brief['source_health'], 'ranker_note': '本次没有可用更新，显示上次成功简报。'}

            day = now.astimezone(self.day_zone).date().isoformat()
            cutoff = (now - RETENTION).astimezone(self.day_zone).date().isoformat()
            ledger = {key: entry for key, entry in ledger.items()
                      if isinstance(entry, dict) and isinstance(entry.get('day'), str)
                      and cutoff <= entry['day'] <= day and isinstance(entry.get('story'), dict)
                      and entry['story'].get('event_id') == key and 'event_stage' in entry['story']}
            for story in stories:
                old = ledger.get(story['event_id'])
                if old:
                    known = old['story']
                    try:
                        newer = _moment(story['published']) > _moment(known['published'])
                    except (ValueError, TypeError, OverflowError, KeyError):
                        continue
                    stage_changed = known['event_stage'] != story['event_stage']
                    unsupported_reversal = (known['event_stage'] in CONFIRMED_STAGES
                                            and story['event_stage'] in EARLY_STAGES
                                            and not story.get('verification_url'))
                    if newer and stage_changed and not unsupported_reversal:
                        story['change'] = 'update'
                        story['previous_stage'] = known['event_stage']
                    else:
                        if known['event_stage'] != story['event_stage']:
                            # A feed can lose the newest result temporarily. Do not invent a reversal.
                            story.clear()
                            story.update(known)
                        story['change'] = 'seen'
                        story['shown_on'] = old['day']
            brief['items'] = select(stories)
            # A successful "no matches" invalidates a previous populated snapshot,
            # but never let an outage or missing coverage erase the last good result.
            if brief['items'] or (brief['status'] == 'live' and previous):
                for item in brief['items']:
                    if item['change'] != 'seen':
                        ledger[item['event_id']] = {'day': day, 'story': item}
                self._write(path, brief, ledger)
            return brief
