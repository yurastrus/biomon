"""Nightly cleanup of verified PAM segments (flask pam-cleanup-segments).

Runs the real SQL on a throwaway Postgres (pgserver, dev only): the age of the
last vote, the flag, missing files, dry run, and the admin button without age.
"""
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text

pgserver = pytest.importorskip('pgserver')

SCHEMA = """
CREATE TABLE segments (
    id SERIAL PRIMARY KEY, file_path VARCHAR, filename VARCHAR,
    status VARCHAR DEFAULT 'pending', flagged BOOLEAN NOT NULL DEFAULT FALSE);
CREATE TABLE segment_verifications (
    id SERIAL PRIMARY KEY, segment_id INTEGER NOT NULL REFERENCES segments(id),
    user_id INTEGER NOT NULL, verified_at TIMESTAMP DEFAULT now());
"""


@pytest.fixture(scope='module')
def engine(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp('pg'), cleanup_mode='stop')
    eng = create_engine(server.get_uri().replace('postgresql://', 'postgresql+psycopg2://'))
    with eng.begin() as c:
        c.execute(text(SCHEMA))
    yield eng
    eng.dispose()
    server.cleanup()


@pytest.fixture
def seg(app, engine, tmp_path):
    """seg(name, status, votes=[age in days], flagged, file) -> audio path."""
    with engine.begin() as c:
        c.execute(text('TRUNCATE segments, segment_verifications'))

    def make(name, status='completed', votes=(5,), flagged=False, file=True):
        path = tmp_path / f'{name}.flac'
        if file:
            path.write_bytes(b'x' * 100)
            path.with_suffix('.png').write_bytes(b'p')
        with engine.begin() as c:
            sid = c.execute(text(
                'INSERT INTO segments (file_path, filename, status, flagged) '
                'VALUES (:p, :n, :s, :f) RETURNING id'),
                {'p': str(path), 'n': name, 's': status, 'f': flagged}).scalar()
            for i, age in enumerate(votes):
                c.execute(text(
                    'INSERT INTO segment_verifications (segment_id, user_id, verified_at) '
                    'VALUES (:s, :u, LOCALTIMESTAMP - make_interval(hours => :h))'),
                    {'s': sid, 'u': i, 'h': int(age * 24)})
        return path

    with patch('app.pam.pam_evaluation_utils.get_pam_db_connection', side_effect=engine.connect):
        yield make


def _status(engine):
    with engine.connect() as c:
        return dict(c.execute(text('SELECT filename, status FROM segments')).fetchall())


def _run(app, *args):
    return app.test_cli_runner().invoke(args=['pam-cleanup-segments', *args])


def test_nightly_archives_only_old_unflagged_completed(app, engine, seg):
    old = seg('old', votes=(5, 2))
    keep = [seg('fresh', votes=(5, 0.5)), seg('flagged', flagged=True),
            seg('pending', status='pending'), seg('novotes', votes=())]
    res = _run(app)
    assert res.exit_code == 0, res.output
    assert '1 segments archived' in res.output
    assert not old.exists() and not old.with_suffix('.png').exists()
    assert all(p.exists() and p.with_suffix('.png').exists() for p in keep)
    assert _status(engine) == {'old': 'archived', 'fresh': 'completed', 'flagged': 'completed',
                               'pending': 'pending', 'novotes': 'completed'}


def test_days_option_and_config(app, engine, seg):
    seg('two_days', votes=(2,))
    assert '0 segments' in _run(app, '--days', '3').output
    with patch.dict(app.config, PAM_SEGMENT_CLEANUP_DAYS=4):
        assert '0 segments' in _run(app).output
    assert '1 segments' in _run(app, '--days', '1').output


def test_dry_run_changes_nothing(app, engine, seg):
    path = seg('old')
    res = _run(app, '--dry-run')
    assert '1 segments would be archived' in res.output
    assert path.exists() and _status(engine) == {'old': 'completed'}


def test_missing_file_is_not_archived(app, engine, seg):
    seg('gone', file=False)
    res = _run(app)
    assert '1 without a file' in res.output and _status(engine) == {'gone': 'completed'}


def test_failed_delete_keeps_segment_completed(app, engine, seg):
    seg('a')
    seg('b')
    import os
    real = os.remove

    def remove(path):
        if str(path).endswith('a.flac'):
            raise PermissionError('locked')
        real(path)

    with patch('app.pam.pam_evaluation_utils.os.remove', side_effect=remove):
        res = _run(app)
    assert res.exit_code == 1 and 'locked' in res.output
    assert _status(engine) == {'a': 'completed', 'b': 'archived'}


def test_flag_set_during_the_run_wins(app, engine, seg):
    path = seg('late')
    real = __import__('os').path.getsize

    def getsize(p):
        with engine.begin() as c:
            c.execute(text('UPDATE segments SET flagged = TRUE'))
        return real(p)

    with patch('app.pam.pam_evaluation_utils.os.path.getsize', side_effect=getsize):
        _run(app)
    assert path.exists() and _status(engine) == {'late': 'completed'}


def test_admin_button_ignores_age_but_not_flag(app, engine, seg):
    from app.pam.pam_evaluation_utils import cleanup_completed_verifications
    fresh, flagged = seg('fresh', votes=(0,)), seg('flagged', flagged=True)
    with app.app_context():
        assert cleanup_completed_verifications()['deleted_files'] == 1
    assert not fresh.exists() and flagged.exists()
