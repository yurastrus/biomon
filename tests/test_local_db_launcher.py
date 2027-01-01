# SPDX-License-Identifier: AGPL-3.0-only
"""scripts/local_db.py must never let the app reach anything but the local cluster."""
import importlib.util
import os
import sys
from unittest.mock import MagicMock

import pytest

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts', 'local_db.py')


@pytest.fixture
def launcher(monkeypatch):
    spec = importlib.util.spec_from_file_location('local_db_under_test', PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'wake_cluster', lambda: None)
    monkeypatch.setattr(module.os, 'environ', dict(os.environ))
    for name in ('app', 'config'):
        monkeypatch.delitem(sys.modules, name, raising=False)
    env = {var: f'postgresql://u:p%40ss@localhost:5433/{var.lower()}' for var in module.DB_VARS}
    monkeypatch.setattr('dotenv.dotenv_values', lambda path: env)
    return module


def _cluster(monkeypatch, name):
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = (name,)
    connect = MagicMock(return_value=conn)
    monkeypatch.setattr('psycopg2.connect', connect)
    return connect


def test_addresses_are_swapped_and_mail_is_off(launcher, monkeypatch):
    connect = _cluster(monkeypatch, launcher.CLUSTER)
    launcher.use_local_databases()
    assert all(c.kwargs['port'] == 5432 and c.kwargs['password'] == 'p@ss' for c in connect.call_args_list)
    for var in launcher.DB_VARS:
        assert '@127.0.0.1:5432/' in launcher.os.environ[var]
    assert all(launcher.os.environ[var] == '' for var in launcher.SILENCED)


def test_other_cluster_is_refused(launcher, monkeypatch):
    _cluster(monkeypatch, '16/main')
    with pytest.raises(SystemExit, match='REFUSING'):
        launcher.use_local_databases()


def test_refused_after_the_app_was_imported(launcher, monkeypatch):
    _cluster(monkeypatch, launcher.CLUSTER)
    monkeypatch.setitem(sys.modules, 'config', MagicMock())
    with pytest.raises(SystemExit, match='already imported'):
        launcher.use_local_databases()
