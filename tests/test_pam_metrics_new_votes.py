"""Weekly refresh of the BirdNET accuracy metrics: only species with new votes."""
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text

from app.pam import analytics_job, pam_evaluation_utils as ev

DDL = """
CREATE TABLE species (species_id int PRIMARY KEY, scientific_name text,
                      common_name_uk text, common_name_en text);
CREATE TABLE segments (id serial PRIMARY KEY, species_id int, model_id int,
                       confidence_level float, selection_method text);
CREATE TABLE segment_verifications (id serial PRIMARY KEY, segment_id int, user_id int,
                       verification_result int, verified_at timestamp DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE evaluation (id serial PRIMARY KEY, species_id int NOT NULL, model_id int,
    precision_score float, precision_lower_ci float, precision_upper_ci float, total_samples int NOT NULL,
    calculation_version int, calculated_at timestamp DEFAULT CURRENT_TIMESTAMP,
    calculated_by_user_id int, is_current boolean,
    logistic_beta0 numeric, logistic_beta1 numeric, logistic_r_squared numeric,
    logistic_n_samples int, logistic_status text, logistic_calculated_at timestamp,
    p0_9_threshold numeric, p0_9_lower_ci numeric, p0_9_upper_ci numeric,
    p0_95_threshold numeric, p0_95_lower_ci numeric, p0_95_upper_ci numeric,
    p0_99_threshold numeric, p0_99_lower_ci numeric, p0_99_upper_ci numeric);
"""
# species: old votes, new votes, never calculated, too few, new votes only on priority segments
OLD, NEW, NEVER, FEW, PRIORITY = 1, 2, 3, 4, 5


@pytest.fixture(scope='module')
def engine(tmp_path_factory):
    pgserver = pytest.importorskip('pgserver')
    srv = pgserver.get_server(tmp_path_factory.mktemp('pg_metrics'), cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()


@pytest.fixture
def db(engine):
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
        c.execute(text(DDL))

        def segments(species, n, method, age):
            for i in range(n):
                sid = c.execute(text(
                    "INSERT INTO segments (species_id, model_id, confidence_level, selection_method) "
                    "VALUES (:s, 1, 0.9, :m) RETURNING id"), {'s': species, 'm': method}).scalar()
                c.execute(text(
                    "INSERT INTO segment_verifications (segment_id, user_id, verification_result, verified_at) "
                    "VALUES (:sid, 1, :r, LOCALTIMESTAMP - make_interval(days => :age))"),
                    {'sid': sid, 'r': int(i > 0), 'age': age})

        for sp in (OLD, NEW, NEVER, FEW, PRIORITY):
            c.execute(text("INSERT INTO species (species_id, scientific_name) VALUES (:s, :n)"),
                      {'s': sp, 'n': f'sp{sp}'})
        segments(OLD, 5, 'random', 30)
        segments(NEW, 5, 'random', 30)
        segments(NEW, 1, 'random', 1)
        segments(NEVER, 5, 'random', 30)
        segments(FEW, 4, 'random', 1)
        segments(PRIORITY, 5, 'random', 30)
        segments(PRIORITY, 3, 'priority', 1)
        for sp in (OLD, NEW, PRIORITY):
            c.execute(text("INSERT INTO evaluation (species_id, model_id, total_samples, is_current, calculated_at) "
                           "VALUES (:s, 1, 5, TRUE, LOCALTIMESTAMP - interval '7 days')"), {'s': sp})
    with patch.object(ev, 'get_pam_db_connection', side_effect=engine.connect), \
         patch.object(ev, 'calculate_logistic_regression', return_value={'status': 'calculated'}):
        yield engine


def current(engine):
    with engine.connect() as c:
        return {r.species_id: r for r in c.execute(text("SELECT * FROM evaluation WHERE is_current"))}


def test_only_species_with_new_votes(app, db):
    with app.app_context():
        result = ev.recalculate_all_metrics(None, only_new_votes=True)
        assert result['success']
        assert sorted(result['calculated_species']) == ['sp2', 'sp3']
        rows = current(db)
        assert set(rows) == {OLD, NEW, NEVER, PRIORITY}
        assert rows[NEW].total_samples == 6 and rows[NEW].calculated_by_user_id is None
        assert rows[OLD].total_samples == 5

        again = ev.recalculate_all_metrics(None, only_new_votes=True)
        assert again['success'] and again['calculated_count'] == 0


def test_changed_vote_counts_as_new(app, db):
    with db.begin() as c:
        c.execute(text("UPDATE segment_verifications SET verified_at = LOCALTIMESTAMP WHERE segment_id = 1"))
    with app.app_context():
        result = ev.recalculate_all_metrics(None, only_new_votes=True)
    assert 'sp1' in result['calculated_species']


def test_pair_without_metrics_keeps_its_current_row(app, db):
    with app.app_context(), patch.object(ev, 'calculate_species_metrics', return_value=None):
        result = ev.recalculate_all_metrics(None, only_new_votes=True)
    assert result['failed_count'] == 2
    assert set(current(db)) == {OLD, NEW, PRIORITY}


def test_admin_button_still_takes_every_species(app, db):
    with app.app_context():
        result = ev.recalculate_all_metrics(1)
    assert sorted(result['calculated_species']) == ['sp1', 'sp2', 'sp3', 'sp5']


@pytest.mark.parametrize('result, ok', [
    ({'success': True, 'calculated_count': 2, 'failed_count': 0}, True),
    ({'success': False, 'error': 'boom'}, False),
])
def test_job_reports_metric_failure(result, ok):
    with patch.object(ev, 'recalculate_all_metrics', return_value=result) as recalc:
        assert analytics_job.refresh_metrics() is ok
    recalc.assert_called_once_with(None, only_new_votes=True)
