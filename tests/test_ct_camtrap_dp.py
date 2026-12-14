"""Camtrap DP export (app/camera_traps/camtrap_dp.py).

* pure mapping helpers (types, taxa, time, deployments, observations);
* build_package end to end on hand-made inputs (zip layout, keys, metadata);
* the download route (dates required, 404 without data, zip on success);
* fetch_and_build SQL on a throwaway PostgreSQL (pgserver, optional).
"""
import csv
import io
import json
import shutil
import tempfile
import zipfile
from datetime import date, datetime, time, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from app.camera_traps import camtrap_dp as cdp

KYIV = ZoneInfo('Europe/Kyiv')


# ─── Types and taxa ───────────────────────────────────────────────────────────

@pytest.mark.parametrize('sid,expected', [
    (-1, 'blank'), (-5, 'human'), (-3, 'vehicle'), (-4, 'vehicle'), (-26, 'vehicle'),
    (-6, 'unknown'), (-2, 'animal'), (-28, 'animal'), (101, 'animal'),
])
def test_observation_type(sid, expected):
    assert cdp.observation_type(sid) == expected


def test_resolve_taxon_real_and_pseudo_species():
    assert cdp.resolve_taxon(101, {'scientific_name': 'Lynx lynx'}) == ('Lynx lynx', 'species')
    # Canid: lowest rank ct_db knows, not the pseudo name "canid".
    canid = {'scientific_name': 'canid', 'class': 'Mammalia', 'order_rank': 'Carnivora',
             'family': 'Canidae', 'genus': None}
    assert cdp.resolve_taxon(-28, canid) == ('Canidae', 'family')
    assert cdp.resolve_taxon(-18, {'scientific_name': 'otherbird', 'class': 'Aves'}) == ('Aves', 'class')
    assert cdp.resolve_taxon(-19, {'scientific_name': 'goat', 'genus': 'Capra'}) == ('Capra hircus', 'species')
    assert cdp.resolve_taxon(-5, {'scientific_name': 'Homo sapiens'}) == ('Homo sapiens', 'species')
    for sid in (-1, -2, -3, -6):
        assert cdp.resolve_taxon(sid, {'scientific_name': 'x'}) == ('', '')


# ─── Time ─────────────────────────────────────────────────────────────────────

def test_wall_clock_keeps_camera_time_and_adds_kyiv_offset():
    # Stored as "UTC" by ct_db, but the value is the camera's local time.
    summer = datetime(2026, 7, 1, 12, 0, 0, tzinfo=timezone.utc)
    winter = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    assert cdp.fmt_local(summer, KYIV) == '2026-07-01T12:00:00+03:00'
    assert cdp.fmt_local(winter, KYIV) == '2026-01-01T12:00:00+02:00'
    assert cdp.fmt_local(None, KYIV) == ''


def test_fmt_utc_is_a_real_instant():
    ts = datetime(2026, 7, 1, 15, 0, 0, tzinfo=KYIV)
    assert cdp.fmt_utc(ts) == '2026-07-01T12:00:00Z'
    assert cdp.fmt_utc(datetime(2026, 7, 1, 12, 0, 0)) == '2026-07-01T12:00:00Z'


# ─── Deployments ──────────────────────────────────────────────────────────────

def _s(sid, loc, start, end=None):
    return {'id': sid, 'location_id': loc, 'start': start, 'end': end or start}


def _dep(did, loc, s, e, name='', **kw):
    return dict(id=did, location_id=loc, name=name, start_date=s, end_date=e, **kw)


def test_series_go_to_matching_deployment_and_orphans_are_grouped():
    series = [
        _s(1, 10, datetime(2025, 6, 2, 10)),
        _s(2, 10, datetime(2025, 6, 20, 10)),
        # outside the deployment: two inferred groups split by a 16-day gap
        _s(3, 10, datetime(2025, 8, 1, 10)),
        _s(4, 10, datetime(2025, 8, 16, 10)),   # 15 days later: same group
        _s(5, 10, datetime(2025, 9, 1, 10)),    # 16 days later: new group
    ]
    deps, smap = cdp.assign_deployments(series, [_dep(7, 10, date(2025, 6, 1), date(2025, 6, 30), 'A1')])
    assert smap[1] == smap[2] == 'A1'
    assert smap[3] == smap[4] == 'loc10-20250801'
    assert smap[5] == 'loc10-20250901'
    real = next(d for d in deps if d['deploymentID'] == 'A1')
    assert real['start'] == datetime(2025, 6, 1) and real['end'] == datetime(2025, 6, 30, 23, 59, 59)
    inferred = next(d for d in deps if d['deploymentID'] == 'loc10-20250801')
    assert inferred['inferred'] and inferred['end'] == datetime(2025, 8, 16, 10)


def test_overlap_picks_the_shortest_deployment_and_unused_ones_are_dropped():
    series = [_s(1, 10, datetime(2025, 6, 10, 10))]
    deps, smap = cdp.assign_deployments(series, [
        _dep(1, 10, date(2025, 1, 1), date(2025, 12, 31), 'long'),
        _dep(2, 10, date(2025, 6, 1), date(2025, 6, 30), 'short'),
        _dep(3, 10, date(2024, 1, 1), date(2024, 2, 1), 'empty'),
    ])
    assert smap[1] == 'short'
    assert [d['deploymentID'] for d in deps] == ['short']


def test_deployment_covers_its_photos_and_is_clipped_to_window():
    series = [_s(1, 10, datetime(2025, 6, 1, 6), datetime(2025, 6, 1, 6, 0, 5)),
              _s(2, 10, datetime(2025, 6, 30, 23, 59, 50), datetime(2025, 7, 1, 0, 0, 10))]
    deps, _ = cdp.assign_deployments(
        series, [_dep(1, 10, date(2025, 5, 1), date(2025, 7, 31), 'X',
                      start_time=time(9, 0), end_time=time(12, 0))],
        window_start=date(2025, 6, 1), window_end=date(2025, 6, 30))
    d = deps[0]
    assert d['start'] == datetime(2025, 6, 1, 0, 0)          # clipped to the window
    assert d['end'] == datetime(2025, 7, 1, 0, 0, 10)         # but still holds series 2


def test_duplicate_deployment_names_fall_back_to_ids():
    series = [_s(1, 10, datetime(2025, 6, 2)), _s(2, 11, datetime(2025, 6, 2))]
    deps, smap = cdp.assign_deployments(series, [
        _dep(5, 10, date(2025, 6, 1), date(2025, 6, 30), 'SAME'),
        _dep(6, 11, date(2025, 6, 1), date(2025, 6, 30), 'SAME'),
    ])
    assert {smap[1], smap[2]} == {'dep5', 'dep6'}


def test_deployment_row_tags_and_timestamp_issues():
    dep = {'deploymentID': 'A1', 'location_id': 10, 'inferred': False,
           'start': datetime(2025, 6, 1), 'end': datetime(2025, 6, 30, 23, 59, 59),
           'source': {'study_year': 2025, 'study_season': 'Summer', 'camera_id': '0405',
                      'camera_model': 'Cuddeback C', 'qc_stolen': True,
                      'qc_local_datetime_not_set': True, 'qc_comment': 'moved'}}
    row = cdp.deployment_row(dep, {'name': 'L', 'lat': 49.1, 'lon': 24.2}, KYIV, 'Forest')
    assert row['deploymentGroups'] == 'studyYear:2025 | season:Summer'
    assert 'qc:stolen' in row['deploymentTags'] and 'source:biomonDeployment' in row['deploymentTags']
    assert row['timestampIssues'] == 'true'
    assert row['cameraID'] == '0405' and row['deploymentComments'] == 'moved'
    assert row['deploymentStart'] == '2025-06-01T00:00:00+03:00'


# ─── Media and observations ───────────────────────────────────────────────────

def test_media_offset_follows_a_corrected_series():
    series = {'start': datetime(2025, 1, 5, 23, 46, 16), 'end': datetime(2025, 1, 5, 23, 46, 17)}
    ok = {'first_in_series': datetime(2025, 1, 5, 23, 46, 16),
          'last_in_series': datetime(2025, 1, 5, 23, 46, 17)}
    assert cdp.media_offset(ok, series) == 0
    year_off = {'first_in_series': datetime(2024, 1, 5, 23, 46, 16),
                'last_in_series': datetime(2024, 1, 5, 23, 46, 17)}
    assert cdp.media_offset(year_off, series) == 366 * 86400


def _occ(**kw):
    row = {'observation_id': 42, 'species_id': 101, 'scientific_name': 'Lynx lynx',
           'kingdom': 'Animalia', 'class': 'Mammalia', 'order_rank': 'Carnivora',
           'family': 'Felidae', 'genus': 'Lynx', 'max_quantity': 1,
           'identifier_user_ids': '3|4', 'row_kind': 'human_consensus',
           'ai_confidence': None, 'ai_model_name': None}
    row.update(kw)
    return row


SERIES = {'start': datetime(2025, 6, 2, 10), 'end': datetime(2025, 6, 2, 10, 0, 30)}


def test_observation_row_human_with_sex_behaviour_and_names():
    o = cdp.observation_row(_occ(), 'A1', SERIES, {3: 'Ann', 4: 'Bo'},
                            [('Moving', 2), ('Female', 1), ('Vigilance', 1)],
                            datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc))
    assert o['observationID'] == '42_101' and o['eventID'] == '42' and o['mediaID'] == ''
    assert o['observationLevel'] == 'event' and o['observationType'] == 'animal'
    assert o['sex'] == 'female' and o['behavior'] == 'Moving | Vigilance'
    assert o['classificationMethod'] == 'human' and o['classifiedBy'] == 'Ann | Bo'
    assert o['classificationTimestamp'] == '2026-01-01T08:00:00Z'
    assert 'verification:human_consensus' in o['observationTags']


def test_sex_is_left_empty_for_groups_and_setup_is_flagged():
    o = cdp.observation_row(_occ(max_quantity=3), 'A1', SERIES, {}, [('Female', 1)], None)
    assert o['sex'] == '' and 'sex:female' in o['observationTags']
    h = cdp.observation_row(_occ(species_id=-5, scientific_name='Homo sapiens', max_quantity=1),
                            'A1', SERIES, {}, [('Photo traps maintenance', 2)], None)
    assert h['observationType'] == 'human' and h['cameraSetupType'] == 'setup'


def test_observation_row_ai_and_blank():
    ai = cdp.observation_row(_occ(row_kind='ai', identifier_user_ids=None, ai_confidence=0.9312,
                                  ai_model_name='DeepFaune 1.3'), 'A1', SERIES, {}, [], None)
    assert ai['classificationMethod'] == 'machine' and ai['classifiedBy'] == 'DeepFaune 1.3'
    assert ai['classificationProbability'] == 0.931
    blank = cdp.observation_row(_occ(species_id=-1, scientific_name='empty', max_quantity=1),
                                'A1', SERIES, {}, [], None)
    assert blank['observationType'] == 'blank' and blank['count'] == '' and blank['scientificName'] == ''


# ─── build_package ────────────────────────────────────────────────────────────

def _inputs(**over):
    series = [_s(42, 10, datetime(2025, 6, 2, 10), datetime(2025, 6, 2, 10, 0, 30)),
              _s(43, 10, datetime(2025, 6, 5, 3)),
              _s(44, 11, datetime(2025, 6, 9, 1)),       # blank-only location, not exported
              _s(45, 10, datetime(1900, 1, 1))]           # EXIF placeholder: dropped
    photos = [
        {'id': 1, 'observation_id': 42, 'original_filename': 'IMG_1.JPG',
         'captured_at': datetime(2025, 6, 2, 10), 'is_favorite': True,
         'first_in_series': datetime(2025, 6, 2, 10), 'last_in_series': datetime(2025, 6, 2, 10, 0, 30)},
        {'id': 2, 'observation_id': 42, 'original_filename': 'IMG_2.JPG',
         'captured_at': datetime(2025, 6, 2, 10, 0, 30), 'is_favorite': False,
         'first_in_series': datetime(2025, 6, 2, 10), 'last_in_series': datetime(2025, 6, 2, 10, 0, 30)},
        {'id': 3, 'observation_id': 44, 'original_filename': 'IMG_3.JPG',
         'captured_at': datetime(2025, 6, 9, 1), 'is_favorite': False,
         'first_in_series': datetime(2025, 6, 9, 1), 'last_in_series': datetime(2025, 6, 9, 1)},
    ]
    kw = dict(
        series=series,
        real_deployments=[_dep(7, 10, date(2025, 6, 1), date(2025, 6, 30), 'A1')],
        locations={10: {'name': 'L10', 'lat': 49.5, 'lon': 24.5},
                   11: {'name': 'L11', 'lat': 49.6, 'lon': 24.7}},
        habitats={10: 'Forest'},
        occurrence={'rows': [_occ(), _occ(observation_id=43, species_id=-28, scientific_name='canid',
                                          family='Canidae', genus=None)],
                    'user_map': {3: 'Ann'}, 'total_count': 2},
        behaviors={}, last_votes={},
        species_info={101: {'common_name_ua': 'Рись', 'common_name_en': 'Lynx'}},
        photos=photos, media_url=lambda pid: f'https://biomon.app/uk/camera-traps/photo-file/{pid}/raw',
        meta={'institutions': [{'name': 'Roztochya Nature Reserve', 'code': 'RSNR'}],
              'contact_name': 'Ann', 'contact_email': 'ann@example.org',
              'data_license': 'CC-BY-4.0', 'media_license': 'CC-BY-NC-4.0'},
        window_start=date(2025, 6, 1), window_end=date(2025, 6, 30))
    kw.update(over)
    return kw


def _read(buf):
    zf = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    tables = {n: list(csv.DictReader(io.StringIO(zf.read(f'{n}.csv').decode('utf-8'))))
              for n in ('deployments', 'media', 'observations')}
    return zf, json.loads(zf.read('datapackage.json')), tables


def test_build_package_layout_keys_and_metadata():
    buf = io.BytesIO()
    counts = cdp.build_package(buf, **_inputs())
    zf, pkg, t = _read(buf)
    assert sorted(zf.namelist()) == ['datapackage.json', 'deployments.csv', 'media.csv', 'observations.csv']
    for name, fields in (('deployments', cdp.DEPLOYMENT_FIELDS), ('media', cdp.MEDIA_FIELDS),
                         ('observations', cdp.OBSERVATION_FIELDS)):
        header = zf.read(f'{name}.csv').decode('utf-8').splitlines()[0].split(',')
        assert header == fields
        assert not zf.read(f'{name}.csv').startswith(b'\xef\xbb\xbf')  # no BOM

    # Effort: the blank-only location 11 stays as an (inferred) deployment.
    dep_ids = {d['deploymentID'] for d in t['deployments']}
    assert dep_ids == {'A1', 'loc11-20250609'}
    # Foreign keys hold; media only for exported series.
    assert {m['mediaID'] for m in t['media']} == {'1', '2'}
    assert all(m['deploymentID'] in dep_ids for m in t['media'])
    assert all(o['deploymentID'] in dep_ids for o in t['observations'])
    assert t['media'][0]['filePublic'] == 'false' and t['media'][0]['favorite'] == 'true'
    assert t['media'][0]['filePath'].endswith('/photo-file/1/raw')
    assert counts == {'deployments': 2, 'inferred_deployments': 1, 'media': 2,
                      'observations': 2, 'skipped_observations': 0, 'taxa': 2}

    for key in ('resources', 'profile', 'created', 'contributors', 'project', 'spatial',
                'temporal', 'taxonomic'):
        assert key in pkg
    assert pkg['profile'] == cdp.PROFILE_URL
    assert [r['schema'] for r in pkg['resources']] == list(cdp.SCHEMA_URLS.values())
    assert {lic['scope'] for lic in pkg['licenses']} == {'data', 'media'}
    assert pkg['temporal'] == {'start': '2025-06-01', 'end': '2025-06-30'}
    assert pkg['spatial']['type'] == 'Polygon'
    assert pkg['project']['observationLevel'] == ['event']
    assert pkg['project']['samplingDesign'] == 'opportunistic'
    taxa = {x['scientificName']: x for x in pkg['taxonomic']}
    assert taxa['Lynx lynx']['vernacularNames'] == {'ukr': 'Рись', 'eng': 'Lynx'}
    assert taxa['Canidae']['taxonRank'] == 'family'
    assert pkg['name'] == 'biomon-camera-traps-rsnr-2025-06-01-2025-06-30'
    contact = next(c for c in pkg['contributors'] if c['role'] == 'contact')
    assert contact['email'] == 'ann@example.org'


def test_build_package_without_series_raises_nodata():
    with pytest.raises(cdp.NoData):
        cdp.build_package(io.BytesIO(), **_inputs(series=[], occurrence={'rows': []}))


def test_sampling_design_from_deployments():
    sys_ = {'source': {'study_design': 'general monitoring, systematic random'}}
    tgt = {'source': {'study_design': 'large carnivores, roads and trails'}}
    assert cdp.auto_sampling_design([sys_, sys_, tgt]) == 'systematicRandom'
    assert cdp.auto_sampling_design([sys_, tgt]) == 'targeted'
    assert cdp.auto_sampling_design([{'source': None}]) == 'opportunistic'


# ─── Route ────────────────────────────────────────────────────────────────────

URL = '/uk/camera-traps/api/data-download-camtrap-dp'


def test_route_requires_dates(auth_client):
    c = auth_client(role='admin')
    assert c.get(URL).status_code == 400


def test_route_returns_zip(auth_client):
    c = auth_client(role='admin')

    def fake(out, filters, meta, media_url):
        assert filters['aggregation'] == 'none'
        assert media_url(5).endswith('/uk/camera-traps/photo-file/5/raw')
        assert meta['data_license'] == 'CC0-1.0'
        out.write(b'PK-zip')
        return {}

    with patch('app.camera_traps.camtrap_dp.fetch_and_build', side_effect=fake):
        r = c.get(URL + '?start_date=2025-01-01&end_date=2025-12-31&aggregation=location_day'
                  '&dp_data_license=CC0-1.0')
    assert r.status_code == 200
    assert r.mimetype == 'application/zip'
    assert 'camtrap-dp_all_2025-01-01_2025-12-31.zip' in r.headers['Content-Disposition']
    assert r.data == b'PK-zip'


def test_route_404_when_nothing_to_export(auth_client):
    c = auth_client(role='admin')
    with patch('app.camera_traps.camtrap_dp.fetch_and_build', side_effect=cdp.NoData()):
        r = c.get(URL + '?start_date=2025-01-01&end_date=2025-12-31')
    assert r.status_code == 404


def test_route_denies_viewer(auth_client):
    c = auth_client(role='viewer')
    r = c.get(URL + '?start_date=2025-01-01&end_date=2025-12-31')
    assert r.status_code in (302, 403, 404)


# ─── SQL on a real PostgreSQL ─────────────────────────────────────────────────

@pytest.fixture(scope='module')
def pg():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine
    root = tempfile.mkdtemp(prefix='camtrapdp_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


def test_fetch_and_build_on_postgres(app, db_session, pg):
    from sqlalchemy import text
    from app.camera_traps.database import CTBase
    from app.camera_traps import models  # noqa: F401  (registers the tables)

    with pg.begin() as c:
        c.exec_driver_sql('DROP SCHEMA public CASCADE; CREATE SCHEMA public;')
    CTBase.metadata.create_all(pg)
    with pg.begin() as c:
        c.execute(text("""
            INSERT INTO species (id, scientific_name, common_name_ua, common_name_en, category, is_active,
                                 kingdom, "class", order_rank, family, genus)
            VALUES (-1, 'empty', 'Пусто', 'Empty', 'empty', true, NULL, NULL, NULL, NULL, NULL),
                   (101, 'Lynx lynx', 'Рись', 'Lynx', 'mammals', true,
                    'Animalia', 'Mammalia', 'Carnivora', 'Felidae', 'Lynx');
            INSERT INTO locations (id, name, latitude, longitude, latitude_public, longitude_public,
                                   visibility_level, is_valid)
            VALUES (10, 'L10', 49.5, 24.5, 49.5, 24.5, 1, true);
            INSERT INTO location_institutions (location_id, institution_id) VALUES (10, 1);
            INSERT INTO deployments (id, location_id, name, start_date, end_date, history_unknown)
            VALUES (7, 10, 'A1', '2025-06-01', '2025-06-30', false);
            INSERT INTO observations (id, location_id, series_start_time, series_end_time, status,
                                      uploaded_by_id, flagged)
            VALUES (42, 10, '2025-06-02 10:00:00+00', '2025-06-02 10:00:30+00', 'completed', 1, false),
                   (43, 10, '2025-08-02 03:00:00+00', '2025-08-02 03:00:00+00', 'completed', 1, false);
            INSERT INTO photos (id, observation_id, original_filename, system_filename, captured_at,
                                status, identification_count, is_favorite)
            VALUES (1, 42, 'IMG_1.JPG', 's1.jpg', '2025-06-02 10:00:00+00', 'completed', 2, false),
                   (2, 42, 'IMG_2.JPG', 's2.jpg', '2025-06-02 10:00:30+00', 'completed', 2, false),
                   (3, 43, 'IMG_3.JPG', 's3.jpg', '2025-08-02 03:00:00+00', 'completed', 2, false);
            INSERT INTO identifications (id, photo_id, user_id, species_id, quantity, created_at)
            VALUES (1, 1, 3, 101, 1, '2025-07-01 08:00:00+00'), (2, 2, 3, 101, 1, '2025-07-01 08:00:00+00'),
                   (3, 1, 4, 101, 1, '2025-07-02 08:00:00+00'), (4, 2, 4, 101, 1, '2025-07-02 08:00:00+00'),
                   (5, 3, 3, -1, 1, '2025-09-01 08:00:00+00'), (6, 3, 4, -1, 1, '2025-09-01 08:00:00+00');
        """))

    filters = {'start_date': '2025-01-01', 'end_date': '2025-12-31', 'institution_ids': [1],
               'export_mode': 'consensus', 'filter_type': 'all', 'qc_exclude': []}
    buf = io.BytesIO()
    with app.test_request_context(), \
            patch('app.camera_traps.database.get_ct_engine', return_value=pg), \
            patch('app.camera_traps.data_export.get_ct_engine', return_value=pg):
        counts = cdp.fetch_and_build(buf, filters, {'institutions': []},
                                     lambda pid: f'https://x/{pid}', tz_name='Europe/Kyiv')
    _zf, pkg, t = _read(buf)
    assert counts['observations'] == 2 and counts['media'] == 3
    assert {d['deploymentID'] for d in t['deployments']} == {'A1', 'loc10-20250802'}
    lynx = next(o for o in t['observations'] if o['scientificName'] == 'Lynx lynx')
    assert lynx['eventStart'] == '2025-06-02T10:00:00+03:00'
    assert lynx['classificationTimestamp'] == '2025-07-02T08:00:00Z'
    assert lynx['deploymentID'] == 'A1'
    blank = next(o for o in t['observations'] if o['observationType'] == 'blank')
    assert blank['deploymentID'] == 'loc10-20250802'
    assert pkg['temporal'] == {'start': '2025-06-01', 'end': '2025-08-02'}
