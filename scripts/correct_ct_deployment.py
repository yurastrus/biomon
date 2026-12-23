# SPDX-License-Identifier: AGPL-3.0-only
"""
Set one yes/no QC flag of a CT deployment in the DB as our own correction: it goes to
deployment_corrections, so refresh_ct_deployments keeps it. Excel is not touched.

    venv/Scripts/python -m scripts.correct_ct_deployment "<deployment name>" qc_xxx true|false "<reason>" [--apply]
Dry run by default. Reads CT_DATABASE_URL (PROD).
"""
import os
import sys

import sqlalchemy as sa
from dotenv import load_dotenv

args = [a for a in sys.argv[1:] if a != '--apply']
name, field, value, reason = args
assert field.startswith('qc_') and field.replace('_', '').isalnum() and value in ('true', 'false')
load_dotenv()
with sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\"")).connect() as c:
    dep, old = c.execute(sa.text(f'select id, {field} from deployments where name = :n'), {'n': name}).one()
    assert isinstance(old, bool)
    new = value == 'true'
    c.execute(sa.text("""insert into deployment_corrections (deployment_id, field, value, excel_value, reason) values (:d, :f, :v, :x, :r)
        on conflict (deployment_id, field) do update set value = excluded.value, reason = excluded.reason"""),
              {'d': dep, 'f': field, 'v': str(new), 'x': str(old), 'r': reason})
    c.execute(sa.text(f'update deployments set {field} = :v where id = :d'), {'v': new, 'd': dep})
    print(name, field, old, '->', new)
    if '--apply' in sys.argv:
        c.commit()
        print('APPLIED')
    else:
        c.rollback()
        print('DRY RUN')
