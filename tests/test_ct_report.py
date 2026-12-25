"""Tests for the downloadable camera-trap report (Beta).

* report_kit.py: KML parsing, boundary matching and refs, map extent, jobs;
* report_ct.py: the pure summary and the DOCX writer (no network: tiles off);
* report_routes.py: admin-only access, validation, job lifecycle, ownership.

The database layer (PostgreSQL-only SQL in gap_analysis.fetch_gap_data) is not
exercised here; it is checked on the real data with scripts/preview_ct_report.py.

Run:
    venv/Scripts/python -m pytest tests/test_ct_report.py -v
"""
import io
import zipfile
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from docx import Document
from shapely.geometry import Polygon, box

from app.camera_traps import report_ct, report_kit as rk, report_routes
from tests.test_ct_gap_analysis import make_data

KML = b"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Park</name>
<MultiGeometry>
<Polygon><outerBoundaryIs><LinearRing><coordinates>
23.6,49.9,0 23.8,49.9,0 23.8,50.0,0 23.6,50.0,0 23.6,49.9,0
</coordinates></LinearRing></outerBoundaryIs>
<innerBoundaryIs><LinearRing><coordinates>
23.65,49.92 23.7,49.92 23.7,49.95 23.65,49.95 23.65,49.92
</coordinates></LinearRing></innerBoundaryIs></Polygon>
<Polygon><outerBoundaryIs><LinearRing><coordinates>
24.0,49.9 24.1,49.9 24.1,50.0 24.0,49.9
</coordinates></LinearRing></outerBoundaryIs></Polygon>
</MultiGeometry></Placemark></Document></kml>"""


# ─── KML ──────────────────────────────────────────────────────────────────────

def test_parse_kml_union_with_hole():
    geom = rk.parse_kml(KML)
    assert geom.geom_type == 'MultiPolygon'
    assert geom.bounds == pytest.approx((23.6, 49.9, 24.1, 50.0))
    # the hole is kept: its centre is outside the territory
    from shapely.geometry import Point
    assert not geom.contains(Point(23.67, 49.93))
    assert geom.contains(Point(23.75, 49.97))


def test_parse_kmz():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('doc.kml', KML)
    assert not rk.parse_kml(buf.getvalue()).is_empty


@pytest.mark.parametrize('data', [
    b'',
    b'<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><Point><coordinates>23,49</coordinates></Point></Placemark></kml>',
    b'not xml at all',
    b'<?xml version="1.0"?><!DOCTYPE kml [<!ENTITY a "aaaa">]><kml>&a;</kml>',
    b'PKbroken',
])
def test_parse_kml_rejects_unusable_files(data):
    with pytest.raises(rk.BoundaryFileError):
        rk.parse_kml(data)


def test_parse_kml_rejects_projected_coordinates():
    bad = KML.replace(b'23.6,49.9,0 23.8,49.9,0', b'500000,5500000,0 500100,5500000,0')
    with pytest.raises(rk.BoundaryFileError):
        rk.parse_kml(bad)


# ─── Boundary choice ──────────────────────────────────────────────────────────

GROUPS = [{'label': 'Карпати', 'items': [
    {'ref': 'partner:carpathiansua:8', 'name': "НПП ''Синьогора''", 'name_en': 'Syniogora NNP'},
    {'ref': 'partner:carpathiansua:5', 'name': 'ПЗ "Горгани"', 'name_en': 'Gorgany SNR'},
]}, {'label': 'Полісся', 'items': [
    {'ref': 'partner:polissiaua:2', 'name': 'Черемський ПЗ', 'name_en': 'Cheremskyi SNR'},
]}]


def test_suggest_boundary_tolerates_spelling_and_designation():
    # institutions spell it "Syniohora NNP", the partner layer "Syniogora NNP"
    assert rk.suggest_boundary(GROUPS, ['Syniohora NNP']) == 'partner:carpathiansua:8'
    # "NR" in biomon, "SNR" in the layer
    assert rk.suggest_boundary(GROUPS, ['Cheremskyi NR']) == 'partner:polissiaua:2'
    assert rk.suggest_boundary(GROUPS, ['Gorgany SNR']) == 'partner:carpathiansua:5'
    # a short form of the name: "Yavoriv NNP" in biomon, "Yavorivskyi NNP" in geodata
    extra = GROUPS + [{'label': 'R', 'items': [
        {'ref': 'extra:roztochya_ynnp', 'name': 'Яворівський НПП', 'name_en': 'Yavorivskyi NNP'}]}]
    assert rk.suggest_boundary(extra, ['Yavoriv NNP']) == 'extra:roztochya_ynnp'


def test_suggest_boundary_designation_breaks_ties():
    groups = [{'label': 'K', 'items': [
        {'ref': 'partner:carpathiansua:13', 'name': 'Карпатський БЗ', 'name_en': 'Carpathian BR'},
        {'ref': 'partner:carpathiansua:4', 'name': 'Карпатський НПП', 'name_en': 'Carpathian NNP'}]}]
    assert rk.suggest_boundary(groups, ['Carpathian NNP']) == 'partner:carpathiansua:4'
    assert rk.suggest_boundary(groups, ['Carpathian BR']) == 'partner:carpathiansua:13'


def test_suggest_boundary_none_for_projects():
    assert rk.suggest_boundary(GROUPS, ['Vynnyky project', 'VYNLIS']) is None
    assert rk.suggest_boundary(GROUPS, [None, '']) is None


@pytest.mark.parametrize('ref, expected', [
    ('partner:carpathiansua:4', ('carpathiansua', 'pa_partners', 4)),
    ('extra:roztochya_rsnr', ('roztochya', 'boundary_rsnr', None)),
    ('dzk:123', (rk.DZK_SCHEMA, rk.DZK_TABLE, 123)),
    ('partner:public; DROP TABLE x:1', None),
    ('partner:carpathiansua:1 OR 1=1', None),
    ('dzk:abc', None),
    ('', None),
])
def test_boundary_refs_are_whitelisted(ref, expected):
    assert rk._parse_ref(ref) == expected


def test_geodata_unavailable_without_uri():
    app = MagicMock()
    app.config = {'GEODATA_DATABASE_URI': ''}
    rk._geo_check.update(at=0.0, ok=True)
    try:
        assert rk.geodata_available(app) is False
        assert rk.list_boundaries(app) == []
        assert rk.search_dzk(app, 'Шацький') == []
        assert rk.load_boundary(app, 'dzk:1') == (None, None)
    finally:
        rk._geo_check.update(at=0.0, ok=False)


# ─── Map extent ───────────────────────────────────────────────────────────────

def test_extent_is_centred_on_boundary_and_ignores_far_points():
    boundary = box(23.6, 49.9, 23.8, 50.0)
    far = [(30.0, 46.0)]
    ext = rk.map_extent(boundary, far, aspect=1.3)
    bx0, by0, bx1, by1 = rk.geom_to_mercator(boundary).bounds
    assert ext[0] < bx0 and ext[1] > bx1 and ext[2] < by0 and ext[3] > by1
    assert (ext[0] + ext[1]) / 2 == pytest.approx((bx0 + bx1) / 2)
    assert (ext[2] + ext[3]) / 2 == pytest.approx((by0 + by1) / 2)
    assert (ext[1] - ext[0]) / (ext[3] - ext[2]) == pytest.approx(1.3)
    x_far, _ = rk.to_mercator(30.0, 46.0)
    assert x_far > ext[1]


def test_extent_without_boundary_covers_points():
    pts = [(23.6, 49.9), (24.0, 50.1)]
    ext = rk.map_extent(None, pts)
    for lon, lat in pts:
        x, y = rk.to_mercator(lon, lat)
        assert ext[0] < x < ext[1] and ext[2] < y < ext[3]


def test_clean_polygons_repairs_and_drops_non_areas():
    from shapely.geometry import GeometryCollection, LineString, Point
    bowtie = Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
    fixed = rk.clean_polygons(bowtie)
    assert fixed.is_valid and fixed.area == pytest.approx(0.5)
    mixed = GeometryCollection([box(0, 0, 1, 1), LineString([(0, 0), (2, 2)]), Point(5, 5)])
    assert rk.clean_polygons(mixed).equals(box(0, 0, 1, 1))
    assert rk.clean_polygons(LineString([(0, 0), (1, 1)])) is None
    assert rk.clean_polygons(None) is None


def test_points_inside():
    boundary = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
    assert rk.points_inside(boundary, [(0.5, 0.5), (2, 2), (1, 1)]) == 2
    assert rk.points_inside(None, [(0.5, 0.5)]) is None


def test_tile_fetcher_offline_gives_no_mosaic(tmp_path):
    tiles = rk.TileFetcher(str(tmp_path), 'test', enabled=False)
    img, ext = tiles.mosaic(rk.map_extent(box(23.6, 49.9, 23.8, 50.0)))
    assert img is None and ext is None


def test_safe_filename():
    assert rk.safe_filename('ПЗ "Розточчя" / RSNR') == 'RSNR'
    assert rk.safe_filename('') == 'report'


# ─── Jobs ─────────────────────────────────────────────────────────────────────

def test_job_store_roundtrip(tmp_path):
    store = rk.JobStore(str(tmp_path))
    job = store.create(7, meta={'institution_id': 1})
    assert store.read(job)['status'] == 'queued' and store.read(job)['user_id'] == 7
    store.update(job, status='running', progress=40)
    assert store.read(job)['progress'] == 40
    assert store.read('../../etc/passwd') is None
    assert store.read('0' * 31) is None


def test_run_job_marks_done_and_failed(tmp_path):
    import flask
    app = flask.Flask('t')
    store = rk.JobStore(str(tmp_path))
    ok = store.create(1)
    rk.run_job(app, store, ok, lambda progress: progress(50)).join(10)
    assert store.read(ok)['status'] == 'done'
    bad = store.create(1)

    def boom(progress):
        raise RuntimeError('no data')
    rk.run_job(app, store, bad, boom).join(10)
    state = store.read(bad)
    assert state['status'] == 'failed' and 'no data' in state['message']


# ─── Summary and DOCX ─────────────────────────────────────────────────────────

META = {10: {'category': 'mammals', 'redbook': None, 'class': 'Mammalia', 'order': 'Artiodactyla',
             'family': 'Cervidae'},
        11: {'category': 'mammals', 'redbook': 'vulnerable', 'class': 'Mammalia', 'order': 'Carnivora',
             'family': 'Felidae'},
        12: {'category': 'mammals', 'redbook': None, 'class': 'Mammalia', 'order': 'Carnivora',
             'family': 'Canidae'}}


def make_report():
    diel = {10: [0] * 6 + [3, 4] + [0] * 16}
    return report_ct.summarize(make_data(), META, diel, n_verified=40, n_pending=10)


def test_summary_counts_records_and_effort():
    rep = make_report()
    f = rep['facts']
    assert f['camera_days'] == 65            # 30 + 30 + 5
    assert f['n_records'] == 7               # species-location-days
    assert f['n_species'] == 3 and f['n_redbook'] == 1
    assert f['n_locations'] == 3             # L4 has neither effort nor records
    roe = rep['species'][0]
    assert roe['latin'] == 'Capreolus capreolus' and roe['records'] == 4
    assert roe['n_locations'] == 3
    assert roe['rate'] == pytest.approx(100 * 4 / 65)
    assert roe['locations'] == {1: 2, 2: 1, 3: 1}
    assert sum(roe['by_month'].values()) == 4
    lynx = next(r for r in rep['species'] if r['latin'] == 'Lynx lynx')
    assert lynx['redbook'] == 'vulnerable'


def test_month_keys_span_years():
    assert report_ct.month_keys(date(2025, 11, 5), date(2026, 2, 1)) == [
        (2025, 11), (2025, 12), (2026, 1), (2026, 2)]


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_write_docx(tmp_path, lang):
    rep = make_report()
    lons = [r['lon'] for r in rep['locations']]
    lats = [r['lat'] for r in rep['locations']]
    boundary = box(min(lons) - 0.01, min(lats) - 0.01, max(lons) + 0.01, max(lats) + 0.01)
    out = tmp_path / 'r.docx'
    seen = []
    report_ct.write_docx(rep, str(out), lang=lang, institution_name='Test',
                         start=date(2026, 1, 1), end=date(2026, 12, 31), boundary=boundary,
                         boundary_name='Park', tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False),
                         progress=lambda p, *a: seen.append(p))
    doc = Document(str(out))
    text = '\n'.join(p.text for p in doc.paragraphs)
    t = report_ct.T[lang]
    for key in ('h_summary', 'h_effort', 'h_species', 'h_redbook', 'h_maps', 'h_season', 'h_diel'):
        assert t[key] in text
    assert 'Lynx lynx' in '\n'.join(c.text for tb in doc.tables for row in tb.rows for c in row.cells)
    assert len(doc.inline_shapes) >= 5      # effort map, month chart, top chart, maps...
    assert seen and max(seen) >= 95


def test_write_docx_empty_period(tmp_path):
    from app.camera_traps import gap_analysis as ga
    rep = report_ct.summarize(ga.GapData(), {}, {}, 0, 0)
    out = tmp_path / 'e.docx'
    report_ct.write_docx(rep, str(out), lang='uk', institution_name='X', start=date(2026, 1, 1),
                         end=date(2026, 3, 31), tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    text = '\n'.join(p.text for p in Document(str(out)).paragraphs)
    assert report_ct.T['uk']['no_records'] in text
    assert report_ct.T['uk']['no_boundary'] in text


# ─── Chronicle-style layout and Word numbering ────────────────────────────────

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def _seq_numbers(doc, name):
    """Current results of the SEQ fields called ``name``, in document order."""
    body = doc.element.body
    out = []
    for p in body.iter(f'{W}p'):
        runs = list(p.iter(f'{W}r'))
        for i, r in enumerate(runs):
            instr = r.find(f'{W}instrText')
            if instr is not None and instr.text.split()[:2] == ['SEQ', name]:
                # result is the first text run after the 'separate' char
                for nxt in runs[i + 1:]:
                    t = nxt.find(f'{W}t')
                    if t is not None:
                        out.append(t.text)
                        break
    return out


def _write(tmp_path, lang='uk'):
    rep = make_report()
    out = tmp_path / f'{lang}.docx'
    report_ct.write_docx(rep, str(out), lang=lang, institution_name='Test',
                         start=date(2026, 1, 1), end=date(2026, 12, 31),
                         tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    return Document(str(out))


def test_docx_page_and_fonts_follow_chronicle(tmp_path):
    doc = _write(tmp_path)
    sec = doc.sections[0]
    assert [round(x.cm, 1) for x in (sec.left_margin, sec.right_margin, sec.top_margin,
                                     sec.bottom_margin)] == [3.0, 1.0, 2.0, 2.0]
    normal = doc.styles['Normal']
    assert normal.font.name == 'Times New Roman' and normal.font.size.pt == 14
    assert normal.paragraph_format.line_spacing == 1.5
    assert round(normal.paragraph_format.first_line_indent.cm, 2) == 1.25


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_headings_numbered_by_word_not_text(tmp_path, lang):
    doc = _write(tmp_path, lang)
    heads = [p for p in doc.paragraphs if p.style.name.startswith('Heading')]
    assert heads and not any(p.text[:1].isdigit() for p in heads)
    for level in (1, 2):
        ppr = doc.styles[f'Heading {level}'].element.pPr
        assert ppr.numPr is not None and ppr.numPr.ilvl.val == level - 1


@pytest.mark.parametrize('lang,tab,fig', [('uk', 'Таблиця', 'Рисунок'), ('en', 'Table', 'Figure')])
def test_table_and_figure_numbers_are_seq_fields(tmp_path, lang, tab, fig):
    doc = _write(tmp_path, lang)
    tables = _seq_numbers(doc, tab)
    figures = _seq_numbers(doc, fig)
    assert tables == [str(i) for i in range(1, len(doc.tables) + 1)]
    assert figures == [str(i) for i in range(1, len(doc.inline_shapes) + 1)]
    text = '\n'.join(p.text for p in doc.paragraphs)
    assert f'{report_ct.T[lang]["table_word"]} 1' in text


def test_species_table_systematic_with_italic_latin_and_red_book_in_red(tmp_path):
    doc = _write(tmp_path)
    table = next(tb for tb in doc.tables if len(tb.columns) > 2 and tb.rows[0].cells[2].text == 'Латинська назва')
    latin = [r.cells[2].text for r in table.rows[1:] if r.cells[2].text]
    # by records the roe deer comes first; systematically Carnivora precede Artiodactyla
    assert latin == ['Vulpes vulpes', 'Lynx lynx', 'Capreolus capreolus']
    for row in table.rows[1:]:
        cell = row.cells[2]
        if cell.text:
            assert all(r.italic for r in cell.paragraphs[0].runs if r.text.strip())
        if cell.text == 'Lynx lynx':
            assert cell.paragraphs[0].runs[0].font.color.rgb is not None


def test_systematic_key_orders_classes_orders_then_alphabet():
    rows = [
        {'latin': 'Turdus merula', 'class': 'Aves', 'order': 'Passeriformes', 'family': 'Turdidae'},
        {'latin': 'Strix aluco', 'class': 'Aves', 'order': 'Strigiformes', 'family': 'Strigidae'},
        {'latin': 'Sus scrofa', 'class': 'Mammalia', 'order': 'Artiodactyla', 'family': 'Suidae'},
        {'latin': 'Vulpes vulpes', 'class': 'Mammalia', 'order': 'Carnivora', 'family': 'Canidae'},
        {'latin': 'Alces alces', 'class': 'Mammalia', 'order': 'Artiodactyla', 'family': 'Cervidae'},
        {'latin': 'Myotis sp.', 'class': 'Mammalia', 'order': 'Chiroptera', 'family': None},
        {'latin': 'Zzz unknown', 'class': None, 'order': None, 'family': None},
        {'latin': 'Rana temporaria', 'class': 'Amphibia', 'order': 'Anura', 'family': 'Ranidae'},
    ]
    got = [r['latin'] for r in sorted(rows, key=rk.systematic_key)]
    assert got == ['Myotis sp.', 'Vulpes vulpes', 'Alces alces', 'Sus scrofa',
                   'Strix aluco', 'Turdus merula', 'Rana temporaria', 'Zzz unknown']


def test_italic_and_red_names_inside_prose():
    w = rk.DocxWriter()
    w.set_names(latin=['Lynx lynx'], red=['Lynx lynx', 'рись'])
    p = w.para('Рись: рись (Lynx lynx) і ще раз Lynx lynxx.')
    runs = [(r.text, bool(r.italic), r.font.color.rgb is not None) for r in p.runs]
    assert ('Lynx lynx', True, True) in runs
    assert ('рись', False, True) in runs
    assert not any(t.startswith('Lynx lynxx') and it for t, it, _ in runs)


# ─── Routes ───────────────────────────────────────────────────────────────────

BASE = '/uk/camera-traps'


@pytest.fixture
def institution(db_session):
    from app.models import Institution
    inst = Institution(name_uk='Тестовий парк', name_en='Test park', code='TP')
    db_session.add(inst)
    db_session.commit()
    return inst


@pytest.fixture
def no_geodata():
    with patch.object(report_routes.rk, 'geodata_available', return_value=False):
        yield


@pytest.fixture
def store(tmp_path):
    s = rk.JobStore(str(tmp_path / 'jobs'))
    with patch.object(report_routes, '_store', return_value=s):
        yield s


@pytest.fixture
def sync_jobs(app):
    """Run the job inline, with tiles off and the database replaced by make_report()."""
    def run(app_, store, job_id, build):
        build(lambda *a, **k: None)
        store.update(job_id, status='done', progress=100)
    app.config['REPORT_BASEMAP'] = False
    with patch.object(report_routes.rk, 'run_job', side_effect=run), \
         patch.object(report_routes.report_ct, 'collect', return_value=make_report()), \
         patch.object(report_routes, 'get_ct_engine', return_value=MagicMock()):
        yield
    app.config.pop('REPORT_BASEMAP', None)


def test_page_admin_only(auth_client, institution, no_geodata):
    assert report_routes.REPORT_MIN_ROLE == 'admin'
    resp = auth_client(role='admin').get(f'{BASE}/report')
    assert resp.status_code == 200
    assert b'rep-form' in resp.data
    # without geodata the list is gone, the KML upload is the default
    assert b'id="rep-ref"' not in resp.data


def test_page_closed_to_manager(auth_client, institution):
    resp = auth_client(role='manager', manages=True).get(f'{BASE}/report')
    assert resp.status_code == 302


def test_page_needs_login(client):
    resp = client.get(f'{BASE}/report')
    assert resp.status_code == 302 and 'login' in resp.headers['Location']


def test_manager_sees_only_managed_institutions(auth_client, institution, monkeypatch, no_geodata):
    """Once the role is lowered, a manager is offered only what they manage."""
    monkeypatch.setattr(report_routes, 'REPORT_MIN_ROLE', 'manager')
    resp = auth_client(role='manager', manages=True, username='mgr').get(f'{BASE}/report')
    assert resp.status_code == 200
    assert 'Установа mgr'.encode() in resp.data
    assert 'Тестовий парк'.encode() not in resp.data


def _start(cl, inst_id, **extra):
    data = {'institution_id': inst_id, 'period': 'year', 'year': '2026', 'boundary_mode': 'none'}
    data.update(extra)
    return cl.post(f'{BASE}/api/report/start', data=data, content_type='multipart/form-data')


def test_start_validates(auth_client, institution, store, no_geodata):
    cl = auth_client(role='admin')
    assert _start(cl, 99999).status_code == 403
    assert _start(cl, institution.id, year='1999').status_code == 400
    assert _start(cl, institution.id, period='dates', start_date='2026-05-01',
                  end_date='2026-01-01').status_code == 400
    assert _start(cl, institution.id, boundary_mode='layer',
                  boundary_ref='partner:x:1').status_code == 400
    resp = _start(cl, institution.id, boundary_mode='kml',
                  kml=(io.BytesIO(b'<kml/>'), 'empty.kml'))
    assert resp.status_code == 400


def test_full_job_with_kml(auth_client, institution, store, sync_jobs, no_geodata):
    cl = auth_client(role='admin')
    resp = _start(cl, institution.id, boundary_mode='kml', kml=(io.BytesIO(KML), 'park.kml'))
    assert resp.status_code == 202
    job = resp.get_json()['job_id']
    status = cl.get(f'{BASE}/api/report/status/{job}').get_json()
    assert status['status'] == 'done'
    dl = cl.get(f'{BASE}/api/report/download/{job}')
    assert dl.status_code == 200
    assert 'CT_report_TP_2026-01-01_2026-12-31.docx' in dl.headers['Content-Disposition']
    doc = Document(io.BytesIO(dl.data))
    assert any('park' in p.text for p in doc.paragraphs)


def test_job_belongs_to_its_user(auth_client, institution, store, sync_jobs, no_geodata):
    cl = auth_client(role='admin')
    job = _start(cl, institution.id).get_json()['job_id']
    state = store.read(job)
    state['user_id'] = -1
    store.write(job, state)
    assert cl.get(f'{BASE}/api/report/status/{job}').status_code == 404
    assert cl.get(f'{BASE}/api/report/download/{job}').status_code == 404


def test_kml_preview(auth_client, institution):
    cl = auth_client(role='admin')
    ok = cl.post(f'{BASE}/api/report/kml-preview', data={'kml': (io.BytesIO(KML), 'p.kml')},
                 content_type='multipart/form-data')
    assert ok.status_code == 200 and ok.get_json()['geometry']['type'] == 'MultiPolygon'
    bad = cl.post(f'{BASE}/api/report/kml-preview', data={'kml': (io.BytesIO(b'x'), 'p.kml')},
                  content_type='multipart/form-data')
    assert bad.status_code == 400


def test_without_python_docx_page_is_disabled_and_start_refused(auth_client, institution, store,
                                                                no_geodata):
    """A host without python-docx keeps the page but cannot start a report (graceful)."""
    cl = auth_client(role='admin')
    with patch.object(report_routes.rk, 'docx_available', return_value=False):
        page = cl.get(f'{BASE}/report')
        assert page.status_code == 200
        assert b'id="rep-go" disabled' in page.data
        assert _start(cl, institution.id).status_code == 503
    assert b'id="rep-go" disabled' not in cl.get(f'{BASE}/report').data


def test_rate_uses_decimal_comma_in_ukrainian():
    assert report_ct._fmt_rate(0.0712, 'uk') == '0,07'
    assert report_ct._fmt_rate(20.24, 'uk') == '20,2'
    assert report_ct._fmt_rate(0.0712, 'en') == '0.07'
    assert report_ct._fmt_rate(None, 'uk') == ''


def test_order_sequence_places_bustards_gannets_and_parrots():
    """These orders must not fall behind the passerines at the end of the birds."""
    seq = rk.ORDER_SEQUENCE
    assert len(seq) == len(set(seq))
    assert seq.index('Pelecaniformes') < seq.index('Suliformes') < seq.index('Ciconiiformes')
    assert seq.index('Gruiformes') < seq.index('Otidiformes') < seq.index('Charadriiformes')
    assert seq.index('Columbiformes') < seq.index('Psittaciformes') < seq.index('Passeriformes')
