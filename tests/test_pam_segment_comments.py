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
