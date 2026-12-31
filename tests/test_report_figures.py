"""The shared look of the CT and PAM reports (report_figures.py in both submodules).

The modules never import each other, so the style is one file kept twice; these
tests fail when the copies differ, and check the drawing rules without network.

Run:
    venv/Scripts/python -m pytest tests/test_report_figures.py -v
"""
import json
import math
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from shapely.geometry import box

from app.camera_traps import report_ct, report_figures as rf, report_kit as rk
from app.pam import report_pam

CT, PAM = Path('app/camera_traps'), Path('app/pam')
MONTHS = ['січ', 'лют', 'бер', 'кві', 'тра', 'чер', 'лип', 'сер', 'вер', 'жов', 'лис', 'гру']
YEAR_TEXTS = {'report_year': 'звітний рік', 'past_years': 'попередні роки', 'low_effort': 'мале зусилля',
              'interval': '95% інтервал'}
LONG = 'Очеретянка прудка болотяна середземноморська довгохвоста (Acrocephalus melanopogon)'
PARK = box(23.60, 49.92, 23.80, 49.99)


def _root():
    return Path(__file__).resolve().parent.parent


@pytest.mark.parametrize('name', ['report_figures.py', 'fonts/LiberationSans-Regular.ttf',
                                  'fonts/LiberationSans-Bold.ttf', 'fonts/LICENSE.txt'])
def test_both_modules_carry_the_same_style(name):
    ct, pam = ((_root() / module / name).read_bytes().replace(b'\r\n', b'\n') for module in (CT, PAM))
    assert ct == pam, f'{name} differs: copy the changed one over the other'


@pytest.mark.parametrize('path', [CT / 'report_ct.py', CT / 'report_kit.py', PAM / 'report_pam.py',
                                  PAM / 'report_kit.py'])
def test_figures_are_drawn_only_in_the_shared_file(path):
    assert 'matplotlib' not in (_root() / path).read_text(encoding='utf-8')


def test_reports_use_the_same_panels_and_legend_keys():
    for lang in ('uk', 'en'):
        assert report_ct.T[lang]['year_legend'] == report_pam.T[lang]['year_legend']
        assert report_ct.T[lang]['legend_boundary'] == report_pam.T[lang]['legend_boundary']


def test_style_is_grey_and_readable_in_black_and_white():
    def level(color):
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        assert r == g == b, color
        return r
    source = (_root() / CT / 'report_figures.py').read_text(encoding='utf-8')
    for color in re.findall(r"'(#[0-9A-Fa-f]{6})'", source):
        if color != rf.MARKER:      # the circles on maps are the only colour
            level(color)
    r, g, b = (int(rf.MARKER[i:i + 2], 16) for i in (1, 3, 5))
    printed = 0.299 * r + 0.587 * g + 0.114 * b
    assert level(rf.WATER_FILL) - printed > 100         # clear of the ponds without colour too
    assert level(rf.PAST) - level(rf.SPECIES) > 80      # report year against earlier years


def _open(picture):
    img = Image.open(picture)
    assert img.mode in ('L', 'P')
    # Printed at its own size: 300 dots per inch of the stated width.
    assert img.width == pytest.approx(picture.width_cm / 2.54 * rf.DPI, abs=2)
    return img.convert('L')


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_charts_with_one_long_name_and_two_years(lang):
    labels = [f'{m}\n{y}' if i == 0 else m for y in (2025, 2026) for i, m in enumerate(MONTHS)]
    pictures = [
        rf.bars_by_name([LONG, 'Вовк'], [123456, 1], 'Реєстрацій', lang),
        rf.effort_by_month(labels, [0, 5] * 12, 'Камеро-діб', 'камери не працювали', lang),
        rf.panels_by_month([(LONG, [None, 1.5] * 12)], labels, 'На 100', 'камери не працювали', lang),
        rf.panels_by_hour([('Вовк', [0] * 24), (LONG, list(range(24))), ('Рись', [1] * 24)], 'Година', 'Серій', lang),
        rf.panels_by_year([(LONG, [(0, 0, 0), None, (2, 1, 4)]), ('Рись', [(1, None, None), None, (0, 0, 0)])],
                          [('2024', True), ('2025', False), ('2026', False)], 'На 100', YEAR_TEXTS, lang),
        rf.activity_matrix([('Люди', [None] + [1] * 11, [0] * 7, [0] * 24)], MONTHS, list('пвсчпсн'),
                           {'share': '%', 'series': 'Серій', 'month': 'Місяць', 'weekday': 'День', 'hour': 'Година'},
                           'камери не працювали', lang)]
    for picture in pictures:
        img = _open(picture)
        assert picture.width_cm == rf.WIDTH_CM
        # Nothing is cut: the outermost column of pixels on both sides stays white.
        for x in (0, img.width - 1):
            assert min(img.crop((x, 0, x + 1, img.height)).tobytes()) > 200


def test_panels_have_one_size_in_every_figure():
    def height(n):
        return Image.open(rf.panels_by_hour([('A', [1] * 24)] * n, 'h', 'n')).height
    assert height(1) == height(2) and height(5) == height(6)
    assert height(6) - height(4) == pytest.approx(height(4) - height(2), abs=1)


def test_marker_area_is_proportional_and_legend_is_round():
    small, half, full = rf.marker_areas([1, 50, 100], 100)
    assert full == pytest.approx(2 * half) and small == rf.MARKER_MIN
    # Two records do not get the largest circle.
    assert rf.marker_areas([2], 2)[0] < rf.MARKER_MAX / 2
    assert rf.legend_values(1) == [1]
    values = rf.legend_values(174)
    assert values[-1] == 174 and len(values) <= 3 and values == sorted(values)


def _extent():
    return rk.map_extent(PARK, [(23.7, 49.95)], aspect=rf.MAP_ASPECT)


def test_locations_at_one_place_become_one_mark():
    points, empty = rf._merge_places([(23.7, 49.95, 1), (23.7, 49.95, 4), (23.65, 49.95, 2)],
                                     [(23.7, 49.95), (23.75, 49.95), (23.75, 49.95)], _extent(), 13)
    assert sorted(v for *_p, v in points) == [2, 5]
    assert empty == [(23.75, 49.95)]


def _map(tiles, **kw):
    return rf.draw_map(rf.SPECIES_MAP_WIDTH_CM, _extent(), tiles=tiles, boundary=PARK, points=[(23.7, 49.95, 3)],
                       empty=[(23.65, 49.96)], size_title='Реєстрацій', empty_label='не зареєстровано',
                       boundary_label='межа території', **kw)


@pytest.mark.parametrize('lang', ['uk', 'en'])
def test_map_without_network_still_has_boundary_and_points(tmp_path, lang):
    with patch('requests.post', side_effect=AssertionError('network')), \
         patch('requests.get', side_effect=AssertionError('network')):
        img = _open(_map(rk.TileFetcher(str(tmp_path), 't', enabled=False), lang=lang))
    assert min(img.tobytes()) < 40


def test_only_map_circles_are_coloured_and_have_a_halo(tmp_path):
    def coloured(picture):
        rgb = Image.open(picture).convert('RGB')
        return sum(n for n, (r, g, b) in rgb.getcolors(1 << 24) if max(r, g, b) - min(r, g, b) > 40)
    off = rk.TileFetcher(str(tmp_path), 't', enabled=False)
    assert coloured(_map(off)) > 1000
    page = Image.open(_map(off)).convert('RGB')
    assert page.getpixel((3, page.height - 3)) == (255, 255, 255)      # as white as the paper
    assert tuple(int(rf.MARKER[i:i + 2], 16) for i in (1, 3, 5)) in {c for _n, c in page.getcolors(1 << 24)}
    assert coloured(rf.bars_by_name(['Вовк'], [3], 'Реєстрацій')) == 0
    # A circle on the boundary line: walking left from its centre, white follows the circle before the line.
    lon, lat = PARK.bounds[0], (PARK.bounds[1] + PARK.bounds[3]) / 2
    img = Image.open(rf.draw_map(13, _extent(), tiles=off, boundary=PARK, points=[(lon, lat, 50)])).convert('RGB')
    red = [(x, y) for y in range(int(img.height * .8)) for x in range(img.width)
           if img.getpixel((x, y))[0] > 180 and img.getpixel((x, y))[1] < 80]
    cx = sum(x for x, _y in red) // len(red)
    top = min(y for _x, y in red)
    column = [img.getpixel((cx, y))[1] for y in range(top - 12, top)]
    assert max(column) > 240 and min(column) < 60


ELEMENTS = [
    {'type': 'node', 'lon': 23.72, 'lat': 49.97, 'tags': {'place': 'village', 'name': 'Село', 'name:en': 'Village'}},
    {'type': 'way', 'tags': {'highway': 'primary'},
     'geometry': [{'lon': 23.5, 'lat': 49.95}, {'lon': 23.9, 'lat': 49.96}]},
    {'type': 'way', 'tags': {'waterway': 'river'},
     'geometry': [{'lon': 23.6, 'lat': 49.9}, {'lon': 23.7, 'lat': 50.0}]},
    {'type': 'way', 'tags': {'natural': 'water'},
     'geometry': [{'lon': a, 'lat': b} for a, b in ((23.62, 49.93), (23.64, 49.93), (23.64, 49.95), (23.62, 49.93))]},
]


def test_vector_context_is_asked_once_and_cached(tmp_path):
    answer = MagicMock(status_code=200)
    answer.json.return_value = {'elements': ELEMENTS}
    with patch('requests.post', return_value=answer) as post, patch('requests.get', return_value=answer) as get:
        tiles = rk.TileFetcher(str(tmp_path), 't')
        _map(tiles)
        _map(tiles)
        _map(rk.TileFetcher(str(tmp_path), 't'))        # the next report reads the disk
    assert post.call_count + get.call_count == 1
    cached = list((tmp_path / 'vector').glob('*.json'))
    assert len(cached) == 1 and json.loads(cached[0].read_text(encoding='utf-8')) == ELEMENTS


def test_query_is_rounded_and_carries_no_point():
    """The outside service learns the area of the map, never a camera or a recorder."""
    query = rf._context_query(_extent())
    south, west, north, east = map(float, re.search(r'bbox:([\d.,]+)', query).group(1).split(','))
    assert south < 49.92 and north > 49.99 and west < 23.60 and east > 23.80
    for value in (south, west, north, east):
        assert math.isclose(value * 50, round(value * 50), abs_tol=1e-6)


def test_tiles_are_the_fallback_when_the_vector_service_is_down(tmp_path):
    tiles = rk.TileFetcher(str(tmp_path), 't')
    with patch.object(rf, '_context_elements', return_value=None), \
         patch.object(tiles, 'mosaic', return_value=(None, None)) as mosaic:
        _open(_map(tiles))
    mosaic.assert_called_once()
