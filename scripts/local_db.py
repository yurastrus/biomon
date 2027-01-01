# SPDX-License-Identifier: AGPL-3.0-only
"""Run biomon on the LOCAL copy of the databases (WSL, port 5432), never on production.

The .env of a developer machine points at production through an SSH tunnel
(localhost:5433). This launcher takes the same users and passwords (they came with the
roles dump), swaps the address, and refuses to start unless every connection lands in the
local cluster (cluster_name = biomon-local-restore). E-mail and messengers are switched off.

    venv/Scripts/python scripts/local_db.py                       # site on http://localhost:5002
    venv/Scripts/python scripts/local_db.py scripts.some_module --apply   # a script or migration
    venv/Scripts/python scripts/local_db.py flask db upgrade      # any flask command

How to make or refresh the copy: scripts/restore_test/README.md
"""
import atexit
import os
import runpy
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLUSTER = 'biomon-local-restore'
PORT = 5432
DB_VARS = ('DATABASE_URL', 'CT_DATABASE_URL', 'PAM_DATABASE_URL', 'GEODATA_DATABASE_URI', 'SDM_DATABASE_URL')
SILENCED = ('MAIL_SERVER', 'MAIL_USERNAME', 'MAIL_PASSWORD', 'TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID',
            'DISCORD_WEBHOOK_SERVER', 'DISCORD_WEBHOOK_BIOMON')


def wake_cluster():
    """WSL stops when nobody uses it, so hold it open for as long as this process lives."""
    import psycopg2
    holder = subprocess.Popen(['wsl', '-d', 'Ubuntu-24.04', '--', 'sleep', 'infinity'],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(holder.terminate)
    for _ in range(30):
        try:
            psycopg2.connect(host='127.0.0.1', port=PORT, user='nobody', dbname='postgres', connect_timeout=2)
        except psycopg2.OperationalError as error:
            if 'password' in str(error) or 'authentication' in str(error):
                return                      # the server answers
        time.sleep(1)
    sys.exit(f'The local PostgreSQL does not answer on port {PORT}')


def use_local_databases():
    """Point this process at the local cluster. Call before importing config or app."""
    import psycopg2
    from dotenv import dotenv_values
    from sqlalchemy.engine import make_url

    if 'config' in sys.modules or 'app' in sys.modules:
        sys.exit('REFUSING: the app is already imported with other settings')
    wake_cluster()
    env = dotenv_values(os.path.join(ROOT, '.env'))
    for var in DB_VARS:
        if not env.get(var):
            sys.exit(f'REFUSING: {var} is missing in .env')
        url = make_url(env[var]).set(host='127.0.0.1', port=PORT)
        conn = psycopg2.connect(host='127.0.0.1', port=PORT, dbname=url.database,
                                user=url.username, password=url.password, connect_timeout=5)
        with conn, conn.cursor() as cur:
            cur.execute('SHOW cluster_name')
            name = cur.fetchone()[0]
        conn.close()
        if name != CLUSTER:
            sys.exit(f'REFUSING: {var} reached cluster "{name}", not the local copy')
        # load_dotenv() in config.py does not override variables that are already set
        os.environ[var] = url.render_as_string(hide_password=False)
    for var in SILENCED:
        os.environ[var] = ''
    os.environ['AI_RUNNER_ENABLED'] = 'false'
    os.environ['SITE_URL'] = 'http://localhost:5002'
    print(f'databases: LOCAL copy ({CLUSTER}, port {PORT})', flush=True)


if __name__ == '__main__':
    sys.path[0] = ROOT
    os.chdir(ROOT)
    use_local_databases()
    args = sys.argv[1:]
    if not args:
        from app import create_app
        create_app().run(port=5002, use_reloader=False)
    else:
        sys.argv = args
        runpy.run_module(args[0], run_name='__main__', alter_sys=True)
