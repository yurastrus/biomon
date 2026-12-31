"""Tests for the downloadable PAM report (Beta).

report_kit.py is an independent copy of the camera-trap one and is tested
there in full (tests/test_ct_report.py); here only what is PAM-specific:
the thresholded summary, the DOCX writer and the routes (analyst and up,
threshold, species visibility, job lifecycle).

Run:
    venv/Scripts/python -m pytest tests/test_pam_report.py -v
"""
import io
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from docx import Document

from app.pam import report_kit as rk, report_pam, report_routes
from tests.test_pam_gap_analysis import D0, make_raw
from app.pam import gap_analysis as ga

META = {10: {'class': 'Aves', 'redbook': None},
        11: {'class': 'Aves', 'redbook': 'rare'},
        12: {'class': 'Aves', 'redbook': None}}


def make_report(threshold=0.95, confirm=False):
    raw = make_raw()
    if confirm:
        raw.confirmed = {1: {11: {D0}}}
    data = ga.apply_threshold(raw, threshold)
    diel = {10: [0] * 4 + [5] * 6 + [0] * 14}
    return report_pam.summarize(data, META, diel)


def test_summary_applies_threshold():
    rep = make_report(0.95)
    f = rep['facts']
    assert f['recorder_days'] == 65 and f['hours'] == round(65 * 360 / 60)
    # robin 4 days, chaffinch 1 (0.95 kept, 0.90 dropped), owl 0.75 dropped
    assert f['n_records'] == 5 and f['n_species'] == 2
    assert f['threshold'] == 0.95
    low = make_report(0.70)['facts']
    assert low['n_records'] == 7 and low['n_species'] == 3 and low['n_redbook'] == 1


def test_confirmed_detection_counts_below_threshold():
    rep = make_report(0.95, confirm=True)
    owl = next(r for r in rep['species'] if r['latin'] == 'Strix aluco')
    assert owl['records'] == 1 and owl['confirmed'] == 1 and owl['redbook'] == 'rare'


def test_diel_rate_is_per_recording_hour():
    robin = next(r for r in make_report()['species'] if r['latin'] == 'Erithacus rubecula')
    # hour 5: 5 location-days over 1800 + 1800 + 90 minutes, per 10 hours
    assert robin['diel_rate'][5] == pytest.approx(600 * 5 / 3690)
    assert robin['diel_rate'][12] == 0


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_write_docx(tmp_path, lang):
    rep = make_report(0.70)
    out = tmp_path / 'r.docx'
    report_pam.write_docx(rep, str(out), lang=lang, institution_name='Test',
                          start=date(2026, 1, 1), end=date(2026, 12, 31),
                          tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False), threshold=0.70)
    doc = Document(str(out))
    text = '\n'.join(p.text for p in doc.paragraphs)
    t = report_pam.T[lang]
    for key in ('h_summary', 'h_effort', 'h_species', 'h_redbook', 'h_distribution', 'h_activity'):
        assert t[key] in text
    assert ('0,70' if lang == 'uk' else '0.70') in text
    cells = '\n'.join(c.text for tb in doc.tables for row in tb.rows for c in row.cells)
    assert 'Strix aluco' in cells


def test_kit_copy_is_independent():
    """The PAM module does not import the camera-trap module."""
    import app.pam.report_kit as pam_kit
    import app.pam.report_pam as pam_rep
    import app.pam.report_routes as pam_routes
    for mod in (pam_kit, pam_rep, pam_routes):
        src = open(mod.__file__, encoding='utf-8').read()
        assert 'camera_traps' not in src


# ─── Routes ───────────────────────────────────────────────────────────────────

BASE = '/uk/pam'


class _Inst:
    def __init__(self, id_, name, code):
        self.id, self.name_uk, self.name_en, self.code = id_, name, name, code


@pytest.fixture
def insts():
    with patch.object(report_routes, '_report_institutions',
                      return_value=[_Inst(5, 'Тест', 'TST')]), \
         patch.object(report_routes.rk, 'geodata_available', return_value=False):
        yield


@pytest.fixture
def store(tmp_path):
    s = rk.JobStore(str(tmp_path / 'jobs'))
    with patch.object(report_routes, '_store', return_value=s):
        yield s


@pytest.mark.parametrize('role', ['admin', 'manager', 'analyst'])
def test_page_open_from_analyst(auth_client, insts, role):
    assert report_routes.REPORT_MIN_ROLE == 'analyst'
    ok = auth_client(role=role).get(f'{BASE}/report')
    assert ok.status_code == 200 and b'name="threshold"' in ok.data


@pytest.mark.parametrize('role', ['pam_verifier', 'viewer'])
def test_page_closed_below_analyst(auth_client, insts, role):
    # PAM's role_required answers 403 (the CT one redirects)
    cl = auth_client(role=role)
    assert cl.get(f'{BASE}/report').status_code == 403
    assert cl.get(f'{BASE}/api/report/verified-count?institution_id=5&period=year&year=2026'
                  ).status_code == 403
    assert '/pam/report' not in cl.get(BASE).get_data(as_text=True)


GETS = ['report', 'api/report/options?institution_id=5', 'api/report/locations?institution_id=5',
        'api/report/status/' + 'a' * 32, 'api/report/download/' + 'a' * 32,
        'api/report/download/' + 'a' * 32 + '?file=todo']


@pytest.mark.parametrize('role', ['pam_verifier', 'ct_verifier', 'viewer', None])
def test_everything_closed_below_analyst(client, auth_client, insts, store, role):
    """The same list of roles as in the CT report; anonymous users go to the login page."""
    cl = auth_client(role=role) if role else client
    code = 403 if role else 302
    for path in GETS:
        assert cl.get(f'{BASE}/{path}').status_code == code, path
    with patch.object(report_routes.rk, 'run_job') as run:
        assert cl.post(f'{BASE}/api/report/start', data={'institution_id': 5, 'period': 'year', 'year': '2026',
                                                         'boundary_mode': 'none'}).status_code == code
    run.assert_not_called()


@pytest.mark.parametrize('role', ['manager', 'analyst'])
def test_foreign_institution_is_refused_in_edited_requests(auth_client, insts, store, role):
    cl = auth_client(role=role)
    with patch.object(report_routes.rk, 'run_job') as run:
        assert cl.post(f'{BASE}/api/report/start', data={'institution_id': 6, 'period': 'year', 'year': '2026',
                                                         'boundary_mode': 'none'}).status_code == 403
        for path in ('options', 'locations'):
            assert cl.get(f'{BASE}/api/report/{path}?institution_id=6').status_code == 403
    run.assert_not_called()


def _user(role, seen=(), managed=()):
    ranks = {'admin': {'admin', 'manager', 'analyst'}, 'manager': {'manager', 'analyst'},
             'analyst': {'analyst'}}.get(role, set())
    u = MagicMock(is_authenticated=True)
    u.has_role.side_effect = lambda *r: bool(ranks & set(r))
    u.allowed_institution_ids.side_effect = lambda m: list(seen)
    u.manage_institution_ids.side_effect = lambda m: list(managed)
    return u


def test_hub_card_follows_role_and_institutions():
    assert report_routes.can_open_report(_user('admin'))
    assert report_routes.can_open_report(_user('analyst', seen=[5]))
    assert report_routes.can_open_report(_user('manager', seen=[5]))
    assert not report_routes.can_open_report(_user('analyst'))
    assert not report_routes.can_open_report(_user('pam_verifier', seen=[5]))
    assert not report_routes.can_open_report(MagicMock(is_authenticated=False))


@pytest.mark.parametrize('role', ['admin', 'analyst'])
def test_hub_shows_the_card(app, auth_client, role):
    cl = auth_client(role=role)
    with patch('app.pam.access.has_module_access', return_value=True):
        assert '/uk/pam/report' in cl.get(BASE).get_data(as_text=True)


def _engine_with(rows):
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value.execute.return_value.fetchall.return_value = rows
    return engine


def test_institutions_follow_pam_access():
    rows = [MagicMock(id=i, code=str(i)) for i in (5, 6, 7)]
    with patch.object(report_routes, 'get_pam_engine', return_value=_engine_with(rows)):
        for user, ids in ((_user('admin'), [5, 6, 7]), (_user('analyst', seen=[6]), [6]),
                          (_user('manager', seen=[5, 6], managed=[5]), [5, 6]), (_user('analyst'), [])):
            with patch.object(report_routes, 'current_user', user):
                assert [i.id for i in report_routes._report_institutions()] == ids


@pytest.mark.parametrize('managed, expected', [([5], (49.0, 24.0)), ([], (49.5, 24.5))])
def test_preview_points_are_shifted_for_non_managers(app, insts, managed, expected):
    row = MagicMock(lat=49.0, lon=24.0, lat_public=49.5, lon_public=24.5)
    row.name = 'P1'
    with app.test_request_context('/?institution_id=5'), \
         patch.object(report_routes, 'get_pam_engine', return_value=_engine_with([row])), \
         patch.object(report_routes, 'current_user', _user('analyst', seen=[5], managed=managed)):
        loc = report_routes._report_locations('uk').get_json()['locations'][0]
    assert (loc['lat'], loc['lon']) == expected


def test_species_condition_for_admin_and_others(app):
    with app.test_request_context():
        admin = MagicMock(is_authenticated=True)
        admin.has_role.side_effect = lambda r: r == 'admin'
        with patch.object(report_routes, 'current_user', admin):
            assert report_routes._species_condition() == ('TRUE', {})
        other = MagicMock(is_authenticated=True, roles=[MagicMock()])
        other.roles[0].name = 'manager'
        other.has_role.side_effect = lambda r: r == 'manager'
        with patch.object(report_routes, 'current_user', other):
            cond, params = report_routes._species_condition()
            assert 'required_role' in cond and params == {'user_roles': ['manager']}


def test_job_passes_threshold_and_species_rule(app, auth_client, insts, store):
    seen = {}

    def collect(conn, inst_id, start, end, **kw):
        seen.update(kw, inst_id=inst_id, start=start, end=end)
        return make_report()

    def run(app_, store_, job_id, build):
        build(lambda *a, **k: None)
        store_.update(job_id, status='done', progress=100)
    app.config['REPORT_BASEMAP'] = False
    try:
        with patch.object(report_routes.rk, 'run_job', side_effect=run), \
             patch.object(report_routes.report_pam, 'collect', side_effect=collect), \
             patch.object(report_routes, 'get_pam_engine', return_value=MagicMock()):
            cl = auth_client(role='admin')
            resp = cl.post(f'{BASE}/api/report/start', data={
                'institution_id': 5, 'period': 'dates', 'start_date': '2026-04-01',
                'end_date': '2026-06-30', 'boundary_mode': 'none', 'threshold': '1.7'})
            assert resp.status_code == 202
            job = resp.get_json()['job_id']
            assert cl.get(f'{BASE}/api/report/status/{job}').get_json()['status'] == 'done'
            dl = cl.get(f'{BASE}/api/report/download/{job}')
            assert dl.status_code == 200
            assert 'PAM_report_TST_2026-04-01_2026-06-30_single_period.docx' in dl.headers['Content-Disposition']
    finally:
        app.config.pop('REPORT_BASEMAP', None)
    assert seen['threshold'] == 1.0           # clamped to the slider range
    assert seen['inst_id'] == 5 and seen['species_condition'] == 'TRUE'
    assert seen['start'] == date(2026, 4, 1) and seen['end'] == date(2026, 6, 30)


def test_start_rejects_foreign_institution(auth_client, insts, store):
    resp = auth_client(role='admin').post(f'{BASE}/api/report/start', data={
        'institution_id': 6, 'period': 'year', 'year': '2026', 'boundary_mode': 'none'})
    assert resp.status_code == 403


def test_without_python_docx_page_is_disabled_and_start_refused(auth_client, insts, store):
    cl = auth_client(role='admin')
    with patch.object(report_routes.rk, 'docx_available', return_value=False):
        page = cl.get(f'{BASE}/report')
        assert page.status_code == 200 and b'id="rep-go" disabled' in page.data
        resp = cl.post(f'{BASE}/api/report/start', data={
            'institution_id': 5, 'period': 'year', 'year': '2026', 'boundary_mode': 'none'})
        assert resp.status_code == 503


# ─── Verified-only report (page default) ─────────────────────────────────────

def test_verified_view_keeps_only_confirmed_days():
    raw = make_raw()
    raw.confirmed = {1: {11: {D0}}}
    data = report_pam.verified_view(raw)
    assert data.detections == {1: {11: {D0}}}
    rep = report_pam.summarize(data, META, {})
    assert rep['facts']['n_records'] == 1 and rep['facts']['n_species'] == 1
    assert [r['latin'] for r in rep['species']] == ['Strix aluco']
    # the raw data are not changed by the view
    assert raw.confirmed == {1: {11: {D0}}}


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_write_docx_says_which_data(tmp_path, lang):
    t = report_pam.T[lang]
    tiles = rk.TileFetcher(str(tmp_path), 't', enabled=False)

    def text_of(rep, name):
        out = tmp_path / name
        report_pam.write_docx(rep, str(out), lang=lang, institution_name='Test',
                              start=date(2026, 1, 1), end=date(2026, 12, 31), tiles=tiles)
        doc = Document(str(out))
        return ('\n'.join(p.text for p in doc.paragraphs) + '\n'
                + '\n'.join(c.text for tb in doc.tables for row in tb.rows for c in row.cells))

    auto = text_of(make_report(0.70), 'a.docx')
    assert t['unverified_warn'] in auto and t['mode_auto'] in auto

    raw = make_raw()
    raw.confirmed = {1: {11: {D0}}}
    ver = dict(report_pam.summarize(report_pam.verified_view(raw), META, {}), verified_only=True)
    text = text_of(ver, 'v.docx')
    assert t['unverified_warn'] not in text and t['mode_verified'] in text
    assert t['rules_verified'][0] in text and t['facts'][-1][1] not in text   # no threshold row

    empty = dict(report_pam.summarize(report_pam.verified_view(make_raw()), META, {}),
                 verified_only=True)
    assert t['no_records_verified'] in text_of(empty, 'e.docx')


def test_verified_count_endpoint(auth_client, insts):
    cl = auth_client(role='admin')
    with patch.object(report_routes, 'get_pam_engine', return_value=MagicMock()), \
         patch.object(report_routes.report_pam, 'count_verified', return_value=(3, 2, 9)) as cv:
        r = cl.get(f'{BASE}/api/report/verified-count?institution_id=5&period=year&year=2026')
        assert r.status_code == 200
        assert r.get_json() == {'days': 3, 'species': 2, 'days_any': 9, 'few': True}
        assert cv.call_args.kwargs['min_detections'] == 5      # page default
        cl.get(f'{BASE}/api/report/verified-count?institution_id=5&period=year&year=2026&min_detections=12')
        assert cv.call_args.kwargs['min_detections'] == 12
        assert cv.call_args.args[1:4] == (5, date(2026, 1, 1), date(2026, 12, 31))
        assert cl.get(f'{BASE}/api/report/verified-count?institution_id=6&period=year&year=2026'
                      ).status_code == 403
        assert cl.get(f'{BASE}/api/report/verified-count?institution_id=5&period=year&year=1990'
                      ).status_code == 400


def test_start_verified_only(app, auth_client, insts, store):
    seen = {}

    def collect(conn, inst_id, start, end, **kw):
        seen.update(kw)
        return make_report()

    def run(app_, store_, job_id, build):
        build(lambda *a, **k: None)
        store_.update(job_id, status='done', progress=100)
    form = {'institution_id': 5, 'period': 'year', 'year': '2026', 'boundary_mode': 'none',
            'verified_only': '1'}
    app.config['REPORT_BASEMAP'] = False
    try:
        with patch.object(report_routes.rk, 'run_job', side_effect=run), \
             patch.object(report_routes.report_pam, 'collect', side_effect=collect), \
             patch.object(report_routes, 'get_pam_engine', return_value=MagicMock()):
            cl = auth_client(role='admin')
            with patch.object(report_routes.report_pam, 'count_verified', return_value=(0, 0, 0)):
                r = cl.post(f'{BASE}/api/report/start', data=form)
                assert r.status_code == 409 and r.get_json()['no_verified'] is True
            with patch.object(report_routes.report_pam, 'count_verified', return_value=(0, 0, 3)):
                r = cl.post(f'{BASE}/api/report/start', data=dict(form, min_detections='40'))
                assert r.status_code == 409 and '40' in r.get_json()['error']
            assert not seen
            with patch.object(report_routes.report_pam, 'count_verified', return_value=(4, 1, 4)):
                r = cl.post(f'{BASE}/api/report/start', data=form)
                assert r.status_code == 202
            assert seen['verified_only'] is True
            assert seen['min_detections'] == 5 and seen['exact_coords'] is True
            job = r.get_json()['job_id']
            dl = cl.get(f'{BASE}/api/report/download/{job}')
            assert '_verified_single_period.docx' in dl.headers['Content-Disposition']
    finally:
        app.config.pop('REPORT_BASEMAP', None)


def test_page_has_verified_box_on_by_default(auth_client, insts):
    html = auth_client(role='admin').get(f'{BASE}/report').get_data(as_text=True)
    assert 'id="rep-verified" checked' in html
    assert 'id="rep-threshold-box" hidden' in html
    assert 'name="min_detections" id="rep-min-det" min="1" max="100"' in html


def test_kit_copy_has_chronicle_layout_and_word_numbering(tmp_path):
    """The PAM copy of the kit writes the same Chronicle-style document."""
    rep = make_report()
    out = tmp_path / 'r.docx'
    report_pam.write_docx(rep, str(out), lang='uk', institution_name='T',
                          start=D0, end=D0 + timedelta(days=30),
                          tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    doc = Document(str(out))
    assert doc.styles['Normal'].font.name == 'Times New Roman'
    assert round(doc.sections[0].left_margin.cm, 1) == 3.0
    heads = [p for p in doc.paragraphs if p.style.name.startswith('Heading')]
    assert heads and not any(p.text[:1].isdigit() for p in heads)
    assert doc.styles['Heading 1'].element.pPr.numPr is not None
    xml = doc.element.body.xml
    assert 'SEQ Таблиця' in xml and 'SEQ Рисунок' in xml
    assert [r['latin'] for r in sorted(
        [{'latin': 'B', 'class': 'Aves', 'order': 'Passeriformes'},
         {'latin': 'A', 'class': 'Aves', 'order': 'Strigiformes'}], key=rk.systematic_key)] == ['A', 'B']


def test_order_sequence_places_bustards_gannets_and_parrots():
    """These orders must not fall behind the passerines at the end of the birds."""
    seq = rk.ORDER_SEQUENCE
    assert len(seq) == len(set(seq))
    assert seq.index('Pelecaniformes') < seq.index('Suliformes') < seq.index('Ciconiiformes')
    assert seq.index('Gruiformes') < seq.index('Otidiformes') < seq.index('Charadriiformes')
    assert seq.index('Columbiformes') < seq.index('Psittaciformes') < seq.index('Passeriformes')


# ─── Minimum detections, Red Data Book first, shifted points (2026-12-31) ─────

@pytest.mark.parametrize('value, expected', [
    (None, 5), ('', 5), ('abc', 5), ('0', 1), ('-3', 1), ('1', 1), ('37', 37), ('100', 100), ('101', 100)])
def test_clamp_min_detections(value, expected):
    assert report_pam.clamp_min_detections(value) == expected


def test_minimum_drops_rare_species_red_book_included():
    data = ga.apply_threshold(make_raw(), 0.70)
    counts = {10: 40, 11: 4, 12: 5}
    kept, n_out = report_pam.drop_rare(data, counts, 5)
    rep = report_pam.summarize(kept, META, {}, counts)
    assert n_out == 1 and {r['id'] for r in rep['species']} == {10, 12}
    assert rep['facts']['n_species'] == 2 and rep['facts']['n_redbook'] == 0
    assert sum(r['records'] for r in rep['locations']) == rep['facts']['n_records']
    assert next(r for r in rep['species'] if r['id'] == 10)['detections'] == 40
    # effort does not depend on the species kept
    assert rep['facts']['recorder_days'] == 65
    assert report_pam.drop_rare(data, {}, 1) == (data, 0)


def test_red_book_species_come_first_in_charts():
    sp = [{'id': i, 'redbook': 'rare' if i in (7, 8) else None} for i in range(9)]
    assert [r['id'] for r in report_pam.redbook_first(sp, 6)] == [7, 8, 0, 1, 2, 3]
    many = [{'id': i, 'redbook': 'rare'} for i in range(8)]
    assert len(report_pam.redbook_first(many, 6)) == 8       # none is cut off


def test_docx_red_book_section_first_and_minimum_named(tmp_path):
    rep = make_report(0.70)
    rep['facts'].update(min_detections=7, n_below_min=3)
    rep['exact_coords'] = False
    out = tmp_path / 'r.docx'
    report_pam.write_docx(rep, str(out), lang='uk', institution_name='T', start=D0,
                          end=D0 + timedelta(days=30),
                          tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    paras = [p.text for p in Document(str(out)).paragraphs]
    t = report_pam.T['uk']
    assert paras.index(t['h_redbook']) < paras.index(t['h_species']) < paras.index(t['h_distribution'])
    assert t['rule_min'].format(n=7) in paras and t['rule_blur'].format(m=100) in paras
    maps = [p for p in paras if 'детекційні доби по локаціях' in p]
    assert 'Strix aluco' in maps[0]


def test_blurred_view_shows_only_shifted_points():
    raw = make_raw()
    for info in raw.locations.values():
        info.update(lat_pub=info['lat'] + 0.5, lon_pub=info['lon'] + 0.5)
    first = next(iter(raw.locations))
    out = report_pam.blurred(raw)
    assert out.locations[first]['lat'] == raw.locations[first]['lat'] + 0.5
    raw.locations[first]['lat_pub'] = None                   # no shifted point: rounded, never exact
    assert report_pam.blurred(raw).locations[first]['lat'] == round(raw.locations[first]['lat'], 2)
