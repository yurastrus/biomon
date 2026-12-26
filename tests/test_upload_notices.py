# SPDX-License-Identifier: AGPL-3.0-only
"""Notices about finished photo and audio uploads: real SQL on a temporary PostgreSQL."""
import json
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text

from app.utils import upload_notices as un

SCHEMA = """
DROP SCHEMA public CASCADE; CREATE SCHEMA public;
CREATE TABLE locations (id int, name text, location_id int, location_name text);
CREATE TABLE location_institutions (location_id int, institution_id int);
CREATE TABLE upload_batches (id text, status text, total_files int, uploaded_by_id int, location_id int,
    created_at timestamp, completed_at timestamp, error_message text);
CREATE TABLE photos (upload_batch_id text, observation_id int, system_filename text, captured_at timestamptz);
CREATE TABLE audio_uploads (id serial, location_id int, uploaded_by int, size_bytes bigint, duration_s real,
    recorded_at timestamptz, uploaded_at timestamptz);
INSERT INTO locations VALUES (1, 'Став <1>', 1, 'Став <1>'), (2, 'Ліс', 2, 'Ліс');
INSERT INTO location_institutions VALUES (1, 990), (2, 990);
"""


@pytest.fixture(scope='module')
def pg():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='notices_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def env(app, pg, tmp_path, monkeypatch):
    with pg.begin() as c:
        c.exec_driver_sql(SCHEMA)
    monkeypatch.setattr(app, 'instance_path', str(tmp_path))
    monkeypatch.setitem(app.config, 'CAMERA_TRAP_CONFIG',
                        dict(app.config['CAMERA_TRAP_CONFIG'], UPLOAD_PATH=str(tmp_path)))

    def names(items):
        for it in items:
            it['user'], it['institution'] = f"user{it['user_id']}", 'Заповідник'
    monkeypatch.setattr(un, '_name_people_and_institutions', names)
    box = type('Box', (), {'sent': [], 'ok': True, 'pg': pg, 'dir': tmp_path})()

    def send(message, channel):
        if box.ok:
            box.sent.append(message)
        return box.ok
    monkeypatch.setattr(un, 'send_notification_now', send)
    box.run = lambda **kw: un.run(pg.connect, pg.connect, echo=lambda *_: None, **kw)
    with app.app_context():
        yield box


def add_batch(box, bid, files=3, total=None, status='completed', error=None, loc=1, user=7, age_min=0):
    now = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=age_min) + timedelta(seconds=1)
    with box.pg.begin() as c:
        c.execute(text('INSERT INTO upload_batches VALUES (:i, :s, :t, :u, :l, :a, :b, :e)'),
                  {'i': bid, 's': status, 't': files if total is None else total, 'u': user, 'l': loc,
                   'a': now - timedelta(minutes=2), 'b': now, 'e': error})
        for n in range(files):
            c.execute(text('INSERT INTO photos VALUES (:b, :o, :f, :t)'),
                      {'b': bid, 'o': n // 2, 'f': f'{bid}_{n}.jpg', 't': f'2026-10-0{n + 1} 12:00+00'})


def add_audio(box, n=2, loc=1, user=7, ago_min=60):
    with box.pg.begin() as c:
        c.execute(text("""INSERT INTO audio_uploads (location_id, uploaded_by, size_bytes, duration_s, recorded_at, uploaded_at)
            SELECT :l, :u, 600000000, 3600, '2026-05-01 04:00+00'::timestamptz + g * interval '1 day',
                   now() - make_interval(mins => :m) FROM generate_series(1, :n) g"""),
                  {'l': loc, 'u': user, 'm': ago_min, 'n': n})


def test_first_run_announces_nothing(env):
    add_batch(env, 'old', age_min=30)
    add_audio(env)
    assert env.run() == 0
    assert env.run() == 0
    assert env.sent == []


def test_photo_batch_is_reported_once_with_its_facts(env):
    env.run()
    folder = env.dir / 'pending_photos' / 'thumbnails'
    folder.mkdir(parents=True)
    (folder / 'b1_0.jpg').write_bytes(b'x' * 2_500_000)
    add_batch(env, 'b1')
    assert env.run() == 1
    assert env.run() == 0
    msg = env.sent[0]
    for part in ('user7', 'Став &lt;1&gt;', 'Заповідник', '3 фото, серій: 2, лише мініатюри', '2,5 МБ',
                 '01.10.2026 - 03.10.2026', '✅ Усе завантажено успішно'):
        assert part in msg


def test_missing_photos_and_failure_are_not_called_success(env):
    env.run()
    add_batch(env, 'gap', files=3, total=5)
    env.run()
    assert '3 фото із 5' in env.sent[0] and '⚠️ Не збережено 2' in env.sent[0]
    add_batch(env, 'bad', status='failed', error='disk <full>')
    env.run()
    assert '❌ Не завершено: disk &lt;full&gt;' in env.sent[1]
    assert not any('✅' in m for m in env.sent)


def test_retried_batch_is_reported_again(env):
    env.run()
    add_batch(env, 'r', status='failed', error='x')
    env.run()
    with env.pg.begin() as c:
        c.exec_driver_sql("UPDATE upload_batches SET status = 'completed'")
    env.run()
    assert len(env.sent) == 2 and '✅' in env.sent[1]


def test_many_batches_of_one_person_make_one_message_problems_first(env):
    env.run()
    for i in range(20):
        add_batch(env, f'm{i}', files=1)
    add_batch(env, 'zbad', files=1, status='failed', error='boom')
    add_batch(env, 'other', user=8)
    assert env.run() == 2
    big = next(m for m in env.sent if 'user7' in m)
    assert 'наборів: 21' in big and '… і ще 9' in big and 'boom' in big
    assert len(big) < 2000


def test_audio_waits_for_the_end_of_the_set(env):
    env.run()
    add_audio(env, ago_min=60)
    add_audio(env, n=1, ago_min=3)                 # still arriving
    assert env.run() == 0
    with env.pg.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET uploaded_at = uploaded_at - interval '30 min'")
    assert env.run() == 1
    assert '3 аудіо, 3 год запису' in env.sent[0] and '1,8 ГБ' in env.sent[0]
    assert 'Файли прийнято' in env.sent[0]
    add_audio(env, n=4, ago_min=20)                # the rest after a pause: only the new files
    env.run()
    assert '4 аудіо' in env.sent[1]
    assert env.run() == 0


def test_audio_of_two_locations_is_followed_separately(env):
    env.run()
    add_audio(env, loc=1, ago_min=2)
    add_audio(env, loc=2, ago_min=40)              # newer ids, finished first
    env.run()
    assert len(env.sent) == 1 and 'Ліс' in env.sent[0]
    with env.pg.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET uploaded_at = now() - interval '1 hour'")
    env.run()
    assert len(env.sent) == 2 and 'Став' in env.sent[1]


def test_undelivered_notice_is_sent_later(env):
    env.run()
    add_batch(env, 'b')
    add_audio(env)
    env.ok = False
    assert env.run() == 0
    env.ok = True
    assert env.run() == 2


def test_dry_run_sends_and_remembers_nothing(env):
    env.run()
    before = json.load(open(os.path.join(env.dir, 'upload_notices.json')))
    add_batch(env, 'b')
    assert env.run(dry_run=True) == 1
    assert env.run(dry_run=True, since_hours=5) == 1
    assert env.sent == [] and json.load(open(os.path.join(env.dir, 'upload_notices.json'))) == before


def test_one_database_down_does_not_block_the_other(env):
    env.run()
    add_audio(env)

    def broken():
        raise RuntimeError('ct_db is down')
    with pytest.raises(RuntimeError):
        un.run(broken, env.pg.connect, echo=lambda *_: None)
    assert len(env.sent) == 1 and 'аудіо' in env.sent[0]


def test_span_over_midnight_in_kyiv():
    a = datetime(2026, 12, 25, 21, 50)
    assert un.span_text(a, a + timedelta(minutes=20)) == '25.12.2026 23:50 - 26.12.2026 00:10'
