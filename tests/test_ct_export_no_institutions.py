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
    """Export flag present, but the agreement is unsigned: the same 403."""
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
    assert resp.status_code == 403
    data.assert_not_called()
    g.pop('_login_user', None)
    page_html = cl.get('/uk/camera-traps/data-export').get_data(as_text=True)
    assert 'id="no-export-institutions"' in page_html
    assert '/uk/agreements/sign' in page_html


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
