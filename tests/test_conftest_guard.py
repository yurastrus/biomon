"""The test suite must never reach a real main database (incident of 2026-12-31)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from tests.conftest import _refuse_real_database


@pytest.mark.parametrize('url', ['postgresql://u:p@localhost:5433/x', 'sqlite:///app.db'])
def test_real_database_stops_the_run(url):
    with pytest.raises(pytest.exit.Exception):
        _refuse_real_database(make_url(url))


def test_memory_database_is_allowed():
    _refuse_real_database(make_url('sqlite:///:memory:'))


@pytest.mark.parametrize('operation', ['create_all', 'drop_all'])
def test_own_app_of_a_test_file_is_guarded_too(operation):
    from flask import Flask
    from flask_sqlalchemy import SQLAlchemy
    app, db = Flask('guard'), SQLAlchemy()
    app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://u:p@127.0.0.1:1/none'
    db.init_app(app)
    with app.app_context(), pytest.raises(pytest.exit.Exception):
        getattr(db, operation)()


def test_exported_address_is_overridden():
    """An address already in the shell is replaced; the fake one points nowhere."""
    env = {**os.environ, 'DATABASE_URL': 'postgresql://u:p@127.0.0.1:1/none'}
    code = "import tests.conftest, os; print(os.environ['DATABASE_URL'])"
    out = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True,
                         cwd=Path(__file__).resolve().parent.parent)
    assert out.stdout.strip() == 'sqlite:///:memory:', out.stderr
