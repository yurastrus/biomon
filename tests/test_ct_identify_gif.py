""""Download series as GIF" button on /identify.

Shown to analyst, manager and admin (role hierarchy), hidden from plain
verifiers. The encoding itself is browser JS (gifenc) and is checked by hand.
"""
from unittest.mock import patch

import pytest

URL = '/uk/camera-traps/identify'


@pytest.fixture
def ct(ct_session):
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'), \
         patch('app.camera_traps.routes.get_species_ranking', return_value={}), \
         patch('app.camera_traps.routes.get_behavior_ranking', return_value={}):
        yield ct_session


def _page(auth_client, role):
    resp = auth_client(role=role).get(URL)
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


@pytest.mark.parametrize('role', ['analyst', 'manager', 'admin'])
def test_gif_button_shown_for_analyst_and_above(auth_client, ct, role):
    html = _page(auth_client, role)
    assert 'id="series-gif-btn"' in html
    # Sits in the autoplay controls row, after the speed input.
    block = html[html.index('id="autoplay-controls"'):html.index('id="ai-boxes-toggle-input"')]
    assert 'id="series-gif-btn"' in block


def test_gif_button_hidden_for_verifier(auth_client, ct):
    html = _page(auth_client, 'ct_verifier')
    assert 'id="series-gif-btn"' not in html


def test_gif_uses_autoplay_speed_and_neutral_name(auth_client, ct):
    html = _page(auth_client, 'analyst')
    assert 'const delay = Math.round(1000 / autoPlayFps);' in html
    # No stored filename (it embeds coordinates): id-only name, thumbnails by id.
    assert 'a.download = `series_${obsId}.gif`;' in html
    assert 'photos[i].thumbnail_url' in html
