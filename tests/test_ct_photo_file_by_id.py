# SPDX-License-Identifier: AGPL-3.0-only
"""Camera-trap photos are linked by id, not by their stored name (2026-12-07).

A stored file is named <lat>_<lon>_<time>_<batch>_NN.JPG, so a URL with that
name gives away the camera's exact position (coord_privacy.py hides it
everywhere else). Pages and JSON now use /photo-file/<id>/<thumb|raw>; the
by-name routes answer only admins and managers.
"""
import os
from datetime import datetime
from unittest.mock import patch

import pytest
from flask import g

NAME = '49_12345_24_54321_20250601_120000_000000_abcdef12_01.JPG'
NEXT_URL = '/uk/camera-traps/api/next-observation-for-identification'


@pytest.fixture
def photos(app, ct_session, tmp_path, monkeypatch, make_ct_location,
           make_ct_observation, make_ct_photo):
    from app.camera_traps import models as m
    m.identification_behaviors.create(bind=ct_session.get_bind(), checkfirst=True)
    cfg = dict(app.config['CAMERA_TRAP_CONFIG'], UPLOAD_PATH=str(tmp_path))
    monkeypatch.setitem(app.config, 'CAMERA_TRAP_CONFIG', cfg)
    thumbs = tmp_path / 'pending_photos' / 'thumbnails'
    raws = tmp_path / 'pending_photos' / 'raw'
    thumbs.mkdir(parents=True)
    raws.mkdir(parents=True)

    pub = make_ct_location(name='Публічна', visibility_level=0)
    hidden = make_ct_location(name='Закрита', visibility_level=1)
    obs = make_ct_observation(location=pub)
    obs_hidden = make_ct_observation(location=hidden)
    p = make_ct_photo(observation=obs, captured_at=datetime(2025, 6, 1, 12),
                      system_filename=NAME)
    q = make_ct_photo(observation=obs_hidden, captured_at=datetime(2025, 6, 1, 12),
                      system_filename='hidden_' + NAME)
    for name in (NAME, 'hidden_' + NAME):
        (thumbs / name).write_bytes(b'thumb')
    (raws / NAME).write_bytes(b'raw')
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'):
        yield p, q, obs, raws


def _get(cl, url, **kw):
    g.pop('_login_user', None)   # one app context for every client (CLAUDE.md)
    return cl.get(url, **kw)


def test_public_photo_by_id_for_anonymous(client, photos):
    p, *_ = photos
    assert _get(client, f'/uk/camera-traps/photo-file/{p.id}/thumb').data == b'thumb'
    assert _get(client, f'/uk/camera-traps/photo-file/{p.id}/raw').data == b'raw'


def test_save_as_name_is_neutral(client, photos):
    """Browsers offer the Content-Disposition filename in "Save as"."""
    p, *_ = photos
    for kind in ('thumb', 'raw'):
        cd = _get(client, f'/uk/camera-traps/photo-file/{p.id}/{kind}').headers['Content-Disposition']
        assert '49_12345' not in cd
        assert f'photo_{p.id}.jpg' in cd


def test_raw_falls_back_to_the_thumbnail(client, photos):
    p, _, _, raws = photos
    os.remove(raws / NAME)
    assert _get(client, f'/uk/camera-traps/photo-file/{p.id}/raw').data == b'thumb'


def test_restricted_and_unknown_ids_404(client, photos):
    _, q, *_ = photos
    assert _get(client, f'/uk/camera-traps/photo-file/{q.id}/thumb').status_code == 404
    assert _get(client, '/uk/camera-traps/photo-file/999999/thumb').status_code == 404
    assert _get(client, f'/uk/camera-traps/photo-file/{q.id}/other').status_code == 404


def test_by_name_routes_only_for_admins_and_managers(client, auth_client, photos):
    verifier = auth_client(role='ct_verifier')
    admin = auth_client(role='admin')
    manager = auth_client(role='manager', manages=True)
    for url in (f'/uk/camera-traps/thumbnails/{NAME}', f'/uk/camera-traps/photos/raw/{NAME}'):
        assert _get(client, url).status_code == 404
        assert _get(verifier, url).status_code == 404
        assert _get(admin, url).status_code == 200
        assert _get(manager, url).status_code == 200


def test_identify_json_carries_no_stored_name(auth_client, photos):
    p, _, obs, _ = photos
    resp = _get(auth_client(role='ct_verifier'), NEXT_URL,
                query_string={'start_obs_id': obs.id})
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert NAME not in body and '49_12345' not in body
    (photo,) = resp.get_json()['photos']
    assert photo['thumbnail_url'].endswith(f'/uk/camera-traps/photo-file/{p.id}/thumb')
