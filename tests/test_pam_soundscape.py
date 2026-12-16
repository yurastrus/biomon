# SPDX-License-Identifier: AGPL-3.0-only
"""PAM soundscape page (Beta): merge maths, the 0013 tables on a throwaway PostgreSQL, routes.

The integration part needs the optional dev package ``pgserver``; skipped without it.
"""
import os
import shutil
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from unittest.mock import patch

import numpy as np
import pytest

from app.pam import soundscape as ss

MIGRATION = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations', '0013_soundscape.sql')
ECO_MIGRATION = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                             '0014_location_ecoregions.sql')
BAND = 93.75
FS = 3
DEFS = [  # mirrors soundscape.pamdb (feature set 3)
    (301, 'psd', 'u1', 0.5, -127.0, 'power_mean'),
    (302, 'bgn', 'u1', 0.5, -127.0, 'mean'),
    (303, 'act', 'u1', 1 / 254, 0.0, 'mean'),
    (304, 'aci', 'u1', 2 / 254, 0.0, 'mean'),
    (305, 'ent', 'u1', 1 / 254, 0.0, 'mean'),
    (306, 'p95', 'u1', 0.5, -127.0, 'mean'),
]


def _encode(v, scale, offset):
    v = np.asarray(v, dtype=np.float64).ravel()
    q = np.clip(np.nan_to_num(np.rint((v - offset) / scale), nan=0), 0, 254)
    q[np.isnan(v)] = 255
    return q.astype('u1').tobytes()


# ------------------------------------------------------------------ pure logic
def test_split_range_whole_and_partial_months():
    whole, partial = ss.split_range(date(2026, 5, 1), date(2026, 7, 10))
    assert whole == [date(2026, 5, 1), date(2026, 6, 1)]
    assert partial == [(date(2026, 7, 1), date(2026, 7, 10))]
    whole, partial = ss.split_range(date(2026, 5, 15), date(2026, 5, 20))
    assert whole == [] and partial == [(date(2026, 5, 15), date(2026, 5, 20))]


def test_hour_list_wraps_midnight():
    assert ss.hour_list(0, 24) == list(range(24))
    assert ss.hour_list(4, 7) == [4, 5, 6]
    assert ss.hour_list(22, 3) == [22, 23, 0, 1, 2]


def test_decode_variable_widths_pads_with_nan():
    d = ss.IndexDef(301, 'psd', 'spectral', 'u1', 0.5, -127.0, 'dB', 'power_mean', 'x', 'x')
    blob = _encode(np.r_[np.full(3, -60.0), np.full(5, -40.0)], 0.5, -127.0)
    m = ss.decode(blob, d, [3, 5])
    assert m.shape == (2, 5)
    assert np.isnan(m[0, 3:]).all() and m[1, 4] == -40.0


def test_power_mean_merge_is_exact():
    acc = ss.Acc(2)
    acc.add(np.array([5, 5]), np.array([[-60.0, -50.0], [-40.0, -50.0]]), np.array([1.0, 3.0]), 'power_mean')
    mean, n = ss.merged({(1, 'psd'): acc}, [1], 'psd', 'power_mean', 2)
    expect = 10 * np.log10((1e-6 + 3e-4) / 4)
    assert mean[5, 0] == pytest.approx(expect) and n[5, 0] == 4
    assert np.isnan(mean[0, 0])


def test_band_slice_by_centre():
    assert list(ss.band_slice(BAND, 128, 0, 200)) == [0, 1]
    assert ss.band_slice(BAND, 128, 11800, 13000).tolist() == [126, 127]


# ------------------------------------------------------------------ integration
pgserver = pytest.importorskip('pgserver')
from sqlalchemy import create_engine, text  # noqa: E402

SCHEMA = """
CREATE TABLE locations (location_id integer PRIMARY KEY, location_name text, location_name_en text,
    lat double precision, lon double precision, lat_public double precision, lon_public double precision,
    visibility_level integer DEFAULT 0);
CREATE TABLE institutions (id integer PRIMARY KEY, name_uk text, name_en text);
CREATE TABLE location_institutions (location_id integer, institution_id integer);
CREATE TABLE biotopes (id integer PRIMARY KEY, name_ua text, name_en text);
CREATE TABLE location_biotopes (location_id integer, biotope_id integer);
INSERT INTO locations VALUES (1, 'Праліс', 'Old forest', 49.9, 23.6, 49.901, 23.601, 0),
                             (2, 'Місто', 'City', 49.8, 24.0, 49.801, 24.001, 1);
INSERT INTO institutions VALUES (10, 'Заповідник', 'Reserve');
INSERT INTO location_institutions VALUES (1, 10), (2, 10);
INSERT INTO biotopes VALUES (5, 'Ліс', 'Forest');
INSERT INTO location_biotopes VALUES (1, 5);
"""


def _recording(loc, start, width):
    """Deterministic spectra: tone band at 2.5 kHz louder in the morning."""
    rng = np.random.default_rng(loc * 1000 + start.toordinal() * 24 + start.hour)
    psd = -80 + rng.normal(0, 1, width)
    if 4 <= start.hour <= 6:
        psd[int(2500 // BAND)] = -40
    return {'psd': psd, 'bgn': psd - 5, 'act': np.full(width, 0.1 + 0.02 * start.hour),
            'aci': np.full(width, 0.5), 'ent': np.full(width, 0.3), 'p95': psd + 10}


def _load(conn, loc, days, width, hours=(0, 5, 12, 20)):
    """Per-recording rows for ``days`` and the month_hour/day aggregates built from them."""
    recs = []
    for day in days:
        mins = [h * 60 for h in hours]
        conn.execute(text("""INSERT INTO soundscape_days (feature_set_id, location_id, day, n_rec, minute_of_day,
            seconds, n_bands, flags) VALUES (:fs, :loc, :day, :n, :m, :s, :nb, :f)"""),
                     {'fs': FS, 'loc': loc, 'day': day, 'n': len(mins), 'm': mins, 's': [300] * len(mins),
                      'nb': [width] * len(mins), 'f': [0] * len(mins)})
        per = [_recording(loc, datetime(day.year, day.month, day.day, h), width) for h in hours]
        recs += [(day, h, r) for h, r in zip(hours, per)]
        for ix, code, _s, scale, off, _c in DEFS:
            conn.execute(text('INSERT INTO soundscape_values VALUES (:loc, :ix, :day, :v)'),
                         {'loc': loc, 'ix': ix, 'day': day,
                          'v': _encode(np.stack([r[code] for r in per]), scale, off)})
    # aggregates, mean per slot (power mean where the index says so)
    for ix, code, _s, scale, off, comb in DEFS:
        lin = (lambda x: 10 ** (x / 10)) if comb == 'power_mean' else (lambda x: x)
        back = (lambda x: 10 * np.log10(x)) if comb == 'power_mean' else (lambda x: x)
        for month in sorted({d.replace(day=1) for d in days}):
            slots = np.full((24, width), np.nan)
            n = [0] * 24
            for h in range(24):
                rows = [lin(r[code]) for d, hh, r in recs if hh == h and d.replace(day=1) == month]
                if rows:
                    slots[h] = back(np.mean(rows, axis=0))
                    n[h] = len(rows)
            conn.execute(text("INSERT INTO soundscape_aggregates (kind, index_id, period_start, location_id,"
                              " n_bands, n, v) VALUES ('month_hour', :ix, :p, :loc, :nb, :n, :v)"),
                         {'ix': ix, 'p': month, 'loc': loc, 'nb': width, 'n': n, 'v': _encode(slots, scale, off)})
        for day in days:
            rows = [lin(r[code]) for d, hh, r in recs if d == day]
            conn.execute(text("INSERT INTO soundscape_aggregates (kind, index_id, period_start, location_id,"
                              " n_bands, n, v) VALUES ('day', :ix, :p, :loc, :nb, :n, :v)"),
                         {'ix': ix, 'p': day, 'loc': loc, 'nb': width, 'n': [len(rows)],
                          'v': _encode(back(np.mean(rows, axis=0)), scale, off)})


MAY = [date(2026, 5, 1) + timedelta(days=i) for i in range(31)]
JUNE = [date(2026, 6, 1), date(2026, 6, 2)]


@pytest.fixture(scope='module')
def engine():
    root = tempfile.mkdtemp(prefix='pamss_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    with eng.begin() as c:
        c.exec_driver_sql(SCHEMA)
        c.exec_driver_sql(open(MIGRATION, encoding='utf-8').read())
        c.exec_driver_sql(open(ECO_MIGRATION, encoding='utf-8').read())   # region lists (2026-12-16)
        c.execute(text("INSERT INTO soundscape_feature_sets VALUES (3, 'towsey_93.75hz_v3', 93.75, '{}', NULL)"))
        for ix, code, st, scale, off, comb in DEFS:
            c.execute(text("""INSERT INTO soundscape_indices (index_id, feature_set_id, code, kind, storage,
                value_scale, value_offset, unit, combine, title_uk, title_en)
                VALUES (:ix, 3, :code, 'spectral', :st, :sc, :off, 'dB FS', :comb, :code, :code)"""),
                      {'ix': ix, 'code': code, 'st': st, 'sc': scale, 'off': off, 'comb': comb})
        _load(c, 1, MAY + JUNE, 128)                 # 24 kHz recorder
        _load(c, 2, JUNE, 256)                       # 48 kHz recorder
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)



@pytest.mark.integration
def test_registry_and_whole_month_equals_partial(engine):
    with engine.connect() as c:
        reg = ss.load_registry(c)
        assert reg.feature_set_id == 3 and reg.get('psd').combine == 'power_mean'
        codes = ('psd', 'act')
        via_agg = ss.accumulate(c, reg, [1], date(2026, 5, 1), date(2026, 5, 31), codes)
        # force the per-recording path by splitting May in two partial ranges
        part = ss.accumulate(c, reg, [1], date(2026, 5, 1), date(2026, 5, 15), codes)
        part2 = ss.accumulate(c, reg, [1], date(2026, 5, 16), date(2026, 5, 31), codes)
    m_agg, n_agg = ss.merged(via_agg, [1], 'psd', 'power_mean', 128)
    acc = ss.Acc(128)
    for a in (part[(1, 'psd')], part2[(1, 'psd')]):
        acc.s += a.s
        acc.n += a.n
    m_rows, n_rows = ss.merged({(1, 'psd'): acc}, [1], 'psd', 'power_mean', 128)
    assert n_agg[5, 0] == n_rows[5, 0] == 31
    assert np.nanmax(np.abs(m_agg - m_rows)) < 0.6           # quantisation of the stored means only
    tone = int(2500 // BAND)
    assert m_agg[5, tone] > m_agg[12, tone] + 30             # morning tone


@pytest.mark.integration
def test_mixed_widths_and_location_values(engine):
    with engine.connect() as c:
        reg = ss.load_registry(c)
        accs = ss.accumulate(c, reg, [1, 2], date(2026, 6, 1), date(2026, 6, 2), ('psd', 'bgn', 'act'))
    m, n = ss.diel_matrix(accs, reg, [1, 2], 'psd', 256)
    assert n[5, 10] == 4 and n[5, 200] == 2                  # high bands only from the 48 kHz recorder
    pmn, _ = ss.diel_matrix(accs, reg, [1], ss.PMN, 256)
    assert np.nanmean(pmn[0, :128]) == pytest.approx(5, abs=0.6)
    vals = ss.location_values(accs, reg, [1, 2], 'psd', 256, 2000, 3000, 4, 7)
    assert set(vals) == {1, 2} and vals[1]['value'] > -80
    lines = ss.hourly_lines(accs, reg, [1, 2], 256, 0, 24000)
    assert lines['level'][3] is None and lines['level'][5] is not None
    assert -1 <= lines['ndsi'][5] <= 1


@pytest.mark.integration
def test_series_all_hours_and_hour_window(engine):
    with engine.connect() as c:
        reg = ss.load_registry(c)
        all_h = ss.series(c, reg, [1], date(2026, 5, 30), date(2026, 6, 2), 'psd', 2400, 2600, 0, 24)
        morning = ss.series(c, reg, [1], date(2026, 5, 30), date(2026, 6, 2), 'psd', 2400, 2600, 4, 7)
        pmn = ss.series(c, reg, [1], date(2026, 5, 30), date(2026, 6, 2), ss.PMN, 0, 12000, 0, 24)
    assert [p['day'] for p in all_h] == ['2026-05-30', '2026-05-31', '2026-06-01', '2026-06-02']
    assert all(p['n'] == 4 for p in all_h) and all(p['n'] == 1 for p in morning)
    assert morning[0]['value'] > all_h[0]['value']
    assert pmn[0]['value'] == pytest.approx(5, abs=0.6)


@pytest.mark.integration
def test_strip_rgb_shape(engine):
    with engine.connect() as c:
        reg = ss.load_registry(c)
        out = ss.strip(c, reg, 1, date(2026, 6, 1), date(2026, 6, 30))
    assert [d['day'] for d in out['days']] == ['2026-06-01', '2026-06-02']
    d = out['days'][0]
    assert len(d['rgb']) == len(d['minutes']) * d['width'] * 3


# ------------------------------------------------------------------ routes
@contextmanager
def _pam(engine):
    conns = []

    def connect():
        conns.append(engine.connect())
        return conns[-1]
    with patch('app.pam.soundscape_routes.get_pam_db_connection', side_effect=connect):
        from app.pam import soundscape_routes
        soundscape_routes._cache.clear()
        yield
    for c in conns:
        c.close()


def test_page_restricted_when_role_set(auth_client, monkeypatch):
    from app.pam import soundscape_routes
    monkeypatch.setattr(soundscape_routes, 'SOUNDSCAPE_MIN_ROLE', 'admin')
    c = auth_client(role='pam_verifier')
    assert c.get('/uk/pam/soundscape').status_code in (302, 403)
    assert c.get('/uk/api/pam/soundscape/summary').status_code == 403


@pytest.mark.integration
def test_anonymous_sees_public_locations_only(app, db_session, engine):
    c = app.test_client()
    with _pam(engine):
        assert c.get('/uk/pam/soundscape').status_code == 200
        scope = c.get('/uk/api/pam/soundscape/scope').get_json()
        assert [l['id'] for l in scope['locations']] == [1]          # location 2 is not public
        loc = scope['locations'][0]
        assert (loc['lat'], loc['lon']) == (49.901, 23.601)          # shifted point
        s = c.get('/uk/api/pam/soundscape/summary?loc=1,2&start_date=2026-06-01&end_date=2026-06-02').get_json()
        assert set(s['locations']) == {'1'}                          # 2 dropped from the request
        assert c.get('/uk/api/pam/soundscape/strip?loc=1,2&strip_loc=2').status_code == 404


def test_page_not_ready_without_tables(auth_client, mock_pam_conn):
    c = auth_client(role='admin')
    with mock_pam_conn(), patch('app.pam.soundscape_routes.get_pam_db_connection') as g:
        g.return_value.execute.return_value.scalar.return_value = False
        r = c.get('/uk/pam/soundscape')
    assert r.status_code == 200
    assert 'ще не завантажено' in r.get_data(as_text=True)


@pytest.mark.integration
def test_routes_end_to_end(auth_client, engine):
    c = auth_client(role='admin')
    with _pam(engine):
        page = c.get('/uk/pam/soundscape')
        assert page.status_code == 200 and 'soundscape.js' in page.get_data(as_text=True)
        scope = c.get('/uk/api/pam/soundscape/scope').get_json()
        assert {l['id'] for l in scope['locations']} == {1, 2}
        assert scope['default_end'] == '2026-06-02'
        loc1 = next(l for l in scope['locations'] if l['id'] == 1)
        assert loc1['biotopes'] == ['Ліс'] and loc1['f_max'] == 12000 and loc1['lat'] == 49.9
        q = 'start_date=2026-05-01&end_date=2026-06-02&loc=1,2&index=psd&f_lo=0&f_hi=24000'
        s = c.get('/uk/api/pam/soundscape/summary?' + q).get_json()
        assert len(s['diel']) == 24 and len(s['diel'][0]) == 256
        assert set(s['locations']) == {'1', '2'}
        ser = c.get('/uk/api/pam/soundscape/series?' + q).get_json()
        assert len(ser['points']) == 33
        st = c.get('/uk/api/pam/soundscape/strip?' + q + '&strip_loc=2').get_json()
        assert len(st['days']) == 2
        assert c.get('/uk/api/pam/soundscape/strip?' + q + '&strip_loc=99').status_code == 404
        # frequency range narrows the diel matrix
        s2 = c.get('/uk/api/pam/soundscape/summary?' + q.replace('f_lo=0', 'f_lo=2000')
                   .replace('f_hi=24000', 'f_hi=3000')).get_json()
        assert len(s2['diel'][0]) == 11


@pytest.mark.integration
def test_default_upper_frequency_is_12_khz(auth_client, engine):
    c = auth_client(role='admin')
    with _pam(engine):
        page = c.get('/uk/pam/soundscape').get_data(as_text=True)
        assert 'defaultFHi: 12000' in page
        s = c.get('/uk/api/pam/soundscape/summary?start_date=2026-06-01&end_date=2026-06-02&loc=1,2').get_json()
        assert s['f_top'] == 24000                       # the 48 kHz recorder still reaches 24 kHz
        assert len(s['diel'][0]) == 128                  # default view stops at 12 kHz
