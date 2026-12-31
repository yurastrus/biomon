"""PAM report: distances, share of recorders, comparison with earlier years.

Pure rules, the SQL on a throwaway Postgres (skipped without ``pgserver``), and
what the DOCX says about them.

Run:
    venv/Scripts/python -m pytest tests/test_pam_report_compare.py -v
"""
import re
import shutil
import tempfile
import zipfile
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from docx import Document

from app.pam import gap_analysis as ga
from app.pam import report_compare as rc, report_kit as rk, report_metrics as rm, report_pam
from tests.test_pam_report import META, make_report


# ─── Distances and share ──────────────────────────────────────────────────────

def test_distances_nearest_and_largest():
    # On a meridian 0.01 degree is 1.112 km: points at 0, 1 and 3 steps.
    d = rm.distances([(49.00, 24.0), (49.01, 24.0), (49.03, 24.0)])
    step = 1.11195
    assert d['min'] == pytest.approx(step, rel=1e-3)
    assert d['mean'] == pytest.approx(step * 4 / 3, rel=1e-3)
    assert d['max'] == pytest.approx(2 * step, rel=1e-3)
    assert d['largest'] == pytest.approx(3 * step, rel=1e-3)


@pytest.mark.parametrize('points', [[], [(49.0, 24.0)]])
def test_one_location_has_no_distance(points):
    assert rm.distances(points) is None


@pytest.mark.parametrize('days,confirmed,expected', [(1, 0, False), (2, 0, True), (1, 1, True), (0, 0, False)])
def test_presence_needs_two_days_or_a_confirmation(days, confirmed, expected):
    assert rm.is_present(days, confirmed) is expected


def test_share_counts_only_recorders_with_enough_effort():
    effort = {1: 10, 2: 30, 3: 12, 4: 50, 5: 11, 6: 9}      # six recorders, the last too short
    assert rm.share({1, 2, 6}, effort) == (pytest.approx(0.4), 2, 5)
    effort.pop(5)
    assert rm.share({1, 2, 6}, effort) == (None, 2, 4)      # four are too few


# ─── Year windows ─────────────────────────────────────────────────────────────

def spans(windows):
    return [(w['label'], w['start'].isoformat(), w['end'].isoformat()) for w in windows]


def test_same_window_every_year():
    assert spans(rm.year_windows(date(2026, 6, 1), date(2026, 9, 30), 2024)) == [
        ('2024', '2024-06-01', '2024-09-30'), ('2025', '2025-06-01', '2025-09-30'),
        ('2026', '2026-06-01', '2026-09-30')]


def test_winter_is_one_season():
    assert spans(rm.year_windows(date(2025, 12, 1), date(2026, 2, 28), 2023)) == [
        ('2023/24', '2023-12-01', '2024-02-29'), ('2024/25', '2024-12-01', '2025-02-28'),
        ('2025/26', '2025-12-01', '2026-02-28')]


def test_leap_day_and_running_period():
    assert spans(rm.year_windows(date(2024, 2, 1), date(2024, 2, 29), 2023))[0][2] == '2023-02-28'
    cut = rm.year_windows(date(2026, 1, 1), date(2026, 12, 31), 2025, today=date(2026, 5, 10))
    assert [w['end'] for w in cut] == [date(2025, 5, 10), date(2026, 5, 10)]


def test_period_over_a_year_has_no_windows():
    assert rm.year_windows(date(2025, 1, 1), date(2025, 12, 31), 2024) is not None
    assert rm.year_windows(date(2025, 1, 1), date(2026, 1, 1), 2024) is None


# ─── Intervals ────────────────────────────────────────────────────────────────

def test_rate_interval_over_recorders():
    boot = rm.Bootstrap({i: 100 for i in range(10)})
    rate, lo, hi = boot.rate({0: 50, 1: 50})
    assert rate == pytest.approx(10) and lo < rate < hi
    assert rm.Bootstrap({1: 100}).rate({1: 10}) == (pytest.approx(10), None, None)


def test_absence_is_not_certain():
    assert rm.Bootstrap({i: 100 for i in range(10)}).rate({}) == (0, 0, pytest.approx(0.3))


def test_change_needs_separate_intervals():
    assert rm.change((5, 4, 6), (1, 0.5, 2)) == 'higher'
    assert rm.change((1, 0.5, 2), (5, 4, 6)) == 'lower'
    assert rm.change((5, 1, 9), (1, 0.5, 2)) == 'within'
    assert rm.change((5, None, None), (1, 0.5, 2)) is None


# ─── build() ──────────────────────────────────────────────────────────────────

def info(name, redbook=None, cls='Aves'):
    return {'name_uk': name, 'name_en': name, 'latin': name, 'class': cls, 'order': None,
            'family': '', 'redbook': redbook}


LOCATIONS = {i: {'lat': 49 + i / 100, 'lon': 24.0, 'precise': i != 6} for i in range(1, 7)}


def raw_rows(detections, species, effort_years=(0, 2)):
    return {'effort': [(i, lid, 50, 100) for i in effort_years for lid in range(1, 7)],
            'detections': detections, 'species': species}


def det(idx, lid, sid, n_days, n=None, release='BirdNET 2.4', confirmed=0):
    days = [date(2024 + idx, 5, 1) + timedelta(d) for d in range(n_days)]
    return (idx, lid, sid, release, days, days[:confirmed] or None, n or n_days, confirmed)


def built(detections, species, **kw):
    windows = rm.year_windows(date(2026, 5, 1), date(2026, 8, 31), 2024)
    effort_years = kw.pop('effort_years', (0, 2))
    return rc.build(windows, raw_rows(detections, species, effort_years), LOCATIONS, **kw)


def names(rows):
    return {r['latin'] for r in rows}


def test_year_without_monitoring_is_a_gap_not_zero():
    out = built([det(0, 1, 7, 5), det(2, 1, 7, 5)], {7: info('A')})
    assert [y['has_effort'] for y in out['years']] == [True, False, True]
    assert 1 not in out['species'][0]['cells'] and out['base'] == 0


def test_minimum_has_to_be_reached_in_one_year_only():
    out = built([det(0, 1, 7, 6), det(2, 1, 7, 2), det(2, 1, 8, 4)],
                {7: info('A'), 8: info('B')}, min_detections=5)
    assert names(out['species']) == {'A'}
    assert out['species'][0]['cells'][2]['below_min'] and not out['species'][0]['cells'][0]['below_min']


def test_red_book_species_need_a_confirmed_detection():
    out = built([det(2, 1, 7, 9), det(0, 1, 8, 9, confirmed=1)],
                {7: info('A', 'rare'), 8: info('B', 'rare')})
    assert names(out['species']) == {'B'}


def test_verified_report_lists_confirmed_species_with_automatic_numbers():
    out = built([det(0, 1, 7, 9), det(2, 1, 7, 9, confirmed=2), det(2, 1, 8, 9)],
                {7: info('A'), 8: info('B')}, verified_only=True, min_detections=2)
    assert names(out['species']) == {'A'}
    assert out['species'][0]['cells'][0]['n'] == 9


def test_new_and_missing_species():
    out = built([det(0, 1, 7, 5), det(2, 1, 8, 5)], {7: info('A'), 8: info('B')})
    assert names(out['new']) == {'B'} and names(out['missing']) == {'A'}


def test_year_without_the_right_classifier_is_unknown():
    """Frogs come from FrogNET; a year it was not run on is not a year without frogs."""
    out = built([det(0, 1, 7, 5), det(2, 1, 7, 5), det(0, 1, 9, 40, release='FrogNET 3')],
                {7: info('A'), 9: info('Frog', cls='Amphibia')})
    frog = next(r for r in out['species'] if r['latin'] == 'Frog')
    assert 2 not in frog['cells'] and frog['change'] is None and not out['missing']
    assert out['not_analysed'] == {'2026': ['FrogNET']}


def test_different_releases_are_reported():
    out = built([det(0, 1, 7, 5), det(2, 1, 7, 5, release='BirdNET 3.0')], {7: info('A')})
    assert out['mixed'] == {'BirdNET 2.4': ['2024'], 'BirdNET 3.0': ['2026']} and out['n_mixed'] == 1


def test_distances_leave_out_imprecise_locations():
    out = built([det(2, lid, 7, 5) for lid in (1, 2, 6)], {7: info('A')})
    cell = out['species'][0]['cells'][2]
    assert cell['n_locations'] == 3 and cell['distances']['n'] == 2
    assert cell['share'] == pytest.approx(0.5)


# ─── DOCX ─────────────────────────────────────────────────────────────────────

def write(tmp_path, rep, lang='uk'):
    out = tmp_path / 'r.docx'
    report_pam.write_docx(rep, str(out), lang=lang, institution_name='T', start=date(2026, 5, 1),
                          end=date(2026, 8, 31), tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    return out


def document_xml(path):
    return zipfile.ZipFile(path).read('word/document.xml').decode()


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_docx_with_comparison(tmp_path, lang):
    rep = make_report(0.70)
    rep['compare'] = built([det(0, 1, 7, 40), det(2, 1, 7, 5), det(0, 2, 9, 40, release='FrogNET 3')],
                           {7: info('Aa'), 9: info('Frog', cls='Amphibia')})
    out = write(tmp_path, rep, lang)
    t, doc = report_pam.T[lang], Document(str(out))
    level1 = [p.text for p in doc.paragraphs if p.style.name == 'Heading 1']
    level2 = [p.text for p in doc.paragraphs if p.style.name == 'Heading 2']
    assert level1 == [t['h_main']]
    assert level2 == [t[k] for k in ('h_summary', 'h_effort', 'h_redbook', 'h_species',
                                     'h_distribution', 'h_activity', 'h_compare')]
    body = '\n'.join(p.text for p in doc.paragraphs)
    assert t['mode_compare'].format(first='2024', last='2026') in body
    assert '2026: ' + t['cmp_not_analysed_item'].format(year='', names='FrogNET').strip(': ') in body
    # Every reference points at a bookmark that exists, and all carry the module's prefix.
    xml = document_xml(out)
    marks, refs = set(re.findall(r'w:bookmarkStart[^>]*w:name="([^"]+)"', xml)), set(re.findall(r'REF (\w+) ', xml))
    assert refs and refs <= marks and all(m.startswith('pam_') for m in marks)
    assert '{tab:' not in body


@pytest.mark.parametrize('reason', ['no_data', 'too_long', None])
def test_docx_without_comparison(tmp_path, reason):
    rep = make_report(0.70)
    rep['compare_absent'] = reason
    t = report_pam.T['uk']
    body = '\n'.join(p.text for p in Document(str(write(tmp_path, rep))).paragraphs)
    assert t['mode_single'] in body
    assert (t['h_compare'] in body) is bool(reason)
    if reason:
        assert t['cmp_absent'][reason] in body


def test_species_columns_agreed_with_the_camera_trap_report(tmp_path):
    doc = Document(str(write(tmp_path, make_report(0.70))))
    lead = report_pam.T['uk']['lead_cols']
    heads = [[c.text for c in tb.rows[0].cells][:7] for tb in doc.tables]
    assert heads.count(lead) == 2          # Red Data Book and species tables
    assert lead == ['Вид', 'Латинська назва', 'ЧКУ', 'Локацій', 'Частка локацій, %',
                    'Між сусідніми локаціями, км: мін / сер / макс', 'Найбільша відстань, км']


def test_unconfirmed_red_book_species_leave_the_report():
    from tests.test_pam_gap_analysis import D0, make_raw
    raw = make_raw()
    data = ga.apply_threshold(raw, 0.70)
    view, n = report_pam.drop_unconfirmed_redbook(data, META)
    assert n == 1 and 11 not in view.species
    raw.confirmed = {1: {11: {D0}}}
    view, n = report_pam.drop_unconfirmed_redbook(ga.apply_threshold(raw, 0.70), META)
    assert n == 0 and 11 in view.species


# ─── SQL ──────────────────────────────────────────────────────────────────────

DDL = """
CREATE TABLE locations (location_id int PRIMARY KEY);
CREATE TABLE recordings (recording_id int PRIMARY KEY, location_id int, datetime_start timestamptz,
                         duration_minutes numeric);
CREATE TABLE species (species_id int PRIMARY KEY, common_name_uk text, common_name_en text,
                      scientific_name text, "class" text, order_rank text, family text, redbook2021 text);
CREATE TABLE classifiers (classifier_id int PRIMARY KEY, name text, model_version text);
CREATE TABLE detections (detection_id int PRIMARY KEY, recording_id int, species_id int,
                         confidence numeric, classifier_id int);
CREATE TABLE detection_verification_map (detection_id int, verification_result int);
INSERT INTO locations VALUES (1), (2);
INSERT INTO species VALUES (7, 'А', 'A', 'Aa', 'Aves', 'X', 'Y', NULL);
INSERT INTO classifiers VALUES (1, 'BirdNET', '2.4');
-- 21:30 UTC on 31 May is already 1 June in Kyiv, 21:30 on 30 June already July.
INSERT INTO recordings VALUES (1, 1, '2024-05-31 21:30+00', 60), (2, 1, '2026-06-10 10:00+00', 60),
    (3, 1, '2026-06-10 12:00+00', 60), (4, 1, '2026-06-30 21:30+00', 60), (5, 2, '2023-06-05 10:00+00', 60);
-- kept by score; kept by score, same day; rejected; below the threshold but confirmed; below
INSERT INTO detections VALUES (1, 1, 7, 0.95, 1), (2, 2, 7, 0.96, 1), (3, 3, 7, 0.99, 1), (4, 2, 7, 0.99, 1),
    (5, 3, 7, 0.10, 1), (6, 2, 7, 0.90, 1), (7, 4, 7, 0.99, 1), (8, 5, 7, 0.99, 1);
INSERT INTO detection_verification_map VALUES (4, 0), (5, 1);
"""


@pytest.fixture(scope='module')
def conn():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine, text
    root = tempfile.mkdtemp(prefix='pam_cmp_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    # The bundled Postgres has no zone names, so Kyiv time is spelled out as a rule.
    with patch.object(ga, 'LOCAL_TZ', 'EET-2EEST,M3.5.0/3,M10.5.0/4'), engine.connect() as c:
        for statement in DDL.split(';\n'):
            if statement.strip():
                c.execute(text(statement))
        c.commit()
        yield c
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


START, END = date(2026, 6, 1), date(2026, 6, 30)


def test_sql_windows_skip_nothing_in_between(conn):
    windows, reason = rc.windows_for(conn, 'TRUE', {}, START, END)
    assert reason is None
    assert [(w['label'], w['recorder_days']) for w in windows] == [
        ('2023', 1), ('2024', 1), ('2025', 0), ('2026', 1)]
    assert [w['label'] for w in rc.windows_for(conn, 'TRUE', {}, START, END, from_year=2024)[0]] == [
        '2024', '2025', '2026']


def test_sql_no_earlier_data(conn):
    assert rc.windows_for(conn, 'l.location_id = :x', {'x': 99}, START, END) == ([], 'no_data')
    assert rc.windows_for(conn, 'TRUE', {}, date(2026, 11, 1), date(2026, 11, 30)) == ([], 'no_data')
    assert rc.windows_for(conn, 'TRUE', {}, date(2025, 1, 1), date(2026, 6, 1)) == ([], 'too_long')


def test_sql_counts_by_threshold_verdict_and_local_day(conn):
    windows, _reason = rc.windows_for(conn, 'TRUE', {}, START, END)
    raw = rc.fetch(conn, windows, 'TRUE', {}, 0.95)
    rows = {(r[0], r[1]): r for r in raw['detections']}
    assert rows[(1, 1)][4] == [date(2024, 6, 1)]            # Kyiv day
    now = rows[(3, 1)]
    assert now[3] == 'BirdNET 2.4' and now[4] == [date(2026, 6, 10)] and now[5] == [date(2026, 6, 10)]
    assert (now[6], now[7]) == (3, 1)       # 2, 3 by score and 5 confirmed; 4 rejected, 6 low, 7 is July
    assert raw['species'][7]['latin'] == 'Aa'
    assert (3, 1, 1, 2) in [(a, b, c, float(d)) for a, b, c, d in raw['effort']]
