"""Ecoregion scope on the PAM overview and detailed dashboards.

Since 2026-12-16 a region selects the locations standing in it
(locations.ecoregion_code), not the institutions whose home region it is.
"""

from unittest.mock import patch

import pytest
from werkzeug.datastructures import MultiDict

from app.models import Institution, User, UserInstitution
from app.pam.ecoregions import ScopeSelection


@pytest.fixture
def institutions(db_session):
    rows = [
        Institution(code='POL1', name_uk='Парк 1', ecoregion_uk='Полісся'),
        Institution(code='OTH', name_uk='Парк 4', ecoregion_uk='Степ'),
    ]
    db_session.add_all(rows)
    db_session.flush()
    return rows


@pytest.mark.parametrize(('endpoint', 'query_function'), [
    ('get-plot-data', 'get_filtered_detections'),
    ('get-barchart-data', 'get_daily_detection_counts'),
    ('get-time-scatter-data', 'get_time_scatter_data'),
    ('get-species-summary', 'get_species_summary'),
    ('get-unique-points', 'get_unique_detection_points'),
    ('get-species-ranking', 'get_species_ranking'),
    ('get-overview-stats', 'get_overview_statistics'),
    ('get-locations-map', 'get_locations_for_map'),
])
def test_dashboard_endpoints_pass_regions_through(client, institutions, endpoint, query_function):
    polissia, other = institutions
    query = MultiDict([
        ('species', 'Parus major'),
        ('institution_id', f'{polissia.id},{other.id}'),
        ('ecoregion', 'polissia'),
        ('ecoregion', 'carpathians'),
    ])
    with (
        patch('app.pam.utils.get_available_species', return_value=[{'value': 'Parus major'}]),
        patch(f'app.pam.utils.{query_function}', return_value={}) as query_data,
    ):
        response = client.get(f'/uk/api/pam/{endpoint}', query_string=query)

    assert response.status_code == 200
    assert query_data.call_args.kwargs['institution_id'] == ScopeSelection(
        (polissia.id, other.id), ('polissia', 'carpathians'))


def test_without_a_region_the_institution_pick_is_unchanged(client, institutions):
    with (
        patch('app.pam.utils.get_available_species', return_value=[{'value': 'Parus major'}]),
        patch('app.pam.utils.get_filtered_detections', return_value={}) as query_data,
    ):
        client.get('/uk/api/pam/get-plot-data',
                   query_string={'species': 'Parus major', 'institution_id': '3,7'})
    assert query_data.call_args.kwargs['institution_id'] == '3,7'


@pytest.mark.parametrize('endpoint', ['get-filters-data', 'get-trends-filters'])
def test_filter_options_list_regions_of_visible_locations(client, mock_pam_conn, endpoint):
    regions = [{'id': 'polissia', 'text': 'Polissia'}]
    with mock_pam_conn() as conn, \
            patch('app.pam.routes.ecoregions_of_locations', return_value=regions) as eco:
        conn.execute.return_value.mappings.return_value.fetchall.return_value = []
        response = client.get(f'/en/api/pam/{endpoint}', query_string={'ecoregion': 'polissia'})

    assert response.status_code == 200
    assert response.json['ecoregions'] == regions
    where_sql = eco.call_args.args[2]
    # Anonymous visitor: only public locations, with recordings.
    assert 'l.visibility_level = 0' in where_sql
    assert 'FROM recordings r' in where_sql


def test_filter_queries_select_locations_by_their_region(client, mock_pam_conn):
    with mock_pam_conn() as conn, \
            patch('app.pam.routes.ecoregions_of_locations', return_value=[]):
        conn.execute.return_value.mappings.return_value.fetchall.return_value = []
        response = client.get('/uk/api/pam/get-filters-data',
                              query_string={'ecoregion': 'Невідомий регіон'})

    assert response.status_code == 200
    dependent = conn.execute.call_args_list[1:]
    assert dependent
    for call in dependent:
        sql, params = call.args
        assert params['sel_regions'] == ['Невідомий регіон']
        assert 'l.ecoregion_code IN' in str(sql)
        # an unknown region matches nothing; it never falls back to "all"
        assert 'selected_inst_id' not in params


def test_region_selection_keeps_pam_access_separate_from_ct(
    auth_client, db_session, institutions, mock_pam_conn
):
    client = auth_client(role='viewer', username='region_viewer')
    user = User.query.filter_by(username='region_viewer').one()
    polissia, other = institutions
    user.institution_links.extend([
        UserInstitution(institution_id=polissia.id, can_view_pam=True, can_view_ct=False),
        UserInstitution(institution_id=other.id, can_view_pam=False, can_view_ct=True),
    ])
    db_session.commit()

    with mock_pam_conn() as conn, \
            patch('app.pam.routes.ecoregions_of_locations', return_value=[]):
        conn.execute.return_value.mappings.return_value.fetchall.return_value = []
        response = client.get('/uk/api/pam/get-filters-data', query_string={'ecoregion': 'polissia'})

    assert response.status_code == 200
    sql, params = conn.execute.call_args_list[-1].args
    assert params['user_inst_ids'] == [polissia.id]
    assert params['sel_regions'] == ['polissia']
    assert 'li_perm.institution_id = ANY(:user_inst_ids)' in str(sql)


def test_weather_centroid_uses_the_same_region(client, mock_pam_conn):
    with (
        mock_pam_conn() as conn,
        patch('app.pam.utils.get_weather_data', return_value=[]) as get_weather,
    ):
        conn.execute.return_value.fetchone.return_value = (48.2, 24.6)
        response = client.get('/uk/api/pam/get-weather-overlay', query_string={
            'start_date': '2026-01-01', 'end_date': '2026-02-01',
            'species': 'Parus major', 'ecoregion': 'carpathians',
        })

    assert response.status_code == 200
    sql, params = conn.execute.call_args.args
    assert 'l.visibility_level = 0' in str(sql)
    assert params['sel_regions'] == ['carpathians']
    get_weather.assert_called_once_with('2026-01-01', '2026-02-01', 48.2, 24.6)


def test_detailed_xlsx_export_uses_the_selected_region(auth_client):
    client = auth_client(role='admin')
    with (
        patch('app.pam.utils.get_unique_detection_points', return_value=[]) as points,
        patch('app.pam.utils.get_daily_detection_counts',
              return_value={'dates': [], 'counts': []}) as daily,
        patch('app.pam.utils.get_time_scatter_data', return_value={}) as scatter,
        patch('app.pam.utils.get_weather_data', return_value=[]),
    ):
        response = client.get('/uk/api/pam/export-detailed-data', query_string={
            'species': 'Parus major', 'ecoregion': 'polissia',
        })

    assert response.status_code == 200
    assert response.mimetype.endswith('spreadsheetml.sheet')
    for query in (points, daily, scatter):
        assert query.call_args.kwargs['institution_id'] == ScopeSelection((), ('polissia',))
