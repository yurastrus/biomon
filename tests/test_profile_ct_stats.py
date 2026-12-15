"""
Profile CT stats count identifications per series, not per photo (2026-12-15).

/identify copies one answer onto every photo of the series, so a 10-photo
series used to add 10 "identifications" to the profile. Real SQL on the
SQLite ct_session (the query is plain enough to run on both engines).
"""
from unittest.mock import patch

from app.camera_traps import utils as ct_utils
from app.camera_traps.models import Identification


def _identify(ct_session, photos, user_id, species_id):
    for p in photos:
        ct_session.add(Identification(photo_id=p.id, user_id=user_id,
                                      species_id=species_id))
    ct_session.commit()


def _stats(app, ct_session, user_id):
    with app.app_context():
        with patch.object(ct_utils, 'get_ct_engine', return_value=ct_session.get_bind()):
            return ct_utils.get_user_ct_stats(user_id)


def test_identifications_counted_per_series(app, ct_session, make_ct_species,
                                            make_ct_observation, make_ct_photo):
    fox = make_ct_species('Vulpes vulpes')
    deer = make_ct_species('Capreolus capreolus', common_name_ua='Козуля',
                           common_name_en='Roe deer')

    long_series = make_ct_observation()
    long_photos = [make_ct_photo(observation=long_series) for _ in range(10)]
    _identify(ct_session, long_photos, user_id=7, species_id=fox.id)

    # Two species named in one 3-photo series: two identifications.
    mixed = make_ct_observation()
    mixed_photos = [make_ct_photo(observation=mixed) for _ in range(3)]
    _identify(ct_session, mixed_photos, user_id=7, species_id=fox.id)
    _identify(ct_session, mixed_photos, user_id=7, species_id=deer.id)

    # "Empty" style answer (non-positive id) counts as an identification.
    empty = make_ct_observation()
    _identify(ct_session, [make_ct_photo(observation=empty) for _ in range(5)],
              user_id=7, species_id=-1)

    # A person, then a bird group with a person: only the second is an animal series.
    people = make_ct_observation()
    _identify(ct_session, [make_ct_photo(observation=people)], user_id=7, species_id=-5)
    group = make_ct_observation()
    group_photos = [make_ct_photo(observation=group) for _ in range(2)]
    _identify(ct_session, group_photos, user_id=7, species_id=-18)
    _identify(ct_session, group_photos, user_id=7, species_id=-5)

    # "Неможливо визначити" and "Інший вид" are not animal answers.
    for sid in (-6, -2):
        obs = make_ct_observation()
        _identify(ct_session, [make_ct_photo(observation=obs)], user_id=7, species_id=sid)

    # A dog roams on its own and counts; a cow is livestock and does not.
    for sid in (8, -10):
        obs = make_ct_observation()
        _identify(ct_session, [make_ct_photo(observation=obs)], user_id=7, species_id=sid)

    # Someone else's votes do not leak in.
    _identify(ct_session, long_photos, user_id=8, species_id=deer.id)

    s = _stats(app, ct_session, 7)
    assert s['series'] == 9
    assert s['identifications'] == 11
    assert s['animal_series'] == 4      # fox, fox+deer, bird group, dog
    assert s['species_count'] == 3      # fox, deer, dog (domestic still a species)
    assert s['top_species'][0] == {'name': 'Лисиця', 'count': 2}


def test_no_identifications(app, ct_session):
    s = _stats(app, ct_session, 99)
    assert s == {'series': 0, 'identifications': 0, 'animal_series': 0,
                 'species_count': 0, 'top_species': []}
