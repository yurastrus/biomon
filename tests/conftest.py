"""
Shared pytest fixtures for biomon.

Purpose:
  Base infrastructure for new pytest tests (CT + PAM modules).
  Existing unittest.TestCase tests are untouched - pytest runs them as-is.

How DB isolation works:
  - SQLALCHEMY_DATABASE_URI -> sqlite:///:memory: (via env var DATABASE_URL)
  - CT engine (`app.camera_traps.database.create_engine`) is patched via MagicMock,
    because CT models are bound to their own DB (ct_db) and must not
    touch prod during tests.
  - PAM_DB / GEODATA are also mocked when needed (via the `mock_pam_conn` fixture).

Run:
    venv/Scripts/python -m pytest -v
"""
import os
import contextlib
import pytest
from unittest.mock import MagicMock, patch


# ── env vars must be set BEFORE importing app ────────────────────────────────
# Assigned, never setdefault: with the real .env exported in the shell setdefault kept the
# PRODUCTION address, and db.drop_all() below dropped the live tables (2026-12-31).
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'test-secret')


def _refuse_real_database(url):
    """create_all/drop_all may only ever touch the in-memory SQLite database."""
    if url.get_backend_name() != 'sqlite' or url.database not in (None, '', ':memory:'):
        pytest.exit(f'Tests must not run on a real database ({url.get_backend_name()}, {url.host})', returncode=3)


def _guard_schema_changes():
    """Check every db.create_all()/db.drop_all(), also of the test files with an app of their own."""
    from flask_sqlalchemy import SQLAlchemy
    original = SQLAlchemy._call_for_binds

    def guarded(self, bind_key, op_name):
        for engine in self.engines.values():
            _refuse_real_database(engine.url)
        return original(self, bind_key, op_name)
    SQLAlchemy._call_for_binds = guarded


_guard_schema_changes()


@pytest.fixture(scope='session')
def _ct_engine_patch():
    """Replace the CT engine with a MagicMock for the whole test session."""
    patcher = patch(
        'app.camera_traps.database.create_engine',
        return_value=MagicMock(),
    )
    patcher.start()
    yield
    patcher.stop()


@pytest.fixture(scope='session')
def app(_ct_engine_patch):
    """Flask app in testing mode with SQLite in-memory."""
    from app import create_app
    flask_app = create_app('testing')
    flask_app.config['GEOSERVER_URL'] = 'http://test-geoserver'
    flask_app.config['WTF_CSRF_ENABLED'] = False
    return flask_app


@pytest.fixture(scope='function')
def db_session(app):
    """
    Clean DB per test: create_all -> yield -> drop_all.
    Tests that touch only head/models use this fixture.
    """
    from app.extensions import db
    with app.app_context():
        db.create_all()
        try:
            yield db.session
        finally:
            db.session.rollback()
            db.drop_all()


@pytest.fixture(scope='function')
def client(app, db_session):
    """Flask test client with a prepared DB."""
    return app.test_client()


# ── Factories ────────────────────────────────────────────────────────────────

@pytest.fixture
def make_role(db_session):
    """Create (or return an existing) Role with the given name."""
    from app.models import Role
    created = []

    def _make(name):
        existing = db_session.query(Role).filter_by(name=name).first()
        if existing:
            return existing
        r = Role(name=name)
        db_session.add(r)
        db_session.flush()
        created.append(r)
        return r
    return _make


@pytest.fixture
def make_user(db_session, make_role):
    """Create a User with roles. Default password = 'pass'."""
    from app.extensions import bcrypt
    from app.models import User

    def _make(username='testuser', password='pass', roles=()):
        pw = bcrypt.generate_password_hash(password).decode()
        u = User(username=username, password_hash=pw)
        # Add BEFORE appending roles. make_role() queries, which triggers an
        # autoflush; with the user still detached, that flush warns "Object of
        # type <User> not in session, add operation along 'Role.users' won't
        # proceed". The roles do persist (the commit below saves them), so the
        # warning is harmless — but it is emitted once per multi-role user and
        # reads exactly like a dropped-role bug, which is a costly red herring
        # when chasing an order-dependent failure.
        db_session.add(u)
        for rname in roles:
            u.roles.append(make_role(rname))
        db_session.commit()
        return u
    return _make


@pytest.fixture
def auth_client(app, db_session, make_user):
    """
    Factory for logged-in test clients.
    Usage: `c = auth_client(role='admin')` -> client with an admin session.
    """
    def _login(role='admin', username=None, manages=False):
        """``manages=True`` also makes the user manager of one new institution
        in both modules (per-institution manager rights, 2026-10-27)."""
        username = username or f'test_{role}'
        u = make_user(username=username, roles=(role,))
        if manages:
            from app.models import Institution, UserInstitution
            inst = Institution(name_uk=f'Установа {username}', code=f'T-{username}')
            db_session.add(inst)
            db_session.flush()
            u.institution_links.append(UserInstitution(
                institution_id=inst.id, can_view_ct=True, can_view_pam=True,
                can_manage_ct=True, can_manage_pam=True))
            db_session.commit()
        cl = app.test_client()
        with cl.session_transaction() as sess:
            sess['_user_id'] = str(u.id)
            sess['_fresh'] = True
        return cl
    return _login


@pytest.fixture
def ct_session():
    """
    SQLite in-memory session with a subset of CT tables (no ARRAY/JSONB).
    Only tables that don't use PG-only types are created -
    that's enough for model smoke tests.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.camera_traps import models as m

    engine = create_engine('sqlite:///:memory:')
    tables = [
        m.Species.__table__,
        m.Location.__table__,
        m.Biotope.__table__,
        m.location_biotopes,
        m.location_institutions,
        m.Deployment.__table__,
        m.Observation.__table__,
        m.UploadBatch.__table__,
        m.Photo.__table__,
        m.BehaviorType.__table__,
        m.SpeciesProposal.__table__,
        m.Identification.__table__,
        m.UserProfile.__table__,
    ]
    for t in tables:
        t.create(bind=engine, checkfirst=True)

    Session = sessionmaker(bind=engine)
    sess = Session()
    try:
        yield sess
    finally:
        sess.close()
        engine.dispose()


@pytest.fixture
def make_ct_species(ct_session):
    from app.camera_traps.models import Species

    def _make(scientific_name='Vulpes vulpes', category='mammal', **kwargs):
        sp = Species(
            scientific_name=scientific_name,
            category=category,
            common_name_ua=kwargs.pop('common_name_ua', 'Лисиця'),
            common_name_en=kwargs.pop('common_name_en', 'Red Fox'),
            **kwargs,
        )
        ct_session.add(sp)
        ct_session.commit()
        return sp
    return _make


@pytest.fixture
def make_ct_location(ct_session):
    from app.camera_traps.models import Location
    from decimal import Decimal

    def _make(name='Test Location', latitude=49.5, longitude=24.5, **kwargs):
        loc = Location(name=name, latitude=Decimal(str(latitude)),
                       longitude=Decimal(str(longitude)), **kwargs)
        ct_session.add(loc)
        ct_session.commit()
        return loc
    return _make


@pytest.fixture
def make_ct_deployment(ct_session, make_ct_location):
    from app.camera_traps.models import Deployment
    from datetime import date

    def _make(location=None, name='2025_Summer_Test_1001',
              start_date=date(2025, 7, 1), end_date=date(2025, 9, 30), **kwargs):
        location = location or make_ct_location()
        dep = Deployment(
            location_id=location.id,
            name=name,
            start_date=start_date,
            end_date=end_date,
            **kwargs,
        )
        ct_session.add(dep)
        ct_session.commit()
        return dep
    return _make


@pytest.fixture
def make_ct_observation(ct_session, make_ct_location):
    from app.camera_traps.models import Observation
    from datetime import datetime, timedelta

    def _make(location=None, uploaded_by_id=1, **kwargs):
        location = location or make_ct_location()
        start = kwargs.pop('series_start_time', datetime(2025, 1, 1, 12, 0))
        end = kwargs.pop('series_end_time', start + timedelta(minutes=5))
        obs = Observation(
            location_id=location.id,
            series_start_time=start,
            series_end_time=end,
            uploaded_by_id=uploaded_by_id,
            **kwargs,
        )
        ct_session.add(obs)
        ct_session.commit()
        return obs
    return _make


@pytest.fixture
def make_ct_photo(ct_session, make_ct_observation):
    from app.camera_traps.models import Photo
    from datetime import datetime
    counter = {'n': 0}

    def _make(observation=None, **kwargs):
        observation = observation or make_ct_observation()
        counter['n'] += 1
        p = Photo(
            observation_id=observation.id,
            original_filename=kwargs.pop('original_filename', f'IMG_{counter["n"]}.jpg'),
            system_filename=kwargs.pop('system_filename', f'sys_IMG_{counter["n"]}.jpg'),
            captured_at=kwargs.pop('captured_at', datetime(2025, 1, 1, 12, 0)),
            **kwargs,
        )
        ct_session.add(p)
        ct_session.commit()
        return p
    return _make


@pytest.fixture
def mock_pam_conn():
    """
    Context manager for patching `get_pam_db_connection` in two places.
    Any .execute(...) returns an 'empty' result.
    """
    @contextlib.contextmanager
    def _ctx():
        conn = MagicMock()
        result = MagicMock()
        result.fetchall.return_value = []
        result.fetchone.return_value = None
        result.scalar.return_value = 0
        result.__iter__ = lambda self: iter([])
        conn.execute.return_value = result

        patches = [
            patch('app.pam.utils.get_pam_db_connection', return_value=conn),
            # Routes import the helper into their own namespace, so patching it
            # in app.pam.utils alone leaves route handlers talking to the real
            # database — they then fail and redirect, and the test sees a 302
            # instead of the page it asked for.
            patch('app.pam.routes.get_pam_db_connection', return_value=conn),
            patch('app.pam.gap_routes.get_pam_db_connection', return_value=conn),
        ]
        started = []
        try:
            for p in patches:
                try:
                    started.append(p.__enter__())
                except (AttributeError, ModuleNotFoundError):
                    pass
            yield conn
        finally:
            for p in patches:
                with contextlib.suppress(Exception):
                    p.__exit__(None, None, None)
    return _ctx
