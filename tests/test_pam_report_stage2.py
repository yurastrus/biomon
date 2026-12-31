"""PAM report, stage 2: own thresholds, arrival dates, species texts, the to-do file.

Pure rules, the SQL on a throwaway Postgres (skipped without ``pgserver``), DOCX, download.

Run:
    venv/Scripts/python -m pytest tests/test_pam_report_stage2.py -v
"""
import shutil
import tempfile
from datetime import date, datetime, timedelta
from unittest.mock import patch

import pytest
from docx import Document

from app.pam import gap_analysis as ga
from app.pam import report_kit as rk, report_pam, report_phenology as rp, report_routes
from app.pam import report_thresholds as rt, report_todo as td
from tests.test_pam_gap_analysis import make_raw
from tests.test_pam_report import _Inst, make_report


# ─── Thresholds ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize('value,votes,expected', [
    (0.10, 500, 0.50), (0.733, 500, 0.73), (0.999, 500, 0.99),
    (0.73, 49, None), (None, 500, None), (1.0, 500, None), (0.0, 500, None), (0.7, None, None)])
def test_usable_threshold(value, votes, expected):
    assert rt.usable(value, votes) == expected


def test_no_own_thresholds_leaves_the_query_alone():
    assert rt.filter_sql({}, 'd.confidence', 'd.confidence >= :confidence') == ('d.confidence >= :confidence', {})


def test_own_threshold_works_both_ways():
    # Scores in the fixture: owl 0.75; robin and chaffinch 0.90 and more.
    def ids(own):
        return {s for per in ga.apply_threshold(make_raw(), 0.95, own).detections.values() for s in per}
    assert 11 not in ids(None) and 11 in ids({11: 0.70}) and 11 not in ids({11: 0.80})


@pytest.mark.parametrize('counts,expected', [((9, 20), True), ((10, 20), False), ((0, 19), False), (None, False)])
def test_unreliable_needs_enough_verdicts(counts, expected):
    assert rt.unreliable(counts) is expected


# ─── Dates ────────────────────────────────────────────────────────────────────

START, END = date(2026, 3, 1), date(2026, 8, 31)


def run(first, n, per_day=5, confirmed=0):
    return {first + timedelta(i): (per_day, confirmed) for i in range(n)}


def steady(n=5, first=date(2026, 1, 1), last=date(2026, 10, 31)):
    return {first + timedelta(i): n for i in range((last - first).days + 1)}


def test_single_early_bursts_are_not_an_arrival():
    days = {date(2026, 3, 20): (40, 0), date(2026, 4, 2): (9, 0), **run(date(2026, 4, 18), 40)}
    e = rp.events(days, steady(), START, END)
    assert e['start'] == date(2026, 4, 18) and e['end'] == date(2026, 5, 27)
    assert not (e['before'] or e['after'] or e['start_bound'] or e['end_bound'] or e['doubtful'])


def test_no_sustained_activity():
    assert rp.events({date(2026, 5, 1): (50, 1), date(2026, 5, 2): (2, 0)}, steady(), START, END) is None


def test_three_days_have_to_fit_in_a_week():
    d = date(2026, 5, 1)
    assert rp.sustained({d: (3, 0), d + timedelta(3): (3, 0), d + timedelta(6): (3, 0)})
    assert not rp.sustained({d: (3, 0), d + timedelta(3): (3, 0), d + timedelta(7): (3, 0)})


def test_song_before_the_period_is_not_an_arrival_on_its_first_day():
    e = rp.events(run(date(2026, 2, 10), 60), steady(), START, END)
    assert e['before'] and e['start'] == START and rp.arrival(e) is None


@pytest.mark.parametrize('before,bound', [(0, True), (2, True), (3, False)])
def test_start_is_a_bound_when_listening_grew(before, bound):
    recorders = {**steady(before), **steady(5, date(2026, 4, 10))} if before else steady(5, date(2026, 4, 10))
    assert rp.events(run(date(2026, 4, 10), 30), recorders, START, END)['start_bound'] is bound


def test_end_is_a_bound_when_listening_stopped():
    days = run(date(2026, 4, 10), 30)
    assert rp.events(days, steady(last=date(2026, 5, 9)), START, END)['end_bound']
    assert not rp.events(days, steady(), START, END)['end_bound']


def test_doubtful_start():
    early = {**run(date(2026, 3, 5), 3), **run(date(2026, 4, 20), 40, per_day=50)}
    assert rp.events(early, steady(), START, END)['doubtful']
    checked = {**early, date(2026, 3, 6): (5, 1)}
    e = rp.events(checked, steady(), START, END)
    assert e['confirmed'] and not e['doubtful']
    assert rp.events(run(date(2026, 4, 20), 40), steady(), START, END, unreliable=True)['doubtful']


def test_peak_is_per_recorder():
    days = {**run(date(2026, 4, 10), 14, per_day=10), **run(date(2026, 6, 1), 14, per_day=12)}
    recorders = {**steady(2), **steady(8, date(2026, 5, 15))}
    assert rp.events(days, recorders, START, END)['peak'][0] == date(2026, 4, 10)


def bird(sid, latin):
    return {'id': sid, 'latin': latin}


def test_arrivals_are_for_summer_visitors_only():
    windows = [{'start': START, 'end': END, 'label': '2026'}]
    may = run(date(2026, 5, 2), 30)
    winter = {**may, date(2026, 1, 15): (10, 0)}
    late = run(date(2026, 7, 2), 30)
    out = rp.build(windows, {0: {1: may, 2: may, 3: winter, 4: late}}, {0: steady()}, [
        bird(1, 'Oriolus oriolus'), bird(2, 'Strix aluco'), bird(3, 'Turdus philomelos'), bird(4, 'Apus apus')])
    assert set(out['arrivals']) == {1} and set(out['activity']) == {1, 2, 3, 4}


def test_year_without_recordings_has_no_date():
    windows = [{'start': START.replace(year=y), 'end': END.replace(year=y), 'label': str(y)} for y in (2025, 2026)]
    out = rp.build(windows, {1: {1: run(date(2026, 5, 2), 30)}}, {1: steady()}, [bird(1, 'Oriolus oriolus')])
    assert list(out['arrivals'][1]) == [1]


# ─── Silent recorders and the plan of work ────────────────────────────────────

def test_silent_recorders():
    locations = [{'id': i, 'name': str(i), 'last': date(2026, 6, 1)} for i in range(1, 6)]
    visits = {1: [(date(2026, 5, 1), 2), (date(2026, 6, 20), 1), (date(2026, 9, 1), 3)],   # 19 days silent
              2: [(date(2026, 6, 10), 1)],                                                 # 9: a normal visit
              4: [(date(2026, 5, 1), 2)]}                                                  # nobody came since
    out = td.silent_recorders(locations[:2] + locations[3:4], visits, today=date(2026, 7, 1))
    assert [(r['name'], r['days']) for r in out] == [('1', 19)]                             # 4: only 30 days
    out = td.silent_recorders(locations[3:4], visits, today=date(2026, 9, 1))
    assert out[0]['visit'] is None and out[0]['days'] == 92


def item(sid, redbook=None, days=5):
    return {'id': sid, 'name_uk': f'вид{sid}', 'name_en': f'sp{sid}', 'latin': f'L{sid}', 'redbook': redbook,
            'days': days, 'n_locations': 1}


def report_with_todo():
    rep = make_report(0.70)
    rep['unconfirmed'] = [item(20, 'rare', 90), item(21, 'rare', 8), item(22, None, 70), item(23, None, 6)]
    rep['checked'] = {20: (1, 40)}
    rep['classifiers'] = ['BirdNET 2.4']
    rep['compare'] = {'new': [{'id': 23}]}
    rep['phenology'] = {'years': ['2026'], 'species': [dict(item(24), redbook=None)], 'activity': {},
                        'arrivals': {24: {0: {'doubtful': True, 'start': date(2026, 4, 2)}}}}
    return rep


def test_plan_orders_and_splits():
    out = td.plan(report_with_todo(), START, END)
    assert [r['id'] for r in out['redbook']] == [21, 20]           # mostly wrong ones go last
    assert [r['id'] for r in out['new']] == [23] and [r['id'] for r in out['frequent']] == [22]
    assert out['early'] == {24: (date(2026, 4, 2), date(2026, 4, 9))}
    assert set(out['wanted']) == {20, 21, 22, 23}


@pytest.mark.parametrize('lang', ['uk', 'en'])
@pytest.mark.parametrize('exact', [True, False])
def test_todo_file(tmp_path, lang, exact):
    rep = dict(report_with_todo(), exact_coords=exact)
    clip = {'location': 'Loc', 'at': datetime(2026, 4, 2, 5, 1), 'score': 0.9996, 'file': 'SECRET.flac',
            'second': 12.0, 'on_site': True}
    with patch.object(td, 'fetch_clips', return_value={21: [clip], 24: [clip]}), \
         patch.object(td, 'fetch_visits', return_value={}):
        todo = td.collect(None, rep, 'TRUE', {}, START, END, today=date(2027, 1, 1))
    out = td.write_docx(todo, str(tmp_path / 't.docx'), lang=lang, institution_name='T', start=START, end=END)
    doc, t = Document(out), td.T[lang]
    heads = [p.text for p in doc.paragraphs if p.style.name == 'Heading 2']
    assert heads[:2] == [t['h_classifier'], t['h_redbook']] and t['h_arrivals'] in heads
    cells = '\n'.join(c.text for tb in doc.tables for r in tb.rows for c in r.cells)
    assert ('SECRET' in cells) is exact                 # file names may hold coordinates
    assert '1.000' not in cells and '1,000' not in cells


def test_nothing_to_do(tmp_path):
    todo = dict(td.plan({'species': []}, START, END), clips={}, early_clips={}, silent=[], no_frognet=0,
                short=[], imprecise=[], checked={}, exact=True)
    out = td.write_docx(todo, str(tmp_path / 't.docx'), lang='uk', institution_name='T', start=START, end=END)
    assert td.T['uk']['nothing'] in [p.text for p in Document(out).paragraphs]


def test_both_languages_have_the_same_keys():
    for table in (report_pam.T, td.T):
        assert set(table['uk']) == set(table['en'])


# ─── Report ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_docx_names_thresholds_marks_and_dates(tmp_path, lang):
    rep = make_report(0.70)
    robin = next(r for r in rep['species'] if r['id'] == 10)
    owl = next(r for r in rep['species'] if r['id'] == 11)
    owl['unreliable'] = True
    rep.update(own_thresholds={10: 0.5, 999: 0.6}, checked={11: (1, 30)}, exact_coords=True)
    e = rp.events(run(date(2026, 4, 18), 40, confirmed=1), steady(), START, END)
    rep['phenology'] = {'years': ['2026'], 'species': [robin, owl], 'arrivals': {10: {0: e}},
                        'activity': {10: e, 11: dict(e, start_bound=True, confirmed=False)}}
    out = tmp_path / 'r.docx'
    report_pam.write_docx(rep, str(out), lang=lang, institution_name='T', start=START, end=END, threshold=0.70,
                          tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    doc, t = Document(str(out)), report_pam.T[lang]
    body = '\n'.join(p.text for p in doc.paragraphs)
    assert t['h_phenology'] in body and '(1/30)' in body
    name = report_pam.species_label(robin, lang)
    assert f"{name} ({'0.50' if lang == 'en' else '0,50'})" in body
    assert t['sp_arrival'].format(date='18.04.2026 ' + t['phen_confirmed']) in body
    cells = [c.text for tb in doc.tables for r in tb.rows for c in r.cells]
    assert report_pam.species_label(owl, lang) + '‡' in cells
    assert '≤ 18.04' in cells and '18.04 ' + t['phen_confirmed'] in cells and '27.05' in cells


# ─── Download ─────────────────────────────────────────────────────────────────

def test_todo_download_is_a_second_file_of_the_job(auth_client, tmp_path):
    store = rk.JobStore(str(tmp_path / 'jobs'))
    cl = auth_client(role='analyst')
    with patch.object(report_routes, '_store', return_value=store), \
         patch.object(report_routes, '_report_institutions', return_value=[_Inst(5, 'Т', 'TST')]), \
         patch.object(report_routes, '_own_job', side_effect=store.read):
        job = store.create(1)
        store.update(job, status='done', filename='R.docx')
        with open(store.output_path(job), 'wb') as fh:
            fh.write(b'report')
        url = f'/uk/pam/api/report/download/{job}'
        assert cl.get(url).data == b'report'
        assert cl.get(url + '?file=todo').status_code == 404
        with open(store.output_path(job, 'todo'), 'wb') as fh:
            fh.write(b'todo')
        store.update(job, todo=True)
        r = cl.get(url + '?file=todo')
        assert r.data == b'todo' and 'TODO_R.docx' in r.headers['Content-Disposition']
        assert cl.get(f'/uk/pam/api/report/status/{job}').get_json()['todo'] is True


# ─── SQL ──────────────────────────────────────────────────────────────────────

DDL = """
CREATE TABLE locations (location_id int PRIMARY KEY, location_name text);
CREATE TABLE recordings (recording_id int PRIMARY KEY, location_id int, datetime_start timestamptz, filename text);
CREATE TABLE species (species_id int PRIMARY KEY, "class" text);
CREATE TABLE detections (detection_id int PRIMARY KEY, recording_id int, species_id int, confidence real, start_s real);
CREATE TABLE detection_verification_map (detection_id int, verification_result int);
CREATE TABLE segments (id int, detection_id bigint, status text);
CREATE TABLE models (model_id int, conf_column text);
CREATE TABLE evaluation (species_id int, model_id int, is_current boolean, p0_95_threshold numeric, logistic_n_samples int);
CREATE TABLE service_visits (id int, location_id int, visit_datetime timestamptz, visit_purpose_id int);
INSERT INTO locations VALUES (1, 'A'), (2, 'B');
INSERT INTO species VALUES (7, 'Aves'), (8, 'Aves');
INSERT INTO models VALUES (1, 'confidence'), (2, 'conf_perch_v2');
INSERT INTO evaluation VALUES (7, 1, true, 0.1, 500), (8, 1, true, NULL, 500), (8, 1, false, 0.6, 500), (8, 2, true, 0.6, 500);
INSERT INTO recordings VALUES (1, 1, '2026-05-01 21:30+00', 'a.wav'), (2, 1, '2026-05-02 04:00+00', 'b.wav'),
    (3, 2, '2026-05-05 04:00+00', 'c.wav'), (4, 2, '2026-05-09 04:00+00', 'd.wav');
-- species 7 (own 0.50): on the limit, below, best of the day, rejected; species 8 (0.95): on the limit, below
INSERT INTO detections VALUES (1, 1, 7, 0.5, 0), (2, 2, 7, 0.49, 0), (3, 2, 7, 0.9, 30), (4, 3, 7, 0.99, 0),
    (5, 3, 8, 0.95, 0), (6, 3, 8, 0.94, 3), (7, 4, 8, 0.4, 0);
INSERT INTO detection_verification_map VALUES (4, 0);
INSERT INTO segments VALUES (1, 3, 'pending'), (2, 5, 'archived');
INSERT INTO service_visits VALUES (1, 1, '2026-05-01 21:30+00', 2), (2, 1, '2026-06-01 10:00+00', 4),
    (3, 1, '2026-06-02 10:00+00', 3);
"""


@pytest.fixture(scope='module')
def conn():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine, text
    root = tempfile.mkdtemp(prefix='pam_rep2_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    with patch.object(ga, 'LOCAL_TZ', 'EET-2EEST,M3.5.0/3,M10.5.0/4'), engine.connect() as c:
        for statement in DDL.split(';\n'):
            if statement.strip():
                c.execute(text(statement))
        c.commit()
        yield c
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


def test_sql_only_the_current_reference_evaluation_counts(conn):
    assert rt.load(conn) == {7: 0.5}


def test_sql_daily_counts_with_own_threshold(conn):
    own = rt.load(conn)
    sql, params = rt.filter_sql(own)
    windows = [{'start': date(2026, 5, 1), 'end': date(2026, 5, 31), 'label': '2026'}]
    daily, recorders = rp.fetch(conn, windows, 'TRUE', {}, 0.95, 'TRUE', params, sql)
    # Both recordings of recorder 1 are on 2 May in Kyiv.
    assert daily[0] == {7: {date(2026, 5, 2): (2, 0)}, 8: {date(2026, 5, 5): (1, 0)}}
    assert recorders[0] == {date(2026, 5, 2): 1, date(2026, 5, 5): 1, date(2026, 5, 9): 1}


def test_sql_checked_counts_verdicts_at_the_score_in_use(conn):
    assert rt.checked(conn, 0.95, {7: 0.5}) == {7: (0, 1)}


def test_sql_clips_are_best_unchecked_one_per_location_day(conn):
    span = (date(2026, 5, 1), date(2026, 5, 31))
    out = td.fetch_clips(conn, {7: span, 8: span}, 'TRUE', {})
    assert [(c['location'], c['score'], c['on_site']) for c in out[7]] == [('A', pytest.approx(0.9), True)]
    assert out[7][0]['at'] == datetime(2026, 5, 2, 7, 0, 30)       # Kyiv time plus 30 s into the file
    assert [(c['score'], c['on_site']) for c in out[8]] == [(pytest.approx(0.95), False)]
    assert td.fetch_clips(conn, {}, 'TRUE', {}) == {}


def test_sql_visits_skip_other_purposes(conn):
    assert td.fetch_visits(conn, 'TRUE', {}) == {1: [(date(2026, 5, 2), 2), (date(2026, 6, 2), 3)]}
