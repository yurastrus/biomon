# SPDX-License-Identifier: AGPL-3.0-only
"""Verifier comments on PAM verification segments (2026-12-17)."""
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.pam import segment_comments as sc

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / 'app/pam/migrations/0018_segment_comments.sql'


def test_clean_comment():
    assert sc.clean_comment(None) is None
    assert sc.clean_comment('   ') is None
    assert sc.clean_comment('  чути зяблика ') == 'чути зяблика'
    assert sc.clean_comment('x' * sc.MAX_COMMENT_CHARS) == 'x' * sc.MAX_COMMENT_CHARS
    with pytest.raises(ValueError):
        sc.clean_comment('x' * (sc.MAX_COMMENT_CHARS + 1))
    with pytest.raises(ValueError):
        sc.clean_comment(5)


# --- On PostgreSQL ---------------------------------------------------------------

@pytest.fixture(scope='module')
def pg_engine():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine
    root = tempfile.mkdtemp(prefix='seg_comments_pg_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    admin = create_engine(srv.get_uri(), isolation_level='AUTOCOMMIT')
    with admin.connect() as c:
        c.exec_driver_sql('DROP DATABASE IF EXISTS seg_comments')
        c.exec_driver_sql('CREATE DATABASE seg_comments')
    admin.dispose()
    eng = create_engine(srv.get_uri(database='seg_comments'))
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE segments (id bigserial PRIMARY KEY, status text DEFAULT 'pending')")
        c.exec_driver_sql("INSERT INTO segments (id) VALUES (1), (2)")
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


def _apply(eng):
    with eng.begin() as c:
        c.exec_driver_sql(MIGRATION.read_text(encoding='utf-8').replace('BEGIN;', '').replace('COMMIT;', ''))


def test_comments_lifecycle(pg_engine):
    with pg_engine.connect() as c:                      # no table: no-ops
        assert sc.comments_available(c) is False
        assert sc.get_comment(c, 1, 7) is None
        assert sc.save_comment(c, 1, 7, 'x') is False
    _apply(pg_engine)
    _apply(pg_engine)                                   # idempotent
    with pg_engine.connect() as c:
        assert sc.save_comment(c, 1, 7, 'чути зяблика')
        sc.save_comment(c, 1, 8, 'інша людина')
        c.commit()
        assert sc.get_comment(c, 1, 7) == 'чути зяблика'
        sc.save_comment(c, 1, 7, 'переплутано з вівчариком')   # one row per (segment, user)
        c.commit()
        assert sc.get_comment(c, 1, 7) == 'переплутано з вівчариком'
        assert sc.get_comment(c, 1, 8) == 'інша людина'
        sc.save_comment(c, 1, 7, None)                  # empty deletes
        c.commit()
        assert sc.get_comment(c, 1, 7) is None
        assert c.exec_driver_sql("SELECT count(*) FROM pam_segment_comments").scalar() == 1
        c.exec_driver_sql("DELETE FROM segments WHERE id = 1")     # comments go with the segment
        c.commit()
        assert c.exec_driver_sql("SELECT count(*) FROM pam_segment_comments").scalar() == 0


def test_skip_endpoint_saves_and_checks_access(pg_engine, auth_client):
    _apply(pg_engine)
    cl = auth_client(role='pam_verifier')
    url = '/uk/api/pam/segment-comment'
    with patch('app.pam.segment_comments.get_pam_db_connection', side_effect=lambda: pg_engine.connect()), \
         patch('app.pam.routes.segment_file_for_current_user', side_effect=lambda conn, sid: 'x.wav' if sid == 2 else None):
        resp = cl.post(url, json={'segment_id': 2, 'comment': '  ще чути дятла '})
        assert resp.status_code == 200 and resp.get_json()['comment'] == 'ще чути дятла'
        assert cl.post(url, json={'segment_id': 99, 'comment': 'x'}).status_code == 404   # not the user's
        assert cl.post(url, json={'segment_id': 2, 'comment': 'x' * 501}).status_code == 400
        assert cl.post(url, json={'segment_id': 'a', 'comment': 'x'}).status_code == 400
    with pg_engine.connect() as c:
        rows = c.exec_driver_sql("SELECT segment_id, comment FROM pam_segment_comments").fetchall()
    assert [tuple(r) for r in rows] == [(2, 'ще чути дятла')]


def test_skip_endpoint_needs_the_verifier_role(auth_client):
    cl = auth_client(role='user')
    resp = cl.post('/uk/api/pam/segment-comment', json={'segment_id': 2, 'comment': 'x'})
    assert resp.status_code in (302, 403)


# --- With an answer -------------------------------------------------------------------

def _submit_conn():
    conn = MagicMock()

    def _ex(sql, params=None):
        s = str(sql)
        res = MagicMock()
        if 'SELECT id, status FROM segments' in s:
            res.fetchone.return_value = (params['segment_id'], 'pending')
        else:
            res.fetchone.return_value = None
        return res
    conn.execute.side_effect = _ex
    return conn


@pytest.mark.parametrize('payload, saved', [
    ({'comment': '  чути зяблика '}, 'чути зяблика'),
    ({'comment': ''}, None),            # cleared: the row is deleted
])
def test_answer_saves_the_comment_in_the_same_transaction(auth_client, payload, saved):
    conn = _submit_conn()
    cl = auth_client(role='admin')
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn), \
         patch('app.pam.segment_comments.save_comment') as save:
        resp = cl.post('/uk/api/verification/submit',
                       json={'segment_id': 42, 'verification_result': 1, **payload})
    assert resp.status_code == 200, resp.data
    save.assert_called_once()
    assert save.call_args.args[1:] == (42, save.call_args.args[2], saved)
    conn.commit.assert_called_once()


def test_answer_without_comment_key_leaves_comments_alone(auth_client):
    cl = auth_client(role='admin')
    with patch('app.pam.routes.get_pam_db_connection', return_value=_submit_conn()), \
         patch('app.pam.segment_comments.save_comment') as save:
        assert cl.post('/uk/api/verification/submit',
                       json={'segment_id': 42, 'verification_result': 0}).status_code == 200
    save.assert_not_called()


def test_answer_with_too_long_comment_is_refused_before_any_write(auth_client):
    cl = auth_client(role='admin')
    conn = _submit_conn()
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.post('/uk/api/verification/submit',
                       data=json.dumps({'segment_id': 42, 'verification_result': 1, 'comment': 'x' * 501}),
                       content_type='application/json')
    assert resp.status_code == 400
    conn.execute.assert_not_called()


# --- The page ---------------------------------------------------------------------------

@pytest.mark.parametrize('enabled', [True, False])
def test_page_shows_comment_field_only_with_the_table(auth_client, enabled):
    conn = MagicMock()
    res = MagicMock()
    res.fetchall.return_value = []
    res.fetchone.return_value = None
    res.scalar.return_value = 0
    res.__iter__ = lambda self: iter([])
    conn.execute.return_value = res
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn), \
         patch('app.pam.segment_comments.comments_available', return_value=enabled):
        html = cl.get('/uk/pam/verification/verify').get_data(as_text=True)
    assert ('id="segment-comment"' in html) is enabled
    assert 'Тут можна лишити довільний коментар' in html if enabled else True
    # Stats moved to the left column: compact bar, numbers in a popup.
    left = html.index('class="left-panel"')
    assert left < html.index('id="user-stats"') < html.index('class="verification-main"')
    assert 'id="stats-popup"' in html


# --- Admin list ------------------------------------------------------------------------

def _admin_schema(eng):
    with eng.begin() as c:
        c.exec_driver_sql("""
            CREATE TABLE IF NOT EXISTS species (species_id serial PRIMARY KEY, scientific_name text,
                                                common_name_uk text, common_name_en text);
            CREATE TABLE IF NOT EXISTS locations (location_id serial PRIMARY KEY, location_name text,
                                                  location_name_en text);
            CREATE TABLE IF NOT EXISTS recordings (recording_id serial PRIMARY KEY, location_id int);
            CREATE TABLE IF NOT EXISTS segment_verifications (id serial PRIMARY KEY, segment_id bigint,
                                                              user_id int, verification_result int);
            ALTER TABLE segments ADD COLUMN IF NOT EXISTS species_id int,
                ADD COLUMN IF NOT EXISTS recording_id int, ADD COLUMN IF NOT EXISTS filename text,
                ADD COLUMN IF NOT EXISTS file_path text, ADD COLUMN IF NOT EXISTS recorded_date date,
                ADD COLUMN IF NOT EXISTS recorded_time time, ADD COLUMN IF NOT EXISTS location_name text,
                ADD COLUMN IF NOT EXISTS verification_count int, ADD COLUMN IF NOT EXISTS positive_verifications int;
        """)
        c.exec_driver_sql("TRUNCATE pam_segment_comments")
        c.exec_driver_sql("INSERT INTO species (species_id, scientific_name, common_name_uk, common_name_en) VALUES "
                          "(1, 'Glaucidium passerinum', 'Сичик-горобець', 'Eurasian Pygmy Owl'), "
                          "(2, 'Strix aluco', 'Сова сіра', 'Tawny Owl') ON CONFLICT DO NOTHING")
        c.exec_driver_sql("INSERT INTO locations VALUES (1, 'Верещиця', 'Vereshchytsia') ON CONFLICT DO NOTHING")
        c.exec_driver_sql("INSERT INTO recordings VALUES (1, 1) ON CONFLICT DO NOTHING")
        c.exec_driver_sql("INSERT INTO segments (id, status) VALUES (10, 'pending'), (11, 'completed') "
                          "ON CONFLICT (id) DO NOTHING")
        c.exec_driver_sql("UPDATE segments SET species_id = 1, recording_id = 1, filename = 'a.wav' WHERE id = 10")
        c.exec_driver_sql("UPDATE segments SET species_id = 2, recording_id = 1, filename = 'b.wav' WHERE id = 11")


def test_admin_list(pg_engine, auth_client, app):
    from app.models import User
    _apply(pg_engine)
    _admin_schema(pg_engine)
    verifier = auth_client(role='pam_verifier', username='commenter')
    uid = User.query.filter_by(username='commenter').one().id
    with pg_engine.begin() as c:
        from sqlalchemy import text
        c.execute(text("INSERT INTO pam_segment_comments (segment_id, user_id, comment, updated_at) VALUES "
                       "(10, :u, :a, now() - interval '1 hour'), (11, :u, :b, now())"),
                  {'u': uid, 'a': 'чути ще дятла 50%', 'b': 'переплутано з сичем'})
        c.exec_driver_sql(f"INSERT INTO segment_verifications (segment_id, user_id, verification_result) VALUES (11, {uid}, 0)")

    from flask import g
    url = '/uk/pam/admin/segment-comments'
    with patch('app.pam.segment_comments.get_pam_db_connection', side_effect=lambda: pg_engine.connect()):
        g.pop('_login_user', None)
        assert verifier.get(url).status_code in (302, 403)          # admins only
        admin = auth_client(role='admin', username='comments_admin')
        g.pop('_login_user', None)
        html = admin.get(url).get_data(as_text=True)
        assert 'переплутано з сичем' in html and 'чути ще дятла 50%' in html
        assert html.index('переплутано з сичем') < html.index('чути ще дятла')   # newest first
        assert 'commenter' in html
        assert 'без відповіді (пропущено)' in html and 'відповідь</span>' not in html
        assert 'Верещиця' in html and 'Сичик-горобець (Glaucidium passerinum)' in html
        g.pop('_login_user', None)
        only_owl = admin.get(url + '?species_id=1').get_data(as_text=True)
        assert 'чути ще дятла' in only_owl and 'переплутано з сичем' not in only_owl
        g.pop('_login_user', None)
        by_text = admin.get(url + '?q=50%25').get_data(as_text=True)    # % is literal, not a wildcard
        assert 'чути ще дятла' in by_text and 'переплутано з сичем' not in by_text
        g.pop('_login_user', None)
        assert 'Коментарів не знайдено' in admin.get(url + f'?user_id={uid + 999}').get_data(as_text=True)
        with pg_engine.connect() as c:
            assert sc.count_comments(c) == 2


def test_admin_list_without_the_table(auth_client):
    conn = MagicMock()
    conn.execute.return_value.scalar.return_value = False
    cl = auth_client(role='admin')
    with patch('app.pam.segment_comments.get_pam_db_connection', return_value=conn):
        html = cl.get('/uk/pam/admin/segment-comments').get_data(as_text=True)
    assert 'Таблиці коментарів ще немає' in html
