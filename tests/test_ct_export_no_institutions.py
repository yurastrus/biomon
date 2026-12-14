"""Camera-trap export for a person with export rights in NO institution (2026-12-14).

The empty institution list used to reach the SQL builder as "no filter", so an
analyst without any export flag (or whose rights wait for a signed agreement)
got every institution's records in the preview, the CSV and Camtrap DP.
Now the routes answer 403 and the data layer turns ``[]`` into no rows.
"""
from unittest.mock import MagicMock, patch

import pytest
from flask import g


@pytest.fixture
def analyst_without_export(make_user):
    return make_user('noexport', roles=('analyst',))


def _client(app, user):
    g.pop('_login_user', None)
    cl = app.test_client()
    with cl.session_transaction() as sess:
        sess['_user_id'] = str(user.id)
        sess['_fresh'] = True
    return cl


@pytest.mark.parametrize('url', [
    '/uk/camera-traps/api/data-preview?start_date=2020-01-01&end_date=2026-12-31',
    '/uk/camera-traps/api/data-download?start_date=2020-01-01&end_date=2026-12-31',
    '/uk/camera-traps/api/data-download-camtrap-dp?start_date=2020-01-01&end_date=2026-12-31',
])
def test_export_routes_refuse_without_institutions(app, db_session, analyst_without_export, url):
    with patch('app.camera_traps.routes.get_ct_occurrence_data') as data, \
         patch('app.camera_traps.camtrap_dp.fetch_and_build') as build:
        resp = _client(app, analyst_without_export).get(url)
    assert resp.status_code == 403
    data.assert_not_called()
    build.assert_not_called()


def test_withheld_rights_also_refuse(app, db_session, make_user, monkeypatch):
    """Export flag present, but the agreement is unsigned: refused."""
    from app.docs.models import DocTopic, DocPage, DocPageTranslation, DocRevision
    from app.models import Institution, UserInstitution
    monkeypatch.setitem(app.config, 'AGREEMENTS_ENFORCED', True)
    monkeypatch.setitem(app.config, 'AGREEMENTS_PUBLIC_OWNERS', {'ct': set(), 'pam': set()})
    topic = DocTopic(code='general', name_uk='Загальне', position=0)
    db_session.add(topic)
    db_session.flush()
    page = DocPage(slug='data-user-agreement', topic_id=topic.id, published=True)
    db_session.add(page)
    db_session.flush()
    db_session.add(DocPageTranslation(page_id=page.id, lang='uk', title='t', body='b'))
    db_session.add(DocRevision(page_id=page.id, page_slug=page.slug, lang='uk',
                               action='create', title='t', body='b'))
    inst = Institution(name_uk='Парк', code='P')
    db_session.add(inst)
    db_session.commit()
    user = make_user('unsigned', roles=('analyst',))
    user.institution_links.append(UserInstitution(institution_id=inst.id, can_view_ct=True,
                                                  can_export_ct=True))
    db_session.commit()
    cl = _client(app, user)
    with patch('app.camera_traps.routes.get_ct_occurrence_data') as data:
        resp = cl.get('/uk/camera-traps/api/data-download?start_date=2020-01-01&end_date=2026-12-31')
    # Since 2026-12-14 the analyst role itself waits for the data agreement, so
    # role_required refuses (redirect) before the export check (403).
    assert resp.status_code in (302, 403)
    data.assert_not_called()
    g.pop('_login_user', None)
    assert cl.get('/uk/camera-traps/data-export').status_code in (302, 403)


def test_admin_still_exports(app, db_session, make_user):
    admin = make_user('adm', roles=('admin',))
    with patch('app.camera_traps.routes.get_ct_occurrence_data',
               return_value={'data': [], 'total_count': 0}) as data:
        resp = _client(app, admin).get(
            '/uk/camera-traps/api/data-preview?start_date=2020-01-01&end_date=2026-12-31')
    assert resp.status_code == 200
    assert data.call_args[0][0]['institution_ids'] is None


def _captured_sql(filters):
    """Run get_ct_occurrence_data against a fake engine and return the SQL text."""
    from app.camera_traps import data_export
    seen = []
    conn = MagicMock()

    def _exec(stmt, params=None):
        seen.append(str(stmt))
        res = MagicMock()
        res.fetchall.return_value = []
        res.scalar.return_value = 0
        res.mappings.return_value.all.return_value = []
        res.__iter__ = lambda self: iter([])
        return res
    conn.execute.side_effect = _exec
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    with patch.object(data_export, 'get_ct_engine', return_value=engine):
        try:
            data_export.get_ct_occurrence_data(filters, limit=5)
        except Exception:
            pass  # only the generated SQL matters here
    return '\n'.join(seen)


BASE = {'start_date': '2020-01-01', 'end_date': '2026-12-31', 'export_mode': 'consensus',
        'filter_type': 'all', 'aggregation': 'none'}


def test_data_layer_empty_list_means_no_rows(app):
    sql = _captured_sql(dict(BASE, institution_ids=[]))
    assert 'AND FALSE' in sql


def test_data_layer_none_and_ids(app):
    assert 'AND FALSE' not in _captured_sql(dict(BASE, institution_ids=None))
    sql = _captured_sql(dict(BASE, institution_ids=[3]))
    assert 'export_inst_ids' in sql and 'AND FALSE' not in sql


def test_species_dynamics_global_without_institutions_counts_public_only(
        app, client, ct_session, make_ct_species, make_ct_location):
    """Seasonal chart, global scope, anonymous: private locations must not count."""
    from app.camera_traps.models import LocationMonthlyActivity, SpeciesYearlyTrend
    bind = ct_session.get_bind()
    LocationMonthlyActivity.__table__.create(bind=bind, checkfirst=True)
    SpeciesYearlyTrend.__table__.create(bind=bind, checkfirst=True)
    sp = make_ct_species()
    public = make_ct_location('Pub', visibility_level=0)
    private = make_ct_location('Priv', visibility_level=1)
    for loc, n in ((public, 3), (private, 40)):
        ct_session.add(LocationMonthlyActivity(species_id=sp.id, location_id=loc.id,
                                               year=2025, month=5, detection_count=n,
                                               trap_days=10))
    ct_session.commit()
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'):
        resp = client.get(f'/uk/camera-traps/api/stats/species-dynamics?species_id={sp.id}'
                          '&start_year=2025&end_year=2025&scope_type=global')
    assert resp.status_code == 200
    counts = [r['count'] for r in resp.get_json()['seasonal_activity']]
    assert counts == [3]


def _pam_yearly_sql(client, query='start_year=2020&end_year=2024'):
    conn = MagicMock()
    seen = []

    def _ex(stmt, params=None):
        seen.append((str(stmt), dict(params or {})))
        res = MagicMock()
        res.mappings.return_value.fetchall.return_value = []
        return res
    conn.execute.side_effect = _ex
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = client.get(f'/uk/api/pam/yearly-trends-table?{query}')
    assert resp.status_code == 200
    return seen


def test_pam_yearly_table_anonymous_public_only_no_restricted_species(client):
    """The comparison table had no access check: private locations and bats leaked."""
    seen = _pam_yearly_sql(client, 'start_year=2020&end_year=2024&institution_id=5')
    assert seen, 'no query ran'
    for sql, params in seen:
        assert 'l.visibility_level = 0' in sql
        assert 'user_inst_ids' not in params
        assert params.get('selected_inst_id') == [5]
    det_sql, det_params = seen[-1]
    assert 's.required_role IS NULL OR s.required_role = ANY(:roles)' in det_sql
    assert det_params['roles'] == []


def test_pam_yearly_table_admin_unrestricted(app, db_session, make_user):
    admin = make_user('adm2', roles=('admin',))
    seen = _pam_yearly_sql(_client(app, admin))
    for sql, _params in seen:
        assert 'visibility_level' not in sql
        assert 'required_role' not in sql


# ── Hub card (2026-12-14): shown only with something to export, as on the PAM hub ──

_EXPORT_HREF = '/uk/camera-traps/data-export'


def _hub(app, user):
    with patch('app.camera_traps.routes.ct_access.manages_any', return_value=False):
        return _client(app, user).get('/uk/camera-traps/').get_data(as_text=True)


def test_hub_hides_export_card_without_export_institutions(app, db_session,
                                                          analyst_without_export):
    assert _EXPORT_HREF not in _hub(app, analyst_without_export)


def test_hub_shows_export_card_with_export_institution(app, db_session, make_user):
    from app.models import Institution, UserInstitution
    user = make_user('withexport', roles=('analyst',))
    inst = Institution(name_uk='Установа експорту', code='T-EXP')
    db_session.add(inst)
    db_session.flush()
    user.institution_links.append(UserInstitution(
        institution_id=inst.id, can_view_ct=True, can_export_ct=True))
    db_session.commit()
    assert _EXPORT_HREF in _hub(app, user)


def test_hub_shows_export_card_for_admin(app, db_session, make_user):
    assert _EXPORT_HREF in _hub(app, make_user('adm3', roles=('admin',)))


# ── PAM Excel exports on the species pages need PAM export rights (2026-12-14) ──

@pytest.mark.parametrize('url', [
    '/uk/api/pam/export-detailed-data?species=Parus%20major',
    '/uk/pam/evaluation/export-species/1',
])
def test_pam_excel_exports_refuse_without_export_rights(app, db_session, make_user, url):
    verifier = make_user('pamver', roles=('pam_verifier',))
    manager = make_user('pammgr', roles=('manager',))
    for user in (verifier, manager):
        assert _client(app, user).get(url).status_code == 403


def test_pam_excel_buttons_follow_export_rights(app, db_session, make_user):
    from app.models import Institution, UserInstitution
    plain = make_user('pamplain', roles=('manager',))
    exporter = make_user('pamexp', roles=('analyst',))
    inst = Institution(name_uk='Установа PAM', code='T-PAMX')
    db_session.add(inst)
    db_session.flush()
    exporter.institution_links.append(UserInstitution(
        institution_id=inst.id, can_view_pam=True, can_export_pam=True))
    db_session.commit()
    conn = MagicMock()
    conn.execute.return_value.fetchall.return_value = []
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn, create=True), \
         patch('app.pam.utils.get_pam_db_connection', return_value=conn), \
         patch('app.pam.utils.get_available_species',
               return_value=[{'id': 1, 'name': 'Parus major', 'scientific_name': 'Parus major'}]):
        assert 'id="export-data-btn"' not in _client(app, plain).get(
            '/uk/pam/pam_detailed').get_data(as_text=True)
        assert 'id="export-data-btn"' in _client(app, exporter).get(
            '/uk/pam/pam_detailed').get_data(as_text=True)
