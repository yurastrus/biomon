"""Custom spectrograms and band presets on the PAM verification page (2026-12-17).

Covered:
  * band / view parsing and limits (app/pam/spectro_view.py);
  * on-the-fly rendering: PNG in memory, nothing written next to the audio, the
    horizontal geometry the page's playback line relies on;
  * the view route: access rule (location access + species required_role), 400 / 404;
  * presets: migration 0015 on a throwaway PostgreSQL (pgserver, skipped without it),
    list for verifiers, save / delete for admins only;
  * the page: settings panel for everyone, preset editing buttons for admins only,
    the default view still uses the cached route.

Run:
    venv/Scripts/python -m pytest tests/test_pam_spectro_view.py -v
"""
import io
import os
import re
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import soundfile as sf
from PIL import Image

from app.pam import spectro_view as sv

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'app/pam/templates/pam_verification_interface.html'
MIGRATION = ROOT / 'app/pam/migrations/0015_spectrogram_presets.sql'
MIGRATION_PERSONAL = ROOT / 'app/pam/migrations/0016_spectrogram_user_presets.sql'


# --- Parsing -----------------------------------------------------------------------

def test_parse_bands_sorts_highest_first():
    assert sv.parse_bands('1100-1800,500-4000,2400-3300') == ((500, 4000), (2400, 3300), (1100, 1800))
    assert sv.parse_bands([[0, 12000]]) == ((0, 12000),)


@pytest.mark.parametrize('spec', [None, '', []])
def test_parse_bands_empty_means_whole_range(spec):
    assert sv.parse_bands(spec) is None


@pytest.mark.parametrize('spec', [
    '0-1000,1000-2000,2000-3000,3000-4000',     # more than 3 bands
    '2000-1000',                                 # low above high
    '1000-1050',                                 # narrower than 100 Hz
    '-100-2000',                                 # negative / malformed
    'abc-def',
    '1000',
    '0-900000',                                  # absurd upper limit
])
def test_parse_bands_rejects_bad_input(spec):
    with pytest.raises(ValueError):
        sv.parse_bands(spec)


def test_parse_view_defaults_and_limits():
    view = sv.parse_view({})
    assert view.is_default()
    assert not sv.parse_view({'cmap': 'gray'}).is_default()
    assert not sv.parse_view({'dark': '1'}).is_default()
    assert sv.parse_view({'denoise': '1', 'contrast': '-3'}) == sv.ViewSpec(denoise=True, contrast=-3)
    for bad in ({'cmap': 'jet'}, {'contrast': '6'}, {'contrast': 'x'}, {'bands': '5-1'}):
        with pytest.raises(ValueError):
            sv.parse_view(bad)


def test_clamp_bands_to_nyquist():
    assert sv.clamp_bands(None, 8000) == [(0.0, 8000.0)]
    assert sv.clamp_bands(((5000, 12000), (1000, 2000)), 8000) == [(5000.0, 8000.0), (1000.0, 2000.0)]
    # A band entirely above Nyquist is dropped; nothing left -> whole range.
    assert sv.clamp_bands(((9000, 11000), (1000, 2000)), 8000) == [(1000.0, 2000.0)]
    assert sv.clamp_bands(((9000, 11000),), 8000) == [(0.0, 8000.0)]


def test_cleaning_flattens_steady_noise_rows():
    """A row that is the same over time (hum) becomes 0 dB; a short call stays above it."""
    power = np.full((4, 50), -40.0)
    power[1] = -10.0                 # steady loud hum
    power[2, 20:25] = 5.0            # short call
    rows = np.ones(4, dtype=bool)
    img, vmin, vmax = sv.display_range(power, rows, sv.ViewSpec(denoise=True))
    assert np.allclose(img[1], 0)
    assert img[2, 22] > vmin
    assert vmax >= 12
    img, vmin, vmax = sv.display_range(power, rows, sv.ViewSpec(contrast=2))
    assert img.max() == 0 and vmax == 0 and vmin == sv.DEFAULT_FLOOR_DB + 12


# --- Rendering ---------------------------------------------------------------------

@pytest.fixture
def wav_dir():
    d = tempfile.mkdtemp(prefix='spectro_')
    rate = 24000
    t = np.arange(int(rate * 3)) / rate
    y = 0.01 * np.random.default_rng(1).standard_normal(t.size)
    y[rate:2 * rate] += 0.3 * np.sin(2 * np.pi * 1500 * t[rate:2 * rate])   # 1.5 kHz call at 1-2 s
    sf.write(os.path.join(d, 'seg.wav'), y.astype('float32'), rate)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def test_render_view_returns_png_and_writes_nothing(wav_dir):
    path = os.path.join(wav_dir, 'seg.wav')
    png = sv.render_view(path, sv.parse_view({'bands': '500-4000,1100-1800,2400-3300', 'cmap': 'gray',
                                              'denoise': '1'}))
    img = Image.open(io.BytesIO(png))
    assert img.format == 'PNG'
    # Width as the default image (6 in at 100 dpi for 3 s); height = margins + strips + gaps.
    strips = sv.strip_heights(((500, 4000), (2400, 3300), (1100, 1800)))
    assert img.size[0] == 600
    assert abs(img.size[1] - 100 * (0.75 + sum(strips) + 2 * sv.STRIP_GAP_IN)) <= 1
    assert os.listdir(wav_dir) == ['seg.wav']


def test_strips_share_one_vertical_scale_with_a_cap():
    # Pygmy Owl song: 3.5 kHz overview, two narrow zooms, at 500 Hz per cm.
    h = sv.strip_heights(((500, 4000), (2400, 3300), (1100, 1800)))
    cm = [x * 2.54 for x in h]
    assert abs(cm[0] - 7.0) < 0.01 and abs(cm[1] - 1.8) < 0.01
    assert h[2] == sv.MIN_STRIP_IN                       # 1.4 cm would be thinner than the floor
    # Wide sets shrink the common scale to fit, keeping the proportions.
    wide = sv.strip_heights(((200, 10000), (2500, 8000)))
    assert abs(sum(wide) - sv.MAX_PLOT_IN) < 1e-9
    assert abs(wide[0] / wide[1] - 9800 / 5500) < 1e-9
    # Narrow sets are never stretched beyond 500 Hz per cm.
    assert abs(sum(sv.strip_heights(((1000, 1500), (2000, 2500)))) - 2 * sv.MIN_STRIP_IN) < 1e-9
    assert sv.strip_heights(((0, 12000),)) == [sv.SINGLE_STRIP_IN]


def test_one_band_keeps_the_default_image_size(wav_dir):
    png = sv.render_view(os.path.join(wav_dir, 'seg.wav'), sv.parse_view({'cmap': 'viridis'}))
    assert Image.open(io.BytesIO(png)).size == (600, 300)


def test_plot_area_starts_where_the_page_expects(wav_dir):
    """The playback line maps time to 12 %..98.4 % of the image width."""
    png = sv.render_view(os.path.join(wav_dir, 'seg.wav'), sv.parse_view({'cmap': 'gray_inv'}))
    img = np.asarray(Image.open(io.BytesIO(png)).convert('L')).astype(int)
    row = img[150]
    # The figure background is white; the plot area (spines included) is the
    # longest run of non-white pixels (tick labels are short runs).
    dark = (row < 250).astype(int)
    edges = np.flatnonzero(np.diff(np.r_[0, dark, 0]))
    starts, ends = edges[::2], edges[1::2]
    k = int(np.argmax(ends - starts))
    assert abs(starts[k] / img.shape[1] - sv.AXES_LEFT) < 0.01
    assert abs(ends[k] / img.shape[1] - sv.AXES_RIGHT) < 0.01
    html = TEMPLATE.read_text(encoding='utf-8')
    assert 'SPECTROGRAM_PADDING_LEFT_PERCENT = 12.0' in html
    assert 'SPECTROGRAM_PADDING_RIGHT_PERCENT = 1.6' in html
    assert sv.AXES_LEFT == 0.12 and round(1 - sv.AXES_RIGHT, 3) == 0.016


def test_sample_rate_of(wav_dir):
    assert sv.sample_rate_of(os.path.join(wav_dir, 'seg.wav')) == 24000
    assert sv.sample_rate_of(os.path.join(wav_dir, 'missing.wav')) is None


# --- View route --------------------------------------------------------------------

def _conn(row):
    conn = MagicMock()
    captured = {}

    def _execute(sql, params=None):
        captured['sql'], captured['params'] = str(sql), params or {}
        res = MagicMock()
        res.fetchone.return_value = row
        return res
    conn.execute.side_effect = _execute
    return conn, captured


def test_view_route_renders_for_a_visible_segment(auth_client, app, wav_dir, monkeypatch):
    monkeypatch.setitem(app.config, 'PAM_UPLOAD_PATH', wav_dir)
    conn, captured = _conn((os.path.join(wav_dir, 'seg.wav'), None))
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.spectro_routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/audio/spectrograms/5/view?bands=1000-2000&cmap=gray&denoise=1')
    assert resp.status_code == 200
    assert resp.mimetype == 'image/png'
    # Same access rule as the queue: location access (SQL) and the species' required role.
    assert 'required_role' in captured['sql']
    assert 'visibility_level = 0' in captured['sql']
    assert captured['params']['segment_id'] == 5
    assert os.listdir(wav_dir) == ['seg.wav']


def test_view_route_hides_segments_outside_access(auth_client):
    conn, _ = _conn(None)
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.spectro_routes.get_pam_db_connection', return_value=conn):
        assert cl.get('/uk/audio/spectrograms/5/view?cmap=gray').status_code == 404


def test_view_route_rejects_bad_parameters(auth_client):
    cl = auth_client(role='pam_verifier')
    assert cl.get('/uk/audio/spectrograms/5/view?bands=9-1').status_code == 400
    assert cl.get('/uk/audio/spectrograms/5/view?cmap=jet').status_code == 400


def test_view_route_needs_the_verifier_role(auth_client):
    cl = auth_client(role='ct_verifier')
    assert cl.get('/uk/audio/spectrograms/5/view?cmap=gray').status_code == 403


# --- Access on the older audio / spectrogram routes (2026-12-17) ---------------------

@pytest.mark.parametrize('url', ['/uk/audio/segments/5', '/uk/audio/spectrograms/5'])
def test_old_routes_hide_segments_outside_access(auth_client, url):
    """A segment outside the user's locations is a 404 (it used to be served by id)."""
    conn, captured = _conn(None)
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        assert cl.get(url).status_code == 404
    assert 'visibility_level = 0' in captured['sql']


@pytest.mark.parametrize('role, required, status', [
    ('pam_verifier', None, 200),
    ('pam_verifier', 'pam_verifier', 200),
    ('manager', 'pam_verifier', 200),      # the hierarchy counts: a manager holds pam_verifier
    ('pam_verifier', 'admin', 404),        # a species reserved for admins
    ('admin', 'admin', 200),
])
def test_old_audio_route_follows_required_role(auth_client, app, wav_dir, monkeypatch, role, required, status):
    monkeypatch.setitem(app.config, 'PAM_UPLOAD_PATH', wav_dir)
    conn, _ = _conn((os.path.join(wav_dir, 'seg.wav'), required))
    cl = auth_client(role=role)
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        assert cl.get('/uk/audio/segments/5').status_code == status


def test_old_spectrogram_route_serves_an_accessible_segment(auth_client, app, wav_dir, monkeypatch):
    monkeypatch.setitem(app.config, 'PAM_UPLOAD_PATH', wav_dir)
    seg = os.path.join(wav_dir, 'seg.wav')
    open(os.path.join(wav_dir, 'seg.png'), 'wb').write(b'\x89PNG\r\n\x1a\n')    # cached default image
    conn, _ = _conn((seg, None))
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/audio/spectrograms/5')
    assert resp.status_code == 200 and resp.mimetype == 'image/png'


def test_path_outside_base_is_403_not_500(auth_client, app, wav_dir, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, 'PAM_UPLOAD_PATH', str(tmp_path / 'elsewhere'))
    conn, _ = _conn((os.path.join(wav_dir, 'seg.wav'), None))
    cl = auth_client(role='admin')
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        assert cl.get('/uk/audio/segments/5').status_code == 403


# --- Presets on PostgreSQL ---------------------------------------------------------

@pytest.fixture(scope='module')
def pg_engine():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine
    root = tempfile.mkdtemp(prefix='spectro_pg_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    admin = create_engine(srv.get_uri(), isolation_level='AUTOCOMMIT')
    with admin.connect() as c:
        c.exec_driver_sql('DROP DATABASE IF EXISTS spectro_presets')
        c.exec_driver_sql('CREATE DATABASE spectro_presets')
    admin.dispose()
    eng = create_engine(srv.get_uri(database='spectro_presets'))
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


def _apply_migration(eng, personal=False):
    files = [MIGRATION] + ([MIGRATION_PERSONAL] if personal else [])
    with eng.begin() as c:
        for f in files:
            c.exec_driver_sql(f.read_text(encoding='utf-8').replace('BEGIN;', '').replace('COMMIT;', ''))


class _Fresh:
    """A test client that forgets the cached login before every request.

    The ``app`` fixture keeps one app context, so without this a second client
    would act as the first one (see the tests of /identify with several clients).
    """
    def __init__(self, client):
        self.client = client

    def __getattr__(self, name):
        method = getattr(self.client, name)

        def call(*args, **kwargs):
            from flask import g
            g.pop('_login_user', None)
            return method(*args, **kwargs)
        return call


def test_presets_lifecycle(pg_engine, auth_client):
    # Before the migration: the page offers no presets, saving says 503.
    verifier = _Fresh(auth_client(role='pam_verifier', username='pv'))
    admin = _Fresh(auth_client(role='admin', username='pa'))
    with patch('app.pam.spectro_routes.get_pam_db_connection', side_effect=lambda: pg_engine.connect()):
        data = verifier.get('/uk/api/pam/spectrogram-presets').get_json()
        assert data == {'available': False, 'presets': [], 'can_edit': False, 'can_save_personal': False}
        assert admin.post('/uk/api/pam/spectrogram-presets',
                          json={'name_uk': 'X', 'bands': [[0, 1000]]}).status_code == 503

        _apply_migration(pg_engine)
        _apply_migration(pg_engine)              # idempotent, no duplicate seed
        data = verifier.get('/uk/api/pam/spectrogram-presets').get_json()
        assert data['available'] and len(data['presets']) == 2
        owl = next(p for p in data['presets'] if p['name_uk'] == 'Сичик-горобець: пісня')
        assert owl['bands'] == [[500, 4000], [2400, 3300], [1100, 1800]]
        en = admin.get('/en/api/pam/spectrogram-presets').get_json()
        assert any(p['name'] == 'Eurasian Pygmy Owl: song' for p in en['presets']) and en['can_edit']

        # Before 0016 there are no personal presets: a verifier cannot save, an admin saves global ones.
        assert verifier.post('/uk/api/pam/spectrogram-presets',
                             json={'name_uk': 'Тест', 'bands': [[0, 1000]]}).status_code == 503
        assert verifier.post('/uk/api/pam/spectrogram-presets',
                             json={'name_uk': 'Тест', 'bands': [[0, 1000]], 'scope': 'global'}).status_code == 403
        assert verifier.delete(f"/uk/api/pam/spectrogram-presets/{owl['id']}").status_code == 403

        resp = admin.post('/uk/api/pam/spectrogram-presets',
                          json={'name_uk': 'Жаби', 'name_en': 'Frogs', 'bands': [[200, 3000], [600, 1500]]})
        assert resp.status_code == 201
        created = resp.get_json()['preset']
        assert created['bands'] == [[200, 3000], [600, 1500]]
        assert admin.post('/uk/api/pam/spectrogram-presets',
                          json={'name_uk': 'Жаби', 'bands': [[0, 1000]]}).status_code == 409
        assert admin.post('/uk/api/pam/spectrogram-presets',
                          json={'name_uk': 'Погано', 'bands': [[3000, 100]]}).status_code == 400
        assert admin.post('/uk/api/pam/spectrogram-presets',
                          json={'name_uk': '', 'bands': [[0, 1000]]}).status_code == 400
        names = [p['name_uk'] for p in verifier.get('/uk/api/pam/spectrogram-presets').get_json()['presets']]
        assert names[-1] == 'Жаби'                # new presets go to the end of the list

        assert admin.delete(f"/uk/api/pam/spectrogram-presets/{created['id']}").status_code == 200
        assert admin.delete(f"/uk/api/pam/spectrogram-presets/{created['id']}").status_code == 404

        # A re-run of the migration does not bring back a deleted seed preset.
        assert admin.delete(f"/uk/api/pam/spectrogram-presets/{owl['id']}").status_code == 200
        _apply_migration(pg_engine)
        names = [p['name_uk'] for p in verifier.get('/uk/api/pam/spectrogram-presets').get_json()['presets']]
        assert 'Сичик-горобець: пісня' not in names and len(names) == 1


def test_personal_presets_and_settings(pg_engine, auth_client):
    """Runs after test_presets_lifecycle on the same database (0015 applied, 1 global preset)."""
    _apply_migration(pg_engine, personal=True)
    _apply_migration(pg_engine, personal=True)           # idempotent
    anna = _Fresh(auth_client(role='pam_verifier', username='anna'))
    boris = _Fresh(auth_client(role='pam_verifier', username='boris'))
    admin = _Fresh(auth_client(role='admin', username='pa2'))
    url = '/uk/api/pam/spectrogram-presets'
    with patch('app.pam.spectro_routes.get_pam_db_connection', side_effect=lambda: pg_engine.connect()):
        data = anna.get(url).get_json()
        assert data['can_save_personal'] and not data['can_edit']
        assert {p['scope'] for p in data['presets']} == {'global'}
        assert not any(p['can_delete'] for p in data['presets'])
        n_global = len(data['presets'])

        # A verifier saves a personal preset; the same name may exist globally and for others.
        resp = anna.post(url, json={'name_uk': 'Сичик-горобець: самка, пташенята',
                                    'bands': [[300, 6000]]})
        assert resp.status_code == 201
        mine = resp.get_json()['preset']
        assert mine['scope'] == 'mine' and mine['can_delete']
        assert anna.post(url, json={'name_uk': mine['name_uk'], 'bands': [[0, 1000]]}).status_code == 409
        assert boris.post(url, json={'name_uk': mine['name_uk'], 'bands': [[0, 2000]]}).status_code == 201
        assert anna.post(url, json={'name_uk': 'X', 'bands': [[0, 1000]], 'scope': 'global'}).status_code == 403
        assert anna.post(url, json={'name_uk': 'X', 'bands': [[0, 1000]], 'scope': 'nope'}).status_code == 400

        # Everyone sees the global presets and only their own; own presets come last.
        listed = anna.get(url).get_json()['presets']
        assert len(listed) == n_global + 1 and listed[-1]['id'] == mine['id']
        assert len(boris.get(url).get_json()['presets']) == n_global + 1
        assert all(p['scope'] == 'global' for p in admin.get(url).get_json()['presets'])

        # Others cannot delete it (404, not even its existence); a verifier cannot delete a global one.
        assert boris.delete(f"{url}/{mine['id']}").status_code == 404
        assert admin.delete(f"{url}/{mine['id']}").status_code == 404
        assert anna.delete(f"{url}/{listed[0]['id']}").status_code == 403

        # The admin saves for themself or for everyone; old pages (no scope) save global.
        own = admin.post(url, json={'name_uk': 'Адмінове', 'bands': [[0, 3000]], 'scope': 'mine'})
        assert own.status_code == 201 and own.get_json()['preset']['scope'] == 'mine'
        glob = admin.post(url, json={'name_uk': 'Кажани', 'name_en': 'Bats', 'bands': [[0, 3000]],
                                     'scope': 'global'})
        assert glob.status_code == 201 and glob.get_json()['preset']['scope'] == 'global'
        legacy = admin.post(url, json={'name_uk': 'Старий клієнт', 'bands': [[0, 3000]]})
        assert legacy.get_json()['preset']['scope'] == 'global'
        assert len(anna.get(url).get_json()['presets']) == n_global + 3     # 2 new global + own
        assert anna.delete(f"{url}/{mine['id']}").status_code == 200
        for p in (own, glob, legacy):
            assert admin.delete(f"{url}/{p.get_json()['preset']['id']}").status_code == 200

        # Settings follow the login.
        surl = '/uk/api/pam/spectrogram-settings'
        assert anna.get(surl).get_json() == {'available': True, 'settings': None}
        view = {'bands': [[1100, 1800], [500, 4000]], 'presetId': 3, 'cmap': 'gray', 'denoise': True,
                'contrast': 2, 'cleanAudio': True, 'theme': 'dark', 'junk': 'dropped'}
        saved = anna.put(surl, json=view).get_json()['settings']
        assert saved['bands'] == [[500, 4000], [1100, 1800]] and 'junk' not in saved
        assert anna.get(surl).get_json()['settings'] == saved
        assert boris.get(surl).get_json()['settings'] is None
        assert anna.put(surl, json=dict(view, cmap='rainbow')).status_code == 400
        assert anna.put(surl, json=dict(view, contrast=9)).status_code == 400
        assert anna.put(surl, json=dict(view, theme='sepia')).status_code == 400
        assert anna.put(surl, json=dict(view, bands=[[3000, 100]])).status_code == 400
        assert anna.put(surl, json=dict(view, cmap='magma', bands=None)).get_json()['settings']['bands'] is None


def test_settings_without_the_table(auth_client):
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = (True, False, False)
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.spectro_routes.get_pam_db_connection', return_value=conn):
        assert cl.get('/uk/api/pam/spectrogram-settings').get_json() == {'available': False, 'settings': None}
        assert cl.put('/uk/api/pam/spectrogram-settings', json={'cmap': 'gray'}).status_code == 503


# --- The page ----------------------------------------------------------------------

def _page_conn():
    conn = MagicMock()
    res = MagicMock()
    res.fetchall.return_value = []
    res.fetchone.return_value = None
    res.scalar.return_value = 0
    res.__iter__ = lambda self: iter([])
    conn.execute.return_value = res
    return conn


@pytest.mark.parametrize('role, can_edit', [('pam_verifier', False), ('admin', True)])
def test_page_has_settings_and_preset_saving(auth_client, role, can_edit):
    cl = auth_client(role=role)
    with patch('app.pam.routes.get_pam_db_connection', return_value=_page_conn()):
        html = cl.get('/uk/pam/verification/verify').get_data(as_text=True)
    assert 'id="spectro-settings"' in html
    assert 'id="verify-theme-toggle"' in html
    assert 'js/spectro_view.js' in html
    assert 'spectro-clean-audio' in html
    # Everyone saves (personal) presets; only an admin gets the "for everyone" choice.
    assert 'class="btn btn-sm btn-outline-secondary spectro-preset-save"' in html
    assert 'class="btn btn-sm btn-outline-danger spectro-preset-delete"' in html
    assert ('spectro-preset-scope' in html) is can_edit
    assert 'savedSettings: null' in html
    # The default view keeps the cached route; custom views go to /view.
    assert re.search(r"defaultUrl: id => \"/uk/audio/spectrograms/0\"", html)
    assert '/uk/audio/spectrograms/0/view' in html


def test_next_segment_reports_the_sample_rate(auth_client, app, wav_dir):
    from datetime import date, datetime
    row = (11, 'seg.wav', 0.9, 'Rozt_01', date(2026, 6, 1), datetime(2026, 6, 1, 5, 30),
           os.path.join(wav_dir, 'seg.wav'), 'Parus major', None, None, 'Розточчя', None, None, None)
    conn = MagicMock()
    res = MagicMock()
    res.fetchone.return_value = row
    res.fetchall.return_value = []
    conn.execute.return_value = res
    cl = auth_client(role='admin')
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        data = cl.get('/uk/api/verification/next-segment').get_json()
    assert data['sample_rate'] == 24000


# --- Pointer read-out (2026-12-17) -------------------------------------------------

@pytest.mark.parametrize('bands', ['500-4000,2400-3300,1100-1800', '200-10000,2500-8000', None])
def test_vertical_layout_matches_the_rendered_strips(wav_dir, bands):
    """Strip edges from vertical_layout sit where render_view draws the axes."""
    view = sv.parse_view({'cmap': 'gray_inv', **({'bands': bands} if bands else {})})
    png = sv.render_view(os.path.join(wav_dir, 'seg.wav'), view)
    img = np.asarray(Image.open(io.BytesIO(png)).convert('L')).astype(int)
    # The left spine is a black line along each strip, unlike the plot content
    # (white-on-black can have white rows).
    x = round(sv.AXES_LEFT * img.shape[1])
    dark = (img[:, x - 1:x + 2] < 128).any(axis=1)
    runs, start = [], None                      # vertical runs along the spine = plot strips
    for y, d in enumerate(dark):
        if d and start is None:
            start = y
        elif not d and start is not None:
            runs.append((start, y))
            start = None
    if start is not None:
        runs.append((start, len(dark)))
    runs = [r for r in runs if r[1] - r[0] > 10]    # drop tick labels under the plot
    layout = sv.vertical_layout(view.bands, 12000)
    assert len(runs) == len(layout)
    h = img.shape[0]
    for (top, bottom), (_lo, _hi, ftop, fbottom) in zip(runs, layout):
        assert abs(top - ftop * h) <= 2
        # The x tick at 0 s hangs ~5 px below each strip's spine.
        assert 0 <= bottom - fbottom * h <= 8


def test_pointer_readout_mirrors_the_python_layout():
    """spectro_view.js layoutFor() repeats the Python constants; keep them in step."""
    js = (ROOT / 'app/pam/static/js/spectro_view.js').read_text(encoding='utf-8')
    for name, value in [('HZ_PER_CM', sv.HZ_PER_CM), ('MAX_PLOT_IN', sv.MAX_PLOT_IN),
                        ('MIN_STRIP_IN', sv.MIN_STRIP_IN), ('STRIP_GAP_IN', sv.STRIP_GAP_IN),
                        ('SINGLE_STRIP_IN', sv.SINGLE_STRIP_IN), ('BOTTOM_MARGIN_IN', sv.BOTTOM_MARGIN_IN),
                        ('TOP_MARGIN_IN', sv.TOP_MARGIN_IN), ('PLOT_LEFT', sv.AXES_LEFT),
                        ('PLOT_RIGHT', sv.AXES_RIGHT), ('DEFAULT_AXES_TOP', sv.DEFAULT_AXES_TOP),
                        ('DEFAULT_AXES_BOTTOM', sv.DEFAULT_AXES_BOTTOM)]:
        m = re.search(r'\b' + name + r'\s*=\s*([0-9.]+)', js)
        assert m and float(m.group(1)) == float(value), name
    html = TEMPLATE.read_text(encoding='utf-8')
    assert 'id="spectro-pointer"' in html and 'PamSpectro.pointerAt(' in html
