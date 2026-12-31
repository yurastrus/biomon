"""Tests for the downloadable camera-trap report (Beta).

* report_kit.py: KML parsing, boundary matching and refs, map extent, jobs;
* report_ct.py: the pure summary and the DOCX writer (no network: tiles off);
* report_compare.py: distances, year windows, matched points, intervals;
* report_extra.py, report_todo.py: groups, lost days, species not found, the "to do" file;
* report_routes.py: access from analyst up, own institutions only, validation, job lifecycle, ownership.

The database layer (PostgreSQL-only SQL in gap_analysis.fetch_gap_data) is not
exercised here; it is checked on the real data with scripts/preview_ct_report.py.

Run:
    venv/Scripts/python -m pytest tests/test_ct_report.py -v
"""
import io
import zipfile
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from docx import Document
from shapely.geometry import Polygon, box

from app.camera_traps import gap_analysis as ga, report_compare as rc
from app.camera_traps import report_ct, report_extra as rx, report_kit as rk, report_routes, report_todo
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
    for key in ('h_summary', 'h_effort', 'h_species', 'h_redbook', 'h_maps', 'h_activity', 'h_presence', 'h_main'):
        assert t[key] in text
    assert 'Lynx lynx' in '\n'.join(c.text for tb in doc.tables for row in tb.rows for c in row.cells)
    assert len(doc.inline_shapes) >= 5      # effort map, month chart, top chart, maps...
    assert seen and max(seen) >= 95


def test_write_docx_empty_period(tmp_path):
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
    table = next(tb for tb in doc.tables if len(tb.columns) == 9 and tb.rows[0].cells[1].text == 'Латинська назва')
    latin = [r.cells[1].text for r in table.rows[1:] if r.cells[1].text]
    # by records the roe deer comes first; systematically Carnivora precede Artiodactyla
    assert latin == ['Vulpes vulpes', 'Lynx lynx', 'Capreolus capreolus']
    for row in table.rows[1:]:
        cell = row.cells[1]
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


# ─── Mergeable layout ─────────────────────────────────────────────────────────

def test_one_heading_1_and_title_on_its_own_page(tmp_path):
    doc = _write(tmp_path)
    levels = [p.style.name for p in doc.paragraphs if p.style.name.startswith('Heading')]
    assert levels[0] == 'Heading 1' and levels.count('Heading 1') == 1
    first = next(i for i, p in enumerate(doc.paragraphs) if p.style.name == 'Heading 1')
    assert 'w:type="page"' in doc.paragraphs[first - 1]._p.xml
    assert report_ct.T['uk']['title'] == doc.paragraphs[0].text


def test_references_are_fields_to_existing_prefixed_bookmarks(tmp_path):
    doc = _write(tmp_path)
    xml = doc.element.xml
    import re
    names = re.findall(r'<w:bookmarkStart [^>]*w:name="([^"]+)"', xml)
    refs = re.findall(r'> REF (\w+) \\h <', xml)
    assert refs and set(refs) <= set(names)
    assert len(names) == len(set(names)) and all(n.startswith('ct_') for n in names)
    text = '\n'.join(p.text for p in doc.paragraphs)
    assert '?' not in text and '[[' not in text


def test_reference_shows_the_number_of_a_later_table_and_unknown_key_fails(tmp_path):
    w = rk.DocxWriter()
    p = w.para('див. табл. [[b]]')
    w.table('A', ['x'], [('1',)], key='a')
    w.table('B', ['x'], [('1',)], key='b')
    w.save(str(tmp_path / 'x.docx'))
    assert p.text == 'див. табл. 2'
    w.para('[[nope]]')
    with pytest.raises(ValueError, match='nope'):
        w.save(str(tmp_path / 'y.docx'))
    with pytest.raises(ValueError, match='duplicate'):
        w.table('C', ['x'], [('1',)], key='a')


def test_header_row_repeats_and_rows_stay_whole():
    w = rk.DocxWriter()
    w.table('A', ['x', 'y'], [('1', '2'), ('3', '4')])
    rows = w.doc.tables[0].rows
    assert ['w:tblHeader' in r._tr.xml for r in rows] == [True, False, False]
    assert all('w:cantSplit' in r._tr.xml for r in rows)


def test_species_and_redbook_tables_share_the_leading_columns(tmp_path):
    doc = _write(tmp_path)
    lead = report_ct.T['uk']['lead_cols']
    heads = [[c.text for c in tb.rows[0].cells] for tb in doc.tables]
    assert sum(h[:7] == lead for h in heads) == 2
    assert lead[:5] == ['Вид', 'Латинська назва', 'ЧКУ', 'Локацій', 'Частка локацій, %']


# ─── Distances ────────────────────────────────────────────────────────────────

LAT_KM = 1 / 111.195          # degrees of latitude in a kilometre on the sphere


def _line(*km):
    return [(50.0 + k * LAT_KM, 24.0) for k in km]


def test_distance_stats_nearest_neighbour_and_span():
    d = rc.distance_stats(_line(0, 1, 4))
    assert (d['min'], d['max'], d['span']) == pytest.approx((1, 3, 4), abs=0.01)
    assert d['mean'] == pytest.approx((1 + 1 + 3) / 3, abs=0.01)
    assert rc.distance_stats(_line(5)) is None and rc.distance_stats([]) is None


def test_one_location_is_undefined_in_the_document(tmp_path):
    rep = make_report()
    lynx = next(r for r in rep['species'] if r['latin'] == 'Lynx lynx')
    assert lynx['n_locations'] == 1 and lynx['distances'] is None
    doc = _write(tmp_path)
    row = next(r for tb in doc.tables for r in tb.rows if len(r.cells) == 9 and r.cells[1].text == 'Lynx lynx')
    assert row.cells[5].text == 'не визначається' and row.cells[4].text == '33'


def test_imprecise_points_are_left_out_of_distances():
    data = make_data()
    before = rc.location_distances(data, [1, 2, 3])
    data.locations[3]['precise'] = False
    after = rc.location_distances(data, [1, 2, 3])
    assert before['n'] == 3 and after['n'] == 2 and after['span'] < before['span']


def test_distances_and_coordinates_follow_the_shifted_points():
    data = make_data()
    for lid, info in data.locations.items():
        info.update(lat_pub=50.0 + lid * 0.1, lon_pub=24.0)
    rep = report_ct.summarize(data, META, {}, 1, 0, exact=False)
    assert [r['lat'] for r in rep['locations']] == pytest.approx([50.1, 50.2, 50.3])
    assert rep['network']['span'] == pytest.approx(0.2 * 111.195, rel=1e-3)
    assert report_ct.summarize(data, META, {}, 1, 0)['network']['span'] != pytest.approx(rep['network']['span'])


# ─── Year windows ─────────────────────────────────────────────────────────────

LATER = date(2030, 1, 1)


def _spans(windows):
    return [(w.kind, w.start, w.end, w.label) for w in windows]


def test_calendar_year_splits_into_whole_winter_and_summer():
    assert _spans(rc.base_windows(date(2025, 1, 1), date(2025, 12, 31), LATER)) == [
        ('cold', date(2024, 11, 1), date(2025, 4, 30), '2024/25'),
        ('warm', date(2025, 5, 1), date(2025, 10, 31), '2025')]


def test_period_inside_one_season_is_kept_as_given():
    assert _spans(rc.base_windows(date(2025, 12, 1), date(2026, 2, 28), LATER)) == [
        ('cold', date(2025, 12, 1), date(2026, 2, 28), '2025/26')]
    assert _spans(rc.base_windows(date(2025, 6, 1), date(2025, 9, 15), LATER)) == [
        ('warm', date(2025, 6, 1), date(2025, 9, 15), '2025')]


def test_short_tail_of_the_other_season_is_dropped():
    got = rc.base_windows(date(2025, 5, 15), date(2025, 11, 10), LATER)
    assert _spans(got) == [('warm', date(2025, 5, 15), date(2025, 10, 31), '2025')]


def test_running_season_is_cut_at_today_in_every_year():
    warm = rc.base_windows(date(2026, 1, 1), date(2026, 12, 31), date(2026, 7, 10))[-1]
    assert warm.end == date(2026, 7, 10)
    assert rc.past_window(warm, 1).end == date(2025, 7, 10)


def test_past_window_crosses_new_year_and_leap_february():
    w = rc.Window('cold', date(2025, 12, 1), date(2026, 2, 28))
    past = rc.past_window(w, 2)
    assert (past.start, past.end, past.label) == (date(2023, 12, 1), date(2024, 2, 29), '2023/24')
    leap = rc.past_window(rc.Window('cold', date(2023, 12, 1), date(2024, 2, 29)), 1)
    assert leap.end == date(2023, 2, 28)


def test_windows_keep_a_year_without_monitoring_and_ignore_the_other_season():
    summer = rc.Window('warm', date(2025, 5, 1), date(2025, 10, 31))
    days = {date(2022, 6, 1), date(2024, 1, 15), date(2025, 7, 1)}    # January is not summer
    windows, monitored = rc.windows_with_data(summer, days)
    assert [w.label for w in windows] == ['2022', '2023', '2024', '2025']
    assert monitored == {'2022', '2025'}
    windows, _m = rc.windows_with_data(summer, days, first_year=2023)
    assert [w.label for w in windows] == ['2025']


# ─── Matched points ───────────────────────────────────────────────────────────

def test_match_points_same_location_first_then_nearest_one_to_one():
    now = {1: _line(0)[0], 2: _line(5)[0], 3: _line(9)[0], 4: None}
    past = {1: _line(0.05)[0], 11: _line(5.09)[0], 12: _line(5.02)[0], 13: _line(9.2)[0], 4: None}
    # 1 and 4 by id, 2 with the nearer of two candidates, 3 is 200 m away
    assert rc.match_points(now, past) == [(1, 1), (2, 12), (4, 4)]


def _stats(cameras, records, points=None):
    return {'cameras': cameras, 'camera_days': sum(cameras.values()), 'pending_days': 0, 'months': 3,
            'records': records, 'species': {}, 'points': points or {lid: None for lid in cameras},
            'distances': None, 'species_distances': {s: None for s in records}}


def test_rate_over_all_and_over_matched_cameras():
    s = _stats({1: 50, 2: 150}, {10: {1: 5}})
    assert rc.rate(s, 10) == 2.5 and rc.rate(s, 10, [1]) == 10 and rc.rate(s, 99) == 0
    assert rc.rate(s, 10, []) is None


def test_bootstrap_interval_covers_the_rate_and_needs_cameras_and_records():
    s = _stats({i: 40 for i in range(12)}, {10: {i: i % 4 for i in range(12) if i % 4}, 11: {}})
    ci = rc.bootstrap_intervals(s, [10, 11])
    assert ci[10][0] < rc.rate(s, 10) < ci[10][1]
    assert ci == rc.bootstrap_intervals(s, [10, 11])       # same report, same numbers
    assert ci[11] is None                                   # zero records: no false certainty
    assert rc.bootstrap_intervals(s, [10], [1, 2, 3])[10] is None


def test_verdict_never_calls_overlapping_intervals_a_change():
    assert rc.verdict(5, (3, 8), 9, (7, 12)) == 'within'
    assert rc.verdict(5, (3, 6), 9, (7, 12)) == 'higher'
    assert rc.verdict(9, (7, 12), 5, (3, 6)) == 'lower'
    assert rc.verdict(0, None, 5, (3, 6)) == 'not_before'
    assert rc.verdict(5, (3, 6), 0, None) == 'not_now'
    assert rc.verdict(5, None, 4, (3, 6)) == 'few'
    assert rc.verdict(None, None, 4, (3, 6)) == 'none'


def test_low_effort_years_are_marked_and_not_the_reference():
    def win(year, n, days):
        return rc.Window('warm', date(year, 5, 1), date(year, 10, 31), stats=_stats({i: days for i in range(n)}, {}))
    windows = [win(2022, 8, 100), win(2023, 8, 10), rc.Window('warm', date(2024, 5, 1), date(2024, 10, 31)),
               win(2025, 8, 90)]
    rc.mark_low_effort(windows)
    assert [w.low for w in windows] == [False, True, False, False]
    assert rc.reference_window(windows).label == '2022'


# ─── Comparison: collected and written ────────────────────────────────────────

def _fake_fetch(monitored):
    """fetch_gap_data for a park with six cameras; year -> records per camera of species 10."""
    def fetch(conn, cond, params, start_date=None, end_date=None, **_kw):
        data = ga.GapData()
        year = start_date.year
        for lid in range(1, 7):
            lat, lon = _line(lid * 2 + (0 if year == 2025 or lid < 5 else 40))[0]
            data.locations[lid] = {'name': f'L{lid}', 'lat': lat, 'lon': lon}
            data.effort_days[lid] = {start_date + timedelta(days=k) for k in range(60)}
            n = monitored[year]
            if n:
                data.detections[lid] = {10: {start_date + timedelta(days=k) for k in range(n)}}
        data.species = {10: {'name_uk': 'Козуля', 'name_en': 'Roe deer', 'scientific': 'Capreolus capreolus'}}
        return data
    return fetch


def _comparison(monitored, start=date(2025, 6, 1), end=date(2025, 9, 30), first_year=None, current=(10,),
                earlier=None):
    days = {date(y, 6, 2) for y in monitored}
    with patch.object(rc, '_verified_days', return_value=days), \
         patch.object(rc, '_earlier_species', return_value=dict(earlier or {})), \
         patch.object(rc.ga, 'fetch_gap_data', side_effect=_fake_fetch(monitored)) as fetch:
        out = rc.collect(None, '', {}, start, end, set(current), first_year=first_year, today=LATER)
    return out, fetch


NAMES = {10: {'id': 10, 'name_uk': 'Козуля', 'name_en': 'Roe deer', 'latin': 'Capreolus capreolus', 'redbook': None},
         11: {'id': 11, 'name_uk': 'Рись', 'name_en': 'Lynx', 'latin': 'Lynx lynx', 'redbook': 'vulnerable'}}


def test_collect_reads_only_monitored_years_in_the_same_window():
    out, fetch = _comparison({2022: 3, 2024: 4, 2025: 5})
    assert [(c.kwargs['start_date'], c.kwargs['end_date']) for c in fetch.call_args_list] == [
        (date(y, 6, 1), date(y, 9, 30)) for y in (2022, 2024, 2025)]
    windows = out['sections'][0]['windows']
    assert [w.label for w in windows] == ['2022', '2023', '2024', '2025'] and windows[1].stats is None
    # cameras 5 and 6 are the same locations by id, though their points moved
    assert len(windows[0].stats['matched']) == 6


def test_collect_without_past_years_gives_nothing():
    assert _comparison({2025: 5})[0] is None
    assert _comparison({2022: 5, 2025: 5}, first_year=2024)[0] is None


def test_new_and_missing_species():
    lost = {10: {'last': date(2024, 6, 3), 'records': 9, 'n_locations': 3},
            11: {'last': date(2022, 6, 3), 'records': 1, 'n_locations': 1}}
    out, _f = _comparison({2022: 3, 2025: 5}, current=(10, 12), earlier=lost)
    assert out['new'] == [12] and set(out['missing']) == {11}


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_multiyear_document(tmp_path, lang):
    out, _f = _comparison({2022: 5, 2024: 5, 2025: 5}, earlier={
        11: {'last': date(2022, 6, 3), 'records': 1, 'n_locations': 1}})
    out['names'] = NAMES
    path = tmp_path / 'm.docx'
    report_ct.write_docx(make_report(), str(path), lang=lang, institution_name='Test', start=date(2025, 6, 1),
                         end=date(2025, 9, 30), tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False),
                         comparison=out, compare_requested=True)
    doc = Document(str(path))
    t = report_ct.T[lang]
    text = '\n'.join(p.text for p in doc.paragraphs)
    assert t['h_compare'] in text and t['mode_multi'].format(year=2022) in text
    years = next(tb for tb in doc.tables if tb.rows[0].cells[0].text == t['years_cols'][0])
    cells = [[c.text for c in r.cells] for r in years.rows[1:]]
    assert [c[0] for c in cells] == ['2022', '2023', '2024', '2025']
    assert set(cells[1][1:]) == {'–'}                       # not monitored: a dash, not zero
    rates = [tb for tb in doc.tables if tb.rows[0].cells[1].text == t['cmp_cols'][1]][1]
    row = [c.text for c in rates.rows[1].cells]
    assert row[1] == t['all_points'] and row[3] == '–' and row[2] == row[4] == row[5] != '–'
    assert rates.rows[2].cells[1].text == t['matched_points']
    everything = '\n'.join(c.text for tb in doc.tables for r in tb.rows for c in r.cells)
    assert t['verdict']['within'] in everything
    assert 'Lynx lynx' in everything


def test_one_period_document_says_so_and_has_no_comparison(tmp_path):
    t = report_ct.T['uk']
    for requested, mode in ((False, 'mode_single'), (True, 'mode_unavailable')):
        path = tmp_path / f'{mode}.docx'
        report_ct.write_docx(make_report(), str(path), lang='uk', institution_name='Test', start=date(2026, 1, 1),
                             end=date(2026, 12, 31), tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False),
                             compare_requested=requested)
        text = '\n'.join(p.text for p in Document(str(path)).paragraphs)
        assert t[mode] in text and t['h_compare'] not in text


# ─── People, vehicles, dogs, livestock ────────────────────────────────────────

def test_presence_is_aggregated_and_counts_a_day_once():
    data = make_data()
    d0 = min(data.effort_days[1])
    rows = [(-5, 1, d0, 10, 2), (-5, 1, d0, 11, 1), (-5, 2, d0, 10, 1), (-3, 1, d0, 9, 1), (-4, 1, d0, 9, 1),
            (8, 3, d0, 7, 1), (-5, 4, d0, 7, 5)]             # location 4 has no camera-days
    p = report_ct.summarize_presence(rows, data)
    groups = {g['key']: g for g in p['groups']}
    assert set(groups) == {'people', 'vehicles', 'dogs'}
    assert (groups['people']['days'], groups['people']['n_locations'], groups['people']['series']) == (2, 2, 4)
    assert groups['vehicles']['days'] == 1 and groups['vehicles']['series'] == 2
    assert groups['people']['by_hour'][10] == 3 and sum(groups['people']['by_weekday']) == 2
    assert p['camera_days'] == 65 and sum(p['effort_weekday']) == 65


def test_presence_section_names_no_location(tmp_path):
    data = make_data()
    d0 = min(data.effort_days[1])
    rep = report_ct.summarize(data, META, {}, 1, 0, presence=[(-5, 1, d0, 10, 2)])
    path = tmp_path / 'p.docx'
    report_ct.write_docx(rep, str(path), lang='uk', institution_name='X', start=date(2026, 1, 1),
                         end=date(2026, 12, 31), tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    t = report_ct.T['uk']
    table = next(tb for tb in Document(str(path)).tables if tb.rows[0].cells[0].text == t['presence_cols'][0])
    assert [c.text for c in table.rows[1].cells] == ['Люди', '1', '33', '1', '1,5', '2']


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
         patch.object(report_routes.report_ct, 'collect_comparison', return_value=None), \
         patch.object(report_routes.report_ct, 'collect_not_found'), \
         patch.object(report_routes, 'get_ct_engine', return_value=MagicMock()):
        yield
    app.config.pop('REPORT_BASEMAP', None)


ALLOWED = ['admin', 'manager', 'analyst']
REFUSED = ['ct_verifier', 'pam_verifier', 'viewer']


@pytest.fixture
def login(auth_client, db_session, institution):
    """A client of ``role`` with camera-trap access to ``institution`` (and its management on request)."""
    from app.models import User, UserInstitution

    def make(role, manage=False):
        cl = auth_client(role=role, username=f'u_{role}')
        user = User.query.filter_by(username=f'u_{role}').one()
        user.institution_links.append(UserInstitution(
            institution_id=institution.id, can_view_ct=True, can_view_pam=False,
            can_manage_ct=manage, can_manage_pam=False))
        db_session.commit()
        return cl
    return make


@pytest.fixture
def foreign(db_session):
    from app.models import Institution
    inst = Institution(name_uk='Чужий парк', name_en='Foreign park', code='FP')
    db_session.add(inst)
    db_session.commit()
    return inst


@pytest.mark.parametrize('role', ALLOWED)
def test_page_open_from_analyst(login, foreign, no_geodata, role):
    """The same rule as in the PAM report; below admin only the own institutions are offered."""
    assert report_routes.REPORT_MIN_ROLE == 'analyst'
    resp = login(role).get(f'{BASE}/report')
    assert resp.status_code == 200 and b'rep-form' in resp.data
    assert 'Тестовий парк'.encode() in resp.data
    assert ('Чужий парк'.encode() in resp.data) == (role == 'admin')
    # without geodata the list is gone, the KML upload is the default
    assert b'id="rep-ref"' not in resp.data


GETS = ['report', 'api/report/options?institution_id=1', 'api/report/locations?institution_id=1',
        'api/report/compare-years?institution_id=1&period=year&year=2026', 'api/report/boundaries/search?q=park',
        'api/report/boundaries/preview?ref=x', 'api/report/status/' + 'a' * 32,
        'api/report/download/' + 'a' * 32, 'api/report/download/' + 'a' * 32 + '?file=todo']


@pytest.mark.parametrize('role', REFUSED)
def test_everything_closed_below_analyst(login, institution, store, role):
    cl = login(role)
    for path in GETS:
        resp = cl.get(f'{BASE}/{path}')
        assert resp.status_code == 302, path          # the CT decorator redirects, the PAM one answers 403
    with patch.object(report_routes.rk, 'run_job') as run:
        assert _start(cl, institution.id).status_code == 302
    run.assert_not_called()


def test_everything_closed_to_anonymous(client, institution, store):
    for path in GETS:
        resp = client.get(f'{BASE}/{path}')
        assert resp.status_code == 302 and 'login' in resp.headers['Location'], path
    with patch.object(report_routes.rk, 'run_job') as run:
        assert _start(client, institution.id).status_code == 302
    run.assert_not_called()


@pytest.mark.parametrize('role', ['manager', 'analyst'])
def test_foreign_institution_is_refused_in_edited_requests(login, foreign, store, no_geodata, role):
    cl = login(role, manage=role == 'manager')
    with patch.object(report_routes, 'get_ct_engine', return_value=MagicMock()) as engine, \
         patch.object(report_routes.rk, 'run_job') as run:
        assert _start(cl, foreign.id).status_code == 403
        for path in ('options', 'locations', 'compare-years'):
            assert cl.get(f'{BASE}/api/report/{path}?institution_id={foreign.id}').status_code == 403
    run.assert_not_called()
    engine.assert_not_called()


@pytest.mark.parametrize('role, manage, exact', [('admin', False, True), ('manager', True, True),
                                                 ('manager', False, False), ('analyst', False, False)])
def test_whole_way_and_exact_places_only_for_managers(login, institution, store, sync_jobs, no_geodata,
                                                      role, manage, exact):
    cl = login(role, manage=manage)
    # The invented report has no input for the to-do file; its content has tests of its own.
    with patch.object(report_routes.report_todo, 'write_docx',
                      side_effect=lambda report, path, **kw: Document().save(path)):
        resp = _start(cl, institution.id)
    assert resp.status_code == 202
    assert report_routes.report_ct.collect.call_args.kwargs['exact'] is exact
    assert report_routes.report_ct.collect_comparison.call_args.kwargs['exact'] is exact
    job = resp.get_json()['job_id']
    assert cl.get(f'{BASE}/api/report/status/{job}').get_json()['status'] == 'done'
    for file in ('', '?file=todo'):
        assert cl.get(f'{BASE}/api/report/download/{job}{file}').status_code == 200


@pytest.mark.parametrize('role, manage, expected', [('manager', True, (49.0, 24.0)), ('analyst', False, (49.5, 24.5))])
def test_preview_points_are_shifted_for_non_managers(login, institution, role, manage, expected):
    row = MagicMock(latitude=49.0, longitude=24.0, latitude_public=49.5, longitude_public=24.5)
    row.name = 'L1'
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value.execute.return_value.fetchall.return_value = [row]
    with patch.object(report_routes, 'get_ct_engine', return_value=engine):
        resp = login(role, manage).get(f'{BASE}/api/report/locations?institution_id={institution.id}')
    loc = resp.get_json()['locations'][0]
    assert (loc['lat'], loc['lon']) == expected


def _user(*roles, seen=()):
    """Exact role match, as in a host without a role hierarchy (myproject)."""
    u = MagicMock(is_authenticated=True)
    u.has_role.side_effect = lambda *r: bool(set(roles) & set(r))
    u.allowed_institution_ids.side_effect = lambda m: list(seen)
    return u


def test_hub_card_follows_role_and_institutions():
    assert report_routes.can_open_report(_user('admin'))
    assert report_routes.can_open_report(_user('manager', seen=[5]))
    assert report_routes.can_open_report(_user('analyst', seen=[5]))
    assert not report_routes.can_open_report(_user('analyst'))
    assert not report_routes.can_open_report(_user('ct_verifier', seen=[5]))
    assert not report_routes.can_open_report(MagicMock(is_authenticated=False))


def test_page_needs_login(client):
    resp = client.get(f'{BASE}/report')
    assert resp.status_code == 302 and 'login' in resp.headers['Location']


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
    assert 'CT_report_TP_2026-01-01_2026-12-31_single.docx' in dl.headers['Content-Disposition']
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


def test_comparison_is_on_by_default_and_named_in_the_file(auth_client, institution, store, sync_jobs, no_geodata):
    cl = auth_client(role='admin')
    out, _f = _comparison({2022: 5, 2025: 5})
    out['names'] = NAMES
    page = cl.get(f'{BASE}/report').data.decode()
    assert 'id="rep-compare" checked' in page and 'name="compare" id="rep-compare-value" value="1"' in page
    with patch.object(report_routes.report_ct, 'collect_comparison', return_value=out) as collect:
        job = _start(cl, institution.id, first_year='2022').get_json()['job_id']
        assert collect.call_args.kwargs['first_year'] == 2022 and collect.call_args.kwargs['exact'] is True
        assert store.read(job)['filename'].endswith('_multiyear.docx')
        collect.reset_mock()
        job = _start(cl, institution.id, compare='0').get_json()['job_id']
        collect.assert_not_called()
        assert store.read(job)['filename'].endswith('_single.docx')
    assert _start(cl, institution.id, first_year='2027').status_code == 400


def test_compare_years_endpoint(auth_client, institution):
    cl = auth_client(role='admin')
    url = f'{BASE}/api/report/compare-years?institution_id={institution.id}'
    with patch.object(report_routes, 'get_ct_engine', return_value=MagicMock()), \
         patch.object(report_routes.report_ct, 'comparison_years', return_value=[2022, 2024]) as years:
        assert cl.get(url + '&period=year&year=2026').get_json() == {'years': [2022, 2024]}
        assert years.call_args.args[2:] == (date(2026, 1, 1), date(2026, 12, 31))
        assert cl.get(url + '&period=dates').get_json() == {'years': []}
    assert cl.get(f'{BASE}/api/report/compare-years?institution_id=999').status_code == 403


# ─── Second stage: groups, lost days, species not found, "to do" file ─────────

D1 = date(2026, 5, 1)


def test_non_native_list_ignores_case_and_leaves_the_jackal_out():
    assert rx.is_non_native('Nyctereutes procyonoides') and rx.is_non_native('procyon LOTOR ')
    assert not rx.is_non_native('Canis aureus') and not rx.is_non_native(None)


def test_groups_mean_needs_enough_series_and_young_are_counted_by_place_and_month():
    rows = [(i, 10, 1 + i % 2, D1 + timedelta(days=20 * i), n, y)
            for i, (n, y) in enumerate([(1, False), (3, True), (1, False), (2, True), (1, False)])]
    rows.append((9, 11, 1, D1, 2, False))
    g = rx.summarize_groups(rows)
    assert g[10]['mean'] == pytest.approx(1.6) and (g[10]['max'], g[10]['grouped']) == (3, 2)
    assert (g[10]['young_series'], g[10]['young_locations'], g[10]['young_months']) == (2, 1, [5, 6])
    assert g[11]['mean'] is None and g[11]['max'] == 2


def _dep(lid, start, end, *causes, year=2026):
    return {'location_id': lid, 'location': f'L{lid}', 'name': f'dep{lid}', 'start': start, 'end': end,
            'year': year, 'causes': list(causes)}


def _loss_data(effort, pending=None):
    data = ga.GapData()
    data.effort_days = {lid: {D1 + timedelta(days=k) for k in ks} for lid, ks in effort.items()}
    data.pending_days = {lid: {D1 + timedelta(days=k) for k in ks} for lid, ks in (pending or {}).items()}
    return data


def test_lost_days_have_one_cause_and_count_once():
    end = D1 + timedelta(days=9)
    data = _loss_data({1: range(0, 6), 2: range(0, 10)}, {1: [6]})
    x = rx.lost_days([_dep(1, D1, end, 'battery', 'stolen'), _dep(1, D1, end),      # overlapping entries
                      _dep(2, D1, end, 'settings'), _dep(3, D1, end)], data, D1, end, today=LATER)
    assert (x['planned'], x['lost']) == (30, 14)
    causes = {c['key']: (c['flagged'], c['locations'], c['days']) for c in x['causes']}
    assert causes == {'stolen': (1, 1, 3), 'battery': (1, 0, 0), 'settings': (1, 0, 0), 'pending': (0, 1, 1),
                      'unknown': (0, 1, 10)}
    assert x['by_location'][3] == {'unknown': 10} and x['names'][3] == 'L3'


def test_lost_days_stay_in_the_period_and_never_reach_the_future():
    x = rx.lost_days([_dep(1, D1 - timedelta(days=30), D1 + timedelta(days=99))], _loss_data({}),
                     D1, D1 + timedelta(days=50), today=D1 + timedelta(days=4))
    assert x['planned'] == x['lost'] == 5
    old = rx.lost_days([_dep(1, D1 - timedelta(days=30), D1 - timedelta(days=1))], _loss_data({}), D1, D1, today=LATER)
    assert old['n_deployments'] == old['planned'] == 0


def test_undated_deployments_and_breaks_without_a_journal():
    data = _loss_data({1: [0, 1, 25, 26]}, {1: [10]})
    x = rx.lost_days([_dep(5, None, None), _dep(6, D1, None, year=2020), _dep(7, D1, None, year=None)],
                     data, D1, date(2026, 12, 31), today=LATER)
    assert [d['location_id'] for d in x['undated']] == [5, 7]
    assert x['unlisted'] == [1] and x['breaks'] == {1: 22}      # 27 days, 4 worked, 1 unverified


def test_not_found_applies_the_probability_to_single_cameras():
    rows = rx.not_found([{'id': 1, 'latin': 'a'}, {'id': None, 'latin': 'b'}], {1: 0.1}, [7, 70, 700, 0])
    a, b = rows
    assert a['weeks'] == 29 and a['cameras'] == 3 and a['enough'] == 1
    assert a['typical'] == pytest.approx(1 - 0.9 ** 10)
    assert b['p'] is None and b['enough'] is None
    assert report_ct._confidence(0.9999) == '>99'               # never "100"


def _nearby(latin, sid, n=4):
    return {'latin': latin, 'name_uk': latin, 'name_en': latin, 'id': sid, 'gbif': n}


def test_collect_not_found_uses_earlier_records_only_with_a_comparison():
    rep = make_report()
    rep['extra'] = {'gbif': [_nearby('Lynx lynx', 11), _nearby('Mustela erminea', None), _nearby('Canis lupus', 9)]}
    meta = {9: {'id': 9, 'category': 'mammals', 'latin': 'Canis lupus', 'name_uk': 'Вовк', 'name_en': 'Wolf', 'redbook': None},
            30: {'id': 30, 'category': 'birds', 'latin': 'Buteo buteo', 'name_uk': 'К', 'name_en': 'B', 'redbook': None},
            31: {'id': 31, 'category': 'mammals', 'latin': 'Sciurus vulgaris', 'name_uk': 'Б', 'name_en': 'S', 'redbook': None}}

    def of(_conn, ids):
        return {i: meta[i] for i in ids if i in meta}
    seen = {'last': date(2024, 5, 1), 'records': 1, 'n_locations': 1}
    with patch.object(rx, 'platform_probabilities', return_value={9: 0.08}):
        alone = {r['latin']: r for r in rx.collect_not_found(None, rep, None, of)}
        both = {r['latin']: r for r in rx.collect_not_found(None, rep, {'missing': {9: seen, 30: seen, 31: seen}}, of)}
    assert set(alone) == {'Mustela erminea', 'Canis lupus'}      # the lynx was recorded
    assert alone['Canis lupus']['last'] is None and alone['Canis lupus']['p'] == 0.08
    assert alone['Mustela erminea']['listed'] is False
    assert set(both) == {'Mustela erminea', 'Canis lupus', 'Sciurus vulgaris'}       # birds are left out
    assert both['Canis lupus']['last'] == date(2024, 5, 1) and both['Canis lupus']['gbif'] == 4


def test_peak_month_and_hours_only_when_the_data_carry_them():
    effort = {(2026, m): 100 for m in range(1, 7)}
    effort[(2026, 7)] = 35                                       # enough days, but far below the median month
    records = {(2026, m): 4 for m in range(1, 6)}
    records.update({(2026, 6): 9, (2026, 7): 9})
    assert rx.peak_month(records, effort) == (6, pytest.approx(9.0))
    assert rx.peak_month({(2026, 1): 5}, effort) is None and rx.peak_month({}, {}) is None
    diel = [0] * 24
    diel[23], diel[1], diel[12] = 10, 10, 5
    assert rx.busiest_hours(diel) == (20, 2, pytest.approx(80.0))
    assert rx.busiest_hours([5] * 24) is None and rx.busiest_hours([1] + [0] * 23) is None


def make_full_report():
    rep = make_report()
    data = make_data()
    d0 = min(data.effort_days[1])
    rep['extra'] = {
        'groups': rx.summarize_groups([(i, 10, 1, d0, 2, i == 0) for i in range(6)]),
        'losses': rx.lost_days([_dep(1, d0, d0 + timedelta(days=39), 'battery'), _dep(4, d0, d0, 'stolen')],
                               data, d0, d0 + timedelta(days=60), today=LATER),
        'gbif': [], 'pending': {2: 7}, 'no_biotope': [3], 'series_of': {11: [(77, 1, d0)]},
    }
    rep['not_found'] = rx.not_found(
        [{'id': 9, 'latin': 'Canis lupus', 'name_uk': 'Вовк', 'name_en': 'Wolf', 'redbook': None, 'gbif': 2, 'last': None}],
        {9: 0.08}, [r['camera_days'] for r in rep['locations']])
    return rep


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_second_stage_sections_in_the_document(tmp_path, lang):
    path = tmp_path / 's2.docx'
    report_ct.write_docx(make_full_report(), str(path), lang=lang, institution_name='X', start=date(2026, 1, 1),
                         end=date(2026, 12, 31), tiles=rk.TileFetcher(str(tmp_path), 't', enabled=False))
    doc = Document(str(path))
    t = report_ct.T[lang]
    heads = [p.text for p in doc.paragraphs if p.style.name.startswith('Heading')]
    for key in ('h_losses', 'h_nonnative', 'h_groups', 'h_notfound', 'h_essays'):
        assert t[key] in heads
    tables = {tb.rows[0].cells[0].text + '|' + tb.rows[0].cells[1].text: tb for tb in doc.tables}
    losses = tables[t['losses_cols'][0] + '|' + t['losses_cols'][1]]
    assert [c.text for c in losses.rows[1].cells] == [t['causes']['stolen'], '1', '1', '1']
    assert [c.text for c in losses.rows[2].cells] == [t['causes']['battery'], '1', '1', '10']
    # one-period report: no column about earlier years
    lead = next(tb for tb in doc.tables if tb.rows[0].cells[-1].text == t['notfound_cols'][-1])
    assert t['notfound_cols'][3] not in [c.text for c in lead.rows[0].cells]
    assert lead.rows[1].cells[-1].text == f"0 {t['of']} 3"
    everything = '\n'.join(p.text for p in doc.paragraphs)
    assert 'Lynx lynx' in everything and '{' not in everything


def test_todo_file_lists_gaps_and_no_coordinates(tmp_path):
    rep = make_full_report()
    rep['verdicts'] = {10: [{'season': 'Літній сезон', 'now': '2026', 'prev': '2025', 'r0': 5.0, 'r1': 1.0,
                             'verdict': report_ct.T['uk']['verdict']['lower'], 'matched': '–'}],
                       12: [{'season': 'Літній сезон', 'now': '2026', 'prev': '2025', 'r0': 5.0, 'r1': 4.0,
                             'verdict': report_ct.T['uk']['verdict']['within'], 'matched': '–'}]}
    path = tmp_path / 'todo.docx'
    report_todo.write_docx(rep, str(path), lang='uk', institution_name='X', start=date(2026, 1, 1),
                           end=date(2026, 12, 31), comparison={'new': [11]})
    doc = Document(str(path))
    body = '\n'.join(p.text for p in doc.paragraphs)
    cells = [c.text for tb in doc.tables for r in tb.rows for c in r.cells]
    assert '7' in cells and '77' in cells and 'L4' in cells     # pending, series to review, a camera without data
    assert 'Козуля: Літній сезон 2026 1,00' in body and 'Лисиця: ' not in body
    assert 'Уперше' in body and 'Вовк (36)' in body
    lat = f"{rep['locations'][0]['lat']:.5f}"
    assert lat not in body and lat not in cells


def test_todo_file_without_findings_says_so(tmp_path):
    rep = make_report()
    rep['extra'] = {'groups': {}, 'losses': rx.lost_days([], _loss_data({}), D1, D1), 'gbif': [], 'pending': {},
                    'no_biotope': [], 'series_of': {}}
    rep['locations'] = [dict(r, camera_days=99) for r in rep['locations']]
    rep['extra']['losses']['planned'] = 1
    assert report_todo.build_items(rep, 'uk') == []


def test_todo_download_and_its_failure_keeps_the_report(auth_client, institution, store, sync_jobs, no_geodata):
    cl = auth_client(role='admin')
    url = f'{BASE}/api/report'
    with patch.object(report_routes.report_ct, 'collect', return_value=make_full_report()), \
         patch.object(report_routes.report_ct, 'collect_not_found'):
        job = _start(cl, institution.id).get_json()['job_id']
        assert cl.get(f'{url}/status/{job}').get_json()['todo'] is True
        dl = cl.get(f'{url}/download/{job}?file=todo')
        assert dl.status_code == 200 and 'CT_todo_TP_' in dl.headers['Content-Disposition']
        assert 'CT_report_TP_' in cl.get(f'{url}/download/{job}').headers['Content-Disposition']
        with patch.object(report_routes.report_todo, 'write_docx', side_effect=RuntimeError('x')):
            job = _start(cl, institution.id).get_json()['job_id']
        assert cl.get(f'{url}/status/{job}').get_json() == {'status': 'done', 'progress': 100, 'message': '', 'todo': False}
        assert cl.get(f'{url}/download/{job}').status_code == 200
        assert cl.get(f'{url}/download/{job}?file=todo').status_code == 404
