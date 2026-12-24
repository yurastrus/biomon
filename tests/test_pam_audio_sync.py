# SPDX-License-Identifier: AGPL-3.0-only
"""Server-side audio, stage 4: the sync API and the client on the owner's computer."""
import base64
import hashlib
import os
import shutil
import tempfile
import urllib.error
from datetime import datetime
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text

from app.extensions import limiter
from app.pam import audio_ingest as ai
from app.pam import audio_retention as ar

SCHEMA = """
CREATE TABLE locations (location_id serial PRIMARY KEY, location_name text,
    location_name_en text, lat real, lon real);
CREATE TABLE recordings (recording_id serial PRIMARY KEY, filename varchar UNIQUE NOT NULL,
    location_id int NOT NULL, datetime_start timestamptz, duration_minutes numeric DEFAULT 5);
CREATE TABLE location_institutions (location_id int, institution_id int);
CREATE TABLE pam_settings (key text PRIMARY KEY, value text, updated_at timestamp, updated_by text);
INSERT INTO locations (location_name, lat, lon) VALUES ('Pond: east', 49.93, 23.72);
"""


@pytest.fixture(scope='module')
def pg_engine():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='pamsync_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def env(app, pg_engine, tmp_path):
    sql = ''.join(open(os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations', name),
                       encoding='utf-8').read() for name in ('0020_audio_ingest.sql', '0021_audio_no_copy.sql'))
    with pg_engine.begin() as c:
        c.exec_driver_sql('DROP SCHEMA public CASCADE; CREATE SCHEMA public;' + SCHEMA)
        c.exec_driver_sql(sql.replace('BEGIN;', '').replace('COMMIT;', ''))
    app.config['PAM_AUDIO_PATH'] = str(tmp_path / 'audio')
    with patch('app.pam.audio_sync_routes.get_pam_db_connection', side_effect=pg_engine.connect), \
            patch('app.pam.audio_routes.get_pam_db_connection', side_effect=pg_engine.connect):
        yield pg_engine


def add_file(app, engine, minute=0, payload=b'FLAC-BYTES' * 1000, done=True, cut=True):
    t = datetime(2026, 10, 1, 12, minute)
    stored = ai.stored_name_for(1, t)
    with open(os.path.join(ai.inbox_dir(app), stored), 'wb') as f:
        f.write(payload)
    with engine.begin() as c:
        uid = ai.enqueue(c, original_name=f'POND_{t:%Y%m%d_%H%M%S}.WAV', stored_name=stored,
                         location_id=1, recorded_at=t, duration_s=300, sample_rate=24000, channels=1,
                         size_bytes=len(payload), user_id=1, sha256=hashlib.sha256(payload).hexdigest())
        if done:
            c.execute(text("UPDATE audio_uploads SET status = 'done', finished_at = now(), "
                           "cut_at = CASE WHEN :cut THEN now() END WHERE id = :i"), {'i': uid, 'cut': cut})
    return uid, payload


def basic(username, password='pass'):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()}


@pytest.fixture
def people(env, make_user, db_session):
    """An admin, a manager of institution A (owns location 1), a manager of institution B, a verifier."""
    from app.models import Institution, UserInstitution
    out = {'admin': make_user(username='adm', roles=('admin',))}
    for name in ('a', 'b'):
        inst = Institution(name_uk=f'Inst {name}', code=f'I-{name}')
        db_session.add(inst)
        db_session.flush()
        u = make_user(username=f'mgr_{name}', roles=('manager',))
        u.institution_links.append(UserInstitution(institution_id=inst.id, can_view_pam=True, can_manage_pam=True))
        out[name] = inst
    out['verifier'] = make_user(username='ver', roles=('pam_verifier',))
    db_session.commit()
    with env.begin() as c:
        c.execute(text('INSERT INTO location_institutions VALUES (1, :i)'), {'i': out['a'].id})
    return out


@pytest.mark.integration
def test_sync_is_admin_only_and_lists_every_file(app, env, client, people):
    f1, _ = add_file(app, env, 0)
    add_file(app, env, 5, done=False)                  # still queued
    add_file(app, env, 10, cut=False)                  # classified, segments not cut yet
    r = client.get('/uk/api/pam/audio/sync/list', headers=basic('adm'))
    assert [f['id'] for f in r.get_json()['files']] == [f1]
    assert r.get_json()['files'][0]['location_name'] == 'Pond: east' and len(r.get_json()['files'][0]['sha256']) == 64
    for who in ('mgr_a', 'mgr_b', 'ver'):                # managers only upload; they never download
        assert client.get('/uk/api/pam/audio/sync/list', headers=basic(who)).status_code == 403


@pytest.mark.integration
def test_credentials_are_required(app, env, client, people):
    uid, payload = add_file(app, env)
    assert client.get('/uk/api/pam/audio/sync/list').status_code == 401
    assert client.get('/uk/api/pam/audio/sync/list', headers=basic('adm', 'wrong')).status_code == 401
    assert client.get('/uk/api/pam/audio/sync/list', headers=basic('nobody')).status_code == 401
    body = {'sha256': hashlib.sha256(payload).hexdigest(), 'size': len(payload)}
    for h in (None, basic('adm', 'wrong')):
        limiter.reset()                                  # refused logins are limited (tested below)
        assert client.get(f'/uk/api/pam/audio/sync/{uid}/file', headers=h).status_code == 401
        assert client.post(f'/uk/api/pam/audio/sync/{uid}/ack', headers=h, json=body).status_code == 401
    # a manager of the file's own institution still cannot download or confirm it
    assert client.get(f'/uk/api/pam/audio/sync/{uid}/file', headers=basic('mgr_a')).status_code == 403
    assert client.post(f'/uk/api/pam/audio/sync/{uid}/ack', headers=basic('mgr_a'), json=body).status_code == 403
    with env.connect() as c:
        assert c.execute(text('SELECT synced_at FROM audio_uploads')).scalar() is None


def flac_bytes(seconds=2, rate=24000):
    import io
    import numpy as np
    import soundfile as sf
    buf = io.BytesIO()
    sf.write(buf, np.zeros(rate * seconds, dtype='int16'), rate, format='FLAC', subtype='PCM_16')
    return buf.getvalue()


def upload(client, who, name='POND_20261002_080000.WAV', location=1, body=None):
    return client.post('/uk/api/pam/audio/upload', data=body if body is not None else flac_bytes(),
                       headers={**basic(who), 'X-Original-Name': name, 'X-Location-Id': str(location),
                                'Content-Type': 'audio/flac'})


@pytest.mark.integration
def test_manager_uploads_only_to_locations_of_own_institutions(app, env, client, people):
    pytest.importorskip('soundfile')
    ok = upload(client, 'mgr_a')
    assert ok.status_code == 201, ok.get_json()
    with env.connect() as c:
        row = c.execute(text('SELECT status, location_id, uploaded_by, sha256 FROM audio_uploads')).one()
    assert row[0] == 'queued' and row[1] == 1 and len(row[3]) == 64
    assert upload(client, 'mgr_b', name='POND_20261002_090000.WAV').status_code == 403   # not their location
    assert upload(client, 'ver', name='POND_20261002_100000.WAV').status_code == 403     # not a manager
    assert upload(client, 'mgr_a', name='POND_20261002_110000.WAV', location=99).status_code == 400
    assert client.post('/uk/api/pam/audio/upload', data=b'x').status_code == 401
    assert upload(client, 'adm', name='POND_20261002_120000.WAV').status_code == 201      # admin: any location
    dup = upload(client, 'mgr_a')
    assert dup.status_code == 409 and dup.get_json()['duplicate']
    names = client.post('/uk/api/pam/audio/known', headers=basic('mgr_a'),
                        json={'names': ['POND_20261002_080000.WAV', 'other.wav']}).get_json()
    assert names == {'known': ['POND_20261002_080000.WAV']}
    assert client.post('/uk/api/pam/audio/known', headers=basic('mgr_b'), json={'names': []}).status_code == 200


@pytest.mark.integration
def test_disabled_account_stops_at_once(app, env, client, people, db_session):
    add_file(app, env)
    assert client.get('/uk/api/pam/audio/sync/list', headers=basic('adm')).status_code == 200
    from app.models import User
    User.query.filter_by(username='adm').one().is_active = False
    db_session.commit()
    assert client.get('/uk/api/pam/audio/sync/list', headers=basic('adm')).status_code == 401


@pytest.mark.integration
def test_download_and_ack_then_retention_may_delete(app, env, client, people):
    H = basic('adm')
    uid, payload = add_file(app, env)
    r = client.get(f'/uk/api/pam/audio/sync/{uid}/file', headers=H)
    assert r.status_code == 200 and r.data == payload
    r.close()                                          # Windows: release the file before deleting it
    ranged = client.get(f'/uk/api/pam/audio/sync/{uid}/file', headers={**H, 'Range': 'bytes=0-9'})
    assert ranged.status_code == 206 and ranged.data == payload[:10]
    ranged.close()

    bad = client.post(f'/uk/api/pam/audio/sync/{uid}/ack', headers=H,
                      json={'sha256': 'f' * 64, 'size': len(payload)})
    assert bad.status_code == 409
    bad = client.post(f'/uk/api/pam/audio/sync/{uid}/ack', headers=H,
                      json={'sha256': hashlib.sha256(payload).hexdigest(), 'size': 5})
    assert bad.status_code == 409
    with env.connect() as c:
        assert c.execute(text('SELECT synced_at FROM audio_uploads')).scalar() is None

    ok = client.post(f'/uk/api/pam/audio/sync/{uid}/ack', headers=H,
                     json={'sha256': hashlib.sha256(payload).hexdigest(), 'size': len(payload)})
    assert ok.status_code == 200
    assert client.get('/uk/api/pam/audio/sync/list', headers=H).get_json()['files'] == []
    with env.connect() as conn:
        assert ar.cleanup(app, conn, log=lambda m: None)['deleted'] == 1   # confirmed copy: file may go
    assert client.get(f'/uk/api/pam/audio/sync/{uid}/file', headers=H).status_code == 404


@pytest.mark.integration
def test_unknown_or_unclassified_file_is_404(app, env, client, people):
    H = basic('adm')
    uid, _ = add_file(app, env, done=False)
    assert client.get(f'/uk/api/pam/audio/sync/{uid}/file', headers=H).status_code == 404
    assert client.post(f'/uk/api/pam/audio/sync/{uid}/ack', headers=H, json={}).status_code == 404
    assert client.post('/uk/api/pam/audio/sync/999/ack', headers=H, json={}).status_code == 404


@pytest.fixture(autouse=True)
def fresh_limits(app):
    from app.pam import pam_settings
    limiter.reset()
    yield
    pam_settings.forget()
    limiter.reset()


@pytest.mark.integration
def test_password_guessing_is_limited_across_endpoints(client, people):
    """5 refused logins a minute from one address, then even the right password must wait."""
    codes = [client.get('/uk/api/pam/audio/sync/list', headers=basic('adm', f'no{i}')).status_code
             for i in range(3)]
    codes += [client.post('/uk/api/pam/audio/known', json={'names': []},
                          headers=basic('nobody', f'no{i}')).status_code for i in range(3)]
    assert codes == [401] * 5 + [429]
    assert client.get('/uk/api/pam/audio/sync/list', headers=basic('adm')).status_code == 429


@pytest.mark.integration
def test_good_logins_are_not_limited_by_the_guess_budget(client, people):
    assert {client.get('/uk/api/pam/audio/sync/list', headers=basic('adm')).status_code
            for _ in range(12)} == {200}


@pytest.mark.integration
def test_desktop_uploader_gets_only_managed_locations(app, env, client, people):
    def ask(who, password='pass'):
        return client.get('/uk/api/pam/audio/locations', headers=basic(who, password))
    with env.begin() as c:
        c.execute(text("INSERT INTO locations (location_name, lat, lon) VALUES ('Forest', 49.8, 24.0)"))
    assert len(ask('adm').get_json()['locations']) == 2
    mine = ask('mgr_a').get_json()
    assert [i['id'] for i in mine['institutions']] == [people['a'].id]
    assert [loc['id'] for loc in mine['locations']] == [1]
    assert {'name', 'latitude', 'longitude', 'recording_count', 'institution_ids'} <= set(mine['locations'][0])
    assert ask('mgr_b').get_json()['locations'] == []
    assert ask('ver').status_code == 403 and ask('mgr_a', 'wrong').status_code == 401


@pytest.mark.integration
def test_summary_and_list_by_location(app, env, client, people):
    H = basic('adm')
    with env.begin() as c:
        c.execute(text("INSERT INTO locations (location_name) VALUES ('Forest')"))
    first, payload = add_file(app, env, 0)
    second, _ = add_file(app, env, 5)
    add_file(app, env, 10, done=False)
    add_file(app, env, 15, cut=False)
    copied, _ = add_file(app, env, 20)
    lost, _ = add_file(app, env, 25)
    other, _ = add_file(app, env, 30)
    with env.begin() as c:
        c.execute(text('UPDATE audio_uploads SET synced_at = now(), deleted_at = now() WHERE id = :i'), {'i': copied})
        c.execute(text('UPDATE audio_uploads SET deleted_at = now() WHERE id = :i'), {'i': lost})
        c.execute(text('UPDATE audio_uploads SET location_id = 2 WHERE id = :i'), {'i': other})
        c.execute(text("UPDATE audio_uploads SET finished_at = now() - interval '5 days' WHERE id = :i"), {'i': second})
    data = client.get('/uk/api/pam/audio/sync/summary', headers=H).get_json()
    forest, pond = data['locations']
    assert data['keep_days'] == 14 and pond['expires_at'] and forest['ready'] == 1
    assert {k: pond[k] for k in ('ready', 'ready_bytes', 'processing', 'failed', 'copied', 'lost')} == {
        'ready': 2, 'ready_bytes': 2 * len(payload), 'processing': 2, 'failed': 0, 'copied': 1, 'lost': 1}

    def ids(query=''):
        return [f['id'] for f in client.get('/uk/api/pam/audio/sync/list' + query, headers=H).get_json()['files']]
    assert ids() == [second, first, other]                       # what is deleted first comes first
    assert ids('?exclude=1') == [other] and ids('?exclude=1,2') == []
    assert ids(f'?after={second}') == [first, other] and ids(f'?after={first}&exclude=2') == []
    for who in ('mgr_a', 'ver'):
        assert client.get('/uk/api/pam/audio/sync/summary', headers=basic(who)).status_code == 403
    assert client.get('/uk/api/pam/audio/sync/summary').status_code == 401


@pytest.mark.integration
def test_no_copy_files_are_cut_then_deleted_and_never_offered(app, env, client, people):
    """Marked at upload or later: classified and cut as usual, gone afterwards, not in the download list."""
    H = basic('adm')
    ready, _ = add_file(app, env, 0)
    uncut, _ = add_file(app, env, 5, cut=False)
    row = client.get('/uk/api/pam/audio/sync/summary', headers=H).get_json()['locations'][0]
    assert row['last_id'] == uncut and row['no_copy'] == 0
    later, _ = add_file(app, env, 10)                            # arrives after the person looked
    body = {'location_id': 1, 'last_id': row['last_id']}
    for who in ('mgr_a', 'ver'):
        assert client.post('/uk/api/pam/audio/sync/no-copy', headers=basic(who), json=body).status_code == 403
    assert client.post('/uk/api/pam/audio/sync/no-copy', headers=H, json={'location_id': 1}).status_code == 400
    assert client.post('/uk/api/pam/audio/sync/no-copy', headers=H, json=body).get_json() == {'marked': 2}
    row = client.get('/uk/api/pam/audio/sync/summary', headers=H).get_json()['locations'][0]
    assert (row['ready'], row['processing'], row['no_copy']) == (1, 0, 2)
    assert [f['id'] for f in client.get('/uk/api/pam/audio/sync/list', headers=H).get_json()['files']] == [later]

    def left():
        with env.connect() as conn:
            ar.cleanup(app, conn, log=lambda m: None)
            return [r[0] for r in conn.execute(text('SELECT id FROM audio_uploads WHERE deleted_at IS NULL ORDER BY id'))]
    assert left() == [uncut, later]                              # not before its segments are cut
    with env.begin() as c:
        c.execute(text('UPDATE audio_uploads SET cut_at = now()'))
    assert left() == [later]
    assert client.get('/uk/api/pam/audio/sync/summary', headers=H).get_json()['locations'][0]['lost'] == 0


@pytest.mark.integration
def test_only_an_admin_marks_an_upload_as_no_copy(app, env, client, people):
    pytest.importorskip('soundfile')
    for who, name in (('adm', 'POND_20261002_080000.WAV'), ('mgr_a', 'POND_20261002_090000.WAV')):
        r = client.post('/uk/api/pam/audio/upload', data=flac_bytes(), headers={
            **basic(who), 'X-Original-Name': name, 'X-Location-Id': '1', 'X-No-Copy': '1', 'Content-Type': 'audio/flac'})
        assert r.status_code == 201
    assert upload(client, 'adm', name='POND_20261002_100000.WAV').status_code == 201
    with env.connect() as c:
        assert [r[0] for r in c.execute(text('SELECT no_copy FROM audio_uploads ORDER BY id'))] == [True, False, False]


@pytest.mark.integration
def test_space_on_the_server_is_for_admins_only(app, env, client, people):
    H = basic('adm')
    _, payload = add_file(app, env, 0)
    going, _ = add_file(app, env, 5)
    with env.begin() as c:
        c.execute(text('UPDATE audio_uploads SET no_copy = true WHERE id = :i'), {'i': going})
        c.execute(text("INSERT INTO pam_settings (key, value) VALUES ('audio_min_free_gb', '5')"))
    from app.pam import pam_settings
    pam_settings.forget()
    data = client.get('/uk/api/pam/audio/sync/space', headers=H).get_json()
    assert (data['audio'], data['leaving']) == (2 * len(payload), len(payload))
    assert 0 < data['free'] <= data['total'] and data['room'] == max(0, data['free'] - 5 * ai.GB)
    for who in ('mgr_a', 'ver'):
        assert client.get('/uk/api/pam/audio/sync/space', headers=basic(who)).status_code == 403
