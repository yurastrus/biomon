# SPDX-License-Identifier: AGPL-3.0-only
"""
Give every PAM location its own ecoregion (2026-12-16).

Creates pam_db.ecoregions + locations.ecoregion_code
(app/pam/migrations/0014_location_ecoregions.sql) and fills the column once
from the home region of each location's institutions
(host ``institutions.ecoregion_uk``). Only locations whose column is still
NULL are touched, so a rerun never undoes a region changed by hand on
/pam/manage-locations. A location whose institutions name two different
regions is left empty and listed: decide it on the page.

Run from the project root:
    venv/Scripts/python -m scripts.init_pam_location_ecoregions            # dry run
    venv/Scripts/python -m scripts.init_pam_location_ecoregions --apply    # Windows (tunnel 5433)
    venv/bin/python -m scripts.init_pam_location_ecoregions --apply        # Linux / prod

Apply BEFORE deploying the code: the PAM pages read locations.ecoregion_code.
Additive and idempotent; the old code ignores the new table and column.
"""
import argparse
import os
from collections import defaultdict

from app import create_app
from app.models import Institution
from app.pam.ecoregions import plan_backfill
from app.pam.utils import get_pam_engine

_SQL = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam',
                    'migrations', '0014_location_ecoregions.sql')

# The regions the migration seeds; used by the dry run, which creates nothing.
_SEEDED = {'Розточчя': 'roztochia', 'Мале Полісся': 'male_polissia', 'Полісся': 'polissia',
           'Карпати': 'carpathians', 'Степ': 'steppe'}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--apply', action='store_true', help='create the schema and fill the column')
    args = ap.parse_args()

    app = create_app()
    with app.app_context():
        institution_region = {i.id: i.ecoregion_uk for i in Institution.query.all()}
        names = {i.id: i.name_uk for i in Institution.query.all()}
        engine = get_pam_engine()
        print(f"pam_db: {engine.url!r}")

        with engine.begin() as conn:
            has_column = conn.exec_driver_sql("""
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'locations' AND column_name = 'ecoregion_code'""").fetchone()
            if args.apply:
                with open(os.path.abspath(_SQL), 'r', encoding='utf-8') as f:
                    body = f.read()
                # The file carries its own BEGIN/COMMIT for psql; here the
                # surrounding transaction is the one that counts.
                body = body.replace('BEGIN;', '').replace('COMMIT;', '')
                conn.exec_driver_sql(body)
                has_column = True

            if has_column:
                code_by_name = {r.name_uk: r.code for r in conn.exec_driver_sql(
                    "SELECT code, name_uk FROM ecoregions").fetchall()}
                rows = conn.exec_driver_sql("""
                    SELECT l.location_id, l.location_name, li.institution_id
                    FROM locations l LEFT JOIN location_institutions li USING (location_id)
                    WHERE l.ecoregion_code IS NULL""").fetchall()
            else:
                code_by_name = dict(_SEEDED)
                rows = conn.exec_driver_sql("""
                    SELECT l.location_id, l.location_name, li.institution_id
                    FROM locations l LEFT JOIN location_institutions li USING (location_id)""").fetchall()

            loc_insts, loc_names = defaultdict(list), {}
            for r in rows:
                loc_names[r.location_id] = r.location_name
                loc_insts[r.location_id]
                if r.institution_id is not None:
                    loc_insts[r.location_id].append(r.institution_id)

            plan = plan_backfill(dict(loc_insts), institution_region, code_by_name)

            if args.apply and plan.assign:
                conn.exec_driver_sql("""
                    UPDATE locations l SET ecoregion_code = v.code
                    FROM unnest(%(ids)s::int[], %(codes)s::text[]) AS v(location_id, code)
                    WHERE l.location_id = v.location_id AND l.ecoregion_code IS NULL""",
                    {'ids': list(plan.assign), 'codes': list(plan.assign.values())})

            totals = conn.exec_driver_sql("""
                SELECT COALESCE(ecoregion_code, '(none)') AS code, COUNT(*) AS n
                FROM locations GROUP BY 1 ORDER BY 1""").fetchall() if has_column else []

        counts = defaultdict(int)
        for code in plan.assign.values():
            counts[code] += 1
        verb = 'Filled' if args.apply else 'Would fill'
        print(f"Locations without a region: {len(loc_insts)}")
        print(f"{verb}: {len(plan.assign)}  " + ', '.join(f"{c} {n}" for c, n in sorted(counts.items())))
        if plan.conflicts:
            print(f"Left empty, institutions in different regions ({len(plan.conflicts)}):")
            for lid, regions in plan.conflicts.items():
                insts = ', '.join(names.get(i, str(i)) for i in loc_insts[lid])
                print(f"  {lid} {loc_names[lid]}: {' / '.join(regions)} ({insts})")
        if plan.no_region:
            print(f"Left empty, no institution region ({len(plan.no_region)}): "
                  + ', '.join(f"{lid} {loc_names[lid]}" for lid in plan.no_region))
        if plan.unknown_names:
            print(f"Institution regions missing from ecoregions (add a row, rerun): "
                  f"{', '.join(sorted(plan.unknown_names))}")
        if totals:
            print("Locations per region now: " + ', '.join(f"{t.code} {t.n}" for t in totals))
        if not args.apply:
            print("Dry run: nothing written. Rerun with --apply.")


if __name__ == '__main__':
    main()
