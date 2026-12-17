# SPDX-License-Identifier: AGPL-3.0-only
"""Series photo viewer on a phone (2026-12-17).

The page showed the full-size original, ignored touch and put the info column
above the photo. Now the thumbnail loads first, the original is a data attribute
the script swaps in, files are cached privately, and the touch script is present.
"""
import re
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from flask import g

NAME = 'photo_viewer_mobile_01.JPG'
CSS = Path('app/camera_traps/static/css/camera_traps.css')


@pytest.fixture
def series(app, ct_session, tmp_path, monkeypatch, make_ct_location,
           make_ct_observation, make_ct_photo):
    cfg = dict(app.config['CAMERA_TRAP_CONFIG'], UPLOAD_PATH=str(tmp_path))
    monkeypatch.setitem(app.config, 'CAMERA_TRAP_CONFIG', cfg)
    for sub in ('thumbnails', 'raw'):
        (tmp_path / 'pending_photos' / sub).mkdir(parents=True)
    (tmp_path / 'pending_photos' / 'thumbnails' / NAME).write_bytes(b'thumb')
    loc = make_ct_location(name='Публічна', visibility_level=0)
    obs = make_ct_observation(location=loc)
    photos = [make_ct_photo(observation=obs, captured_at=datetime(2025, 6, 1, 12, 0, i),
                            system_filename=NAME if i == 0 else f'x{i}_{NAME}')
              for i in range(3)]
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'):
        yield obs, photos


def _get(cl, url):
    g.pop('_login_user', None)
    return cl.get(url)


def test_viewer_starts_from_the_thumbnail(auth_client, series):
    obs, photos = series
    html = _get(auth_client(role='ct_verifier'),
                f'/uk/camera-traps/observation/{obs.id}/photo/1').get_data(as_text=True)
    img = re.search(r'<img id="photo-img"[^>]*>', html, re.S).group(0)
    assert f'/photo-file/{photos[1].id}/thumb' in re.search(r'\ssrc="([^"]+)"', img).group(1)
    assert f'/photo-file/{photos[1].id}/raw' in re.search(r'data-raw="([^"]+)"', img).group(1)


def test_viewer_prefetches_only_the_neighbours(auth_client, series):
    obs, photos = series
    html = _get(auth_client(role='ct_verifier'),
                f'/uk/camera-traps/observation/{obs.id}/photo/1').get_data(as_text=True)
    block = re.search(r'NEIGHBOUR_THUMBS = \[(.*?)\];', html, re.S).group(1)
    assert f'/photo-file/{photos[0].id}/thumb' in block
    assert f'/photo-file/{photos[2].id}/thumb' in block
    assert f'/photo-file/{photos[1].id}/' not in block


def test_viewer_has_touch_gestures_and_copyright_outside_the_black_box(auth_client, series):
    obs, _ = series
    html = _get(auth_client(role='ct_verifier'),
                f'/uk/camera-traps/observation/{obs.id}/photo/0').get_data(as_text=True)
    for token in ('pointerdown', 'pointermove', 'pinch', 'setPointerCapture'):
        assert token in html
    main = re.search(r'id="photo-container".*?<!-- Info sidebar -->', html, re.S).group(0)
    assert main.count('photo-copyright') == 1
    assert main.index('photo-copyright') > main.index('class="photo-meta"')
    # the slice starts inside the photo box's opening tag, so balance 0 = box closed
    assert main[:main.index('photo-copyright')].count('<div') - \
           main[:main.index('photo-copyright')].count('</div>') == 0


def test_photo_files_are_cached_privately(client, series):
    _, photos = series
    for kind in ('thumb', 'raw'):
        cc = _get(client, f'/uk/camera-traps/photo-file/{photos[0].id}/{kind}').headers['Cache-Control']
        assert 'private' in cc and 'max-age=3600' in cc and 'public' not in cc


def test_phone_layout_puts_the_photo_before_the_info_column():
    css = CSS.read_text(encoding='utf-8')
    block = css[css.index('/* Photo viewer */'):]
    block = block[:block.index('/* Upload */')]
    assert '.photo-info-sidebar       { width: 100%; order: 1;' in block
    assert 'order: -1' not in block
