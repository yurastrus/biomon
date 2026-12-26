# SPDX-License-Identifier: AGPL-3.0-only
"""Telegram/Discord notices about finished uploads: camera-trap photos and PAM audio.

Run from cron (``flask upload-notices``). It reads both databases instead of hooking into the
upload routes, because
* a camera-trap batch may be closed by any host or script that shares ct_db;
* audio arrives file by file and nothing marks the end of a set: the set is taken as complete
  when a location got no new file for ``AUDIO_QUIET_MIN`` minutes. After a longer pause (server
  disk full, laptop closed) the rest comes as a second notice.

What was already reported is kept in ``instance/upload_notices.json``. The first run only
notes the current state, so old uploads are never announced. The state moves on only after a
messenger accepted the text, so an outage delays a notice instead of losing it.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import text

from app.extensions import db
from app.models import Institution, User

from .notifications import CH_BIOMON, send_notification_now

KYIV = ZoneInfo('Europe/Kyiv')
AUDIO_QUIET_MIN = 15
MAX_LINES = 12          # a Discord message holds 2000 characters
KEEP_DAYS = 3           # how long reported photo batches are remembered


# ── Text ─────────────────────────────────────────────────────────────────────

def size_text(n):
    for unit, step in (('ГБ', 1e9), ('МБ', 1e6)):
        if n >= step:
            return f'{n / step:.1f}'.replace('.', ',') + f' {unit}'
    return f'{n / 1e3:.0f} КБ'


def count_text(n):
    return f'{n:,}'.replace(',', ' ')


def _kyiv(t):
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(KYIV)


def span_text(start, end):
    """Upload time in Kyiv: one date when both ends fall on the same day."""
    a, b = _kyiv(start), _kyiv(end)
    if a.date() == b.date():
        return f'{a:%d.%m.%Y}, {a:%H:%M}' + (f'-{b:%H:%M}' if f'{a:%H:%M}' != f'{b:%H:%M}' else '')
    return f'{a:%d.%m.%Y %H:%M} - {b:%d.%m.%Y %H:%M}'


def days_text(first, last):
    """Recording dates. Camera and recorder clocks are stored as they were: no conversion."""
    if not first:
        return 'невідомі'
    a, b = f'{first:%d.%m.%Y}', f'{last:%d.%m.%Y}'
    return a if a == b else f'{a} - {b}'


def _outcome(item):
    if item['error'] is not None:
        return f"❌ Не завершено: {escape(item['error'][:300] or 'причина невідома')}"
    if item['missing'] > 0:
        return f"⚠️ Не збережено {count_text(item['missing'])} (дублікати або помилки)"
    if item['kind'] == 'audio':     # the server cannot know how many files the person meant to send
        return '✅ Файли прийнято й поставлено в чергу на обробку'
    return '✅ Усе завантажено успішно'


def _amount(item):
    return f"{count_text(item['files'])} {'фото' if item['kind'] == 'photo' else 'аудіо'}"


def compose(items):
    """One message for uploads of one kind by one person."""
    photo = items[0]['kind'] == 'photo'
    lines = ['📷 <b>Нові фото у фотопастках</b>' if photo else '🎙 <b>Нові аудіо для обробки</b>', '',
             f"<b>Користувач:</b> {escape(items[0]['user'])}"]
    if len(items) == 1:
        it = items[0]
        lines += [f"<b>Локація:</b> {escape(it['location'])}",
                  f"<b>Установа:</b> {escape(it['institution'])}",
                  f"<b>Кількість:</b> {_amount(it)}{it['detail']}",
                  f"<b>{'Обсяг на сервері' if photo else 'Обсяг'}:</b> {size_text(it['bytes'])}",
                  f"<b>Дати {'зйомки' if photo else 'запису'}:</b> {days_text(it['first'], it['last'])}",
                  f"<b>Час завантаження:</b> {span_text(it['start'], it['end'])}",
                  '', _outcome(it)]
        return '\n'.join(lines)
    total = dict(items[0], files=sum(i['files'] for i in items))
    lines += [f'<b>Разом:</b> {_amount(total)}, {size_text(sum(i["bytes"] for i in items))}, '
              f'наборів: {len(items)}',
              f"<b>Час завантаження:</b> {span_text(min(i['start'] for i in items), max(i['end'] for i in items))}",
              '']
    # Problems first, so that the cut-off never hides them.
    ordered = sorted(items, key=lambda i: (i['error'] is None, i['missing'] <= 0))
    for it in ordered[:MAX_LINES]:
        bad = it['error'] is not None or it['missing'] > 0
        lines.append(f"{_outcome(it) if bad else '✅'} {escape(it['location'][:60])} "
                     f"({escape(it['institution'][:40])}): {_amount(it)}")
    if len(items) > MAX_LINES:
        lines.append(f'… і ще {len(items) - MAX_LINES}')
    return '\n'.join(lines)


# ── Reading ──────────────────────────────────────────────────────────────────

def _stored_bytes(names):
    """(bytes, has originals) of the photos on disk. The size sent by the browser is not recorded."""
    root = (current_app.config.get('CAMERA_TRAP_CONFIG') or {}).get('UPLOAD_PATH')
    total, originals = 0, False
    for folder in ('raw', 'thumbnails') if root else ():
        for name in names:
            try:
                total += os.path.getsize(os.path.join(root, 'pending_photos', folder, name))
                originals = originals or folder == 'raw'
            except OSError:
                pass
    return total, originals


def photo_batches(conn, since):
    """Batches closed (well or badly) after ``since`` (naive UTC, like ``completed_at``)."""
    rows = conn.execute(text("""
        SELECT b.id, b.status, b.total_files, b.uploaded_by_id, b.created_at, b.completed_at,
               b.error_message, l.name AS location,
               ARRAY(SELECT li.institution_id FROM location_institutions li
                     WHERE li.location_id = b.location_id ORDER BY 1) AS institution_ids
        FROM upload_batches b LEFT JOIN locations l ON l.id = b.location_id
        WHERE b.status IN ('completed', 'failed') AND b.completed_at > :since
        ORDER BY b.completed_at, b.id"""), {'since': since}).all()
    return [{'key': f'{r.id}:{r.status}', 'row': r} for r in rows]


def _photo_item(conn, r):
    p = conn.execute(text("""
        SELECT array_agg(system_filename) AS names, count(DISTINCT observation_id) AS series,
               min(captured_at) FILTER (WHERE captured_at >= '1901-01-01') AS first,
               max(captured_at) FILTER (WHERE captured_at >= '1901-01-01') AS last
        FROM photos WHERE upload_batch_id = :b"""), {'b': r.id}).one()
    names = p.names or []
    size, originals = _stored_bytes(names)
    detail = (f' із {count_text(r.total_files)}' if (r.total_files or 0) > len(names) else '') \
        + f', серій: {count_text(p.series)}' + (', з оригіналами' if originals else ', лише мініатюри')
    return {'kind': 'photo', 'user_id': r.uploaded_by_id, 'location': r.location or '?',
            'institution_ids': list(r.institution_ids), 'files': len(names), 'detail': detail,
            'bytes': size, 'first': p.first, 'last': p.last, 'start': r.created_at, 'end': r.completed_at,
            'missing': (r.total_files or 0) - len(names),
            'error': (r.error_message or '') if r.status == 'failed' else None}


def audio_sets(conn, default_id, seen):
    """Files after the last reported one, per location and person, once the location is quiet.

    A set still arriving is left for a later run. ``seen``: 'location:user' -> last reported id."""
    rows = conn.execute(text("""
        WITH seen AS (SELECT key, value::bigint AS id FROM jsonb_each_text(CAST(:seen AS jsonb)))
        SELECT u.location_id, u.uploaded_by, count(*) AS files, sum(u.size_bytes) AS bytes,
               sum(u.duration_s) AS seconds, min(u.recorded_at) AS first, max(u.recorded_at) AS last,
               min(u.uploaded_at) AS start, max(u.uploaded_at) AS "end", max(u.id) AS last_id,
               l.location_name AS location,
               ARRAY(SELECT li.institution_id FROM location_institutions li
                     WHERE li.location_id = u.location_id ORDER BY 1) AS institution_ids
        FROM audio_uploads u
        JOIN locations l ON l.location_id = u.location_id
        LEFT JOIN seen s ON s.key = u.location_id || ':' || COALESCE(u.uploaded_by, 0)
        WHERE u.id > COALESCE(s.id, :default_id)
        GROUP BY u.location_id, u.uploaded_by, l.location_name
        HAVING max(u.uploaded_at) < now() - make_interval(mins => :quiet)
        ORDER BY max(u.uploaded_at)"""),
        {'seen': json.dumps(seen), 'default_id': default_id, 'quiet': AUDIO_QUIET_MIN}).all()
    return [{'kind': 'audio', 'key': f'{r.location_id}:{r.uploaded_by or 0}', 'last_id': r.last_id,
             'user_id': r.uploaded_by, 'location': r.location or '?',
             'institution_ids': list(r.institution_ids), 'files': r.files,
             'detail': f', {count_text(round((r.seconds or 0) / 3600))} год запису',
             'bytes': int(r.bytes or 0), 'first': r.first, 'last': r.last, 'start': r.start, 'end': r.end,
             'missing': 0, 'error': None} for r in rows]


def _name_people_and_institutions(items):
    for it in items:
        user = db.session.get(User, it['user_id']) if it['user_id'] else None
        it['user'] = (user.username if user.full_name == user.username
                      else f'{user.full_name} ({user.username})') if user else 'невідомий'
        names = [i.label('uk') for i in (db.session.get(Institution, n) for n in it['institution_ids']) if i]
        it['institution'] = ', '.join(names) or 'не вказано'


# ── State and the run itself ─────────────────────────────────────────────────

def _state_path():
    return os.path.join(current_app.instance_path, 'upload_notices.json')


def _save(state):
    os.makedirs(current_app.instance_path, exist_ok=True)
    tmp = _state_path() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f)
    os.replace(tmp, _state_path())


def _load():
    """The state, or None on the first run. A damaged file raises: guessing would flood the chat."""
    try:
        with open(_state_path(), encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def _by_person(items):
    groups = {}
    for it in items:
        groups.setdefault(it['user_id'], []).append(it)
    return groups.values()


def _photos(conn, state, now, since=None):
    window = since or max(datetime.fromisoformat(state['photos_from']), now - timedelta(days=KEEP_DAYS))
    fresh = [b for b in photo_batches(conn, window) if since or b['key'] not in state['photos_done']]
    return [dict(_photo_item(conn, b['row']), key=b['key']) for b in fresh]


def run(ct_connect, pam_connect, dry_run=False, since_hours=None, echo=print):
    """Report finished uploads. Returns the number of messages.

    ``since_hours`` (dry run only): show the uploads of the last hours, ignoring the state."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    state, sent, failed = _load(), 0, []
    if state is None and not dry_run:
        with pam_connect() as conn:
            last_id = conn.execute(text('SELECT COALESCE(max(id), 0) FROM audio_uploads')).scalar()
        _save({'photos_from': now.isoformat(), 'photos_done': {}, 'audio_from': last_id, 'audio_done': {}})
        echo('First run: the current state is noted, nothing sent.')
        return 0
    if state is None and since_hours is None:
        echo('No state yet: the first real run will note it.')
        return 0

    def photo_items():
        with ct_connect() as conn:
            return _photos(conn, state, now, now - timedelta(hours=since_hours) if since_hours else None)

    def audio_items():
        with pam_connect() as conn:
            if since_hours:
                first = conn.execute(text("""SELECT COALESCE(min(id) - 1, 2147483647) FROM audio_uploads
                    WHERE uploaded_at > now() - make_interval(hours => :h)"""), {'h': since_hours}).scalar()
                return audio_sets(conn, first, {})
            return audio_sets(conn, state['audio_from'], state['audio_done'])

    # One database being down must not hold back the notices of the other.
    for read in (photo_items, audio_items):
        try:
            items = read()
        except Exception as exc:
            current_app.logger.exception('upload notices: %s failed', read.__name__)
            failed.append(exc)
            continue
        _name_people_and_institutions(items)
        for group in _by_person(items):
            message = compose(group)
            if dry_run:
                echo(message + '\n' + '-' * 40)
                sent += 1
                continue
            if not send_notification_now(message, channel=CH_BIOMON):
                echo('Not delivered, next run tries again.')
                continue
            sent += 1
            for it in group:
                if it['kind'] == 'photo':
                    state['photos_done'][it['key']] = now.isoformat()
                else:
                    state['audio_done'][it['key']] = it['last_id']
            _save(state)
            echo(f"{now:%Y-%m-%d %H:%M} UTC: {group[0]['kind']}, {group[0]['user']}, {len(group)} set(s)")
    if not dry_run:
        old = (now - timedelta(days=KEEP_DAYS + 1)).isoformat()
        kept = {k: v for k, v in state['photos_done'].items() if v > old}
        if len(kept) != len(state['photos_done']):
            state['photos_done'] = kept
            _save(state)
    if failed:
        raise failed[0]
    return sent
