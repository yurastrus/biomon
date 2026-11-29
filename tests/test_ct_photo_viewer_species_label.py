"""Photo viewer shows general categories by their own name.

Until 2026-11-29 every negative species id except -1 ("Empty") was shown as
"Other species", so a vote for the general category "Bird" (-18) read as
"Other species" on /observation/<id>/photo/<i>.
"""
from datetime import datetime

import pytest


@pytest.fixture
def viewer(app, db_session, ct_session, auth_client, make_user, monkeypatch,
           make_ct_species, make_ct_observation, make_ct_photo):
    from app.camera_traps import routes
    from app.camera_traps.models import Identification

    monkeypatch.setattr(routes, 'get_ct_session', lambda: ct_session)
    monkeypatch.setattr(routes, 'close_ct_session', lambda: None)

    bird = make_ct_species(id=-18, scientific_name='Aves', category='bird',
                           common_name_ua='Птах', common_name_en='Bird')
    other = make_ct_species(id=-2, scientific_name='Other', category='other',
                            common_name_ua='Інший вид', common_name_en='Other')
    obs = make_ct_observation()
    photo = make_ct_photo(observation=obs, captured_at=datetime(2025, 1, 1, 12, 0))

    for name, sp in (('voter_other', other), ('voter_bird', bird)):
        user = make_user(username=name, roles=('user',))
        ct_session.add(Identification(photo_id=photo.id, user_id=user.id,
                                      species_id=sp.id, quantity=1))
        ct_session.commit()

    client = auth_client(role='user', username='viewer_label')

    def get(lang='uk'):
        return client.get(f'/{lang}/camera-traps/observation/{obs.id}/photo/0')

    return get


def test_bird_category_is_not_shown_as_other_species(viewer):
    body = viewer().get_data(as_text=True)
    assert 'Птах' in body
    assert body.count('Інший вид (немає у списку)') == 1


def test_species_label_helper():
    from types import SimpleNamespace
    from app.camera_traps.routes import species_label

    bird = SimpleNamespace(common_name_ua='Птах', common_name_en='Bird',
                           scientific_name='Aves')
    assert species_label(-18, bird, 'uk') == 'Птах'
    assert species_label(-18, bird, 'en') == 'Bird'
    nameless = SimpleNamespace(common_name_ua=None, common_name_en=None,
                               scientific_name='Aves')
    assert species_label(-18, nameless, 'uk') == 'Aves'
