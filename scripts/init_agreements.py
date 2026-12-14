# SPDX-License-Identifier: AGPL-3.0-only
"""
Agreements go live without taking anyone's rights away (2026-12).

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_agreements              # Windows, dry run
    venv/bin/python -m scripts.init_agreements --apply          # Linux, apply

What it does (idempotent):
    1. Checks that the tables of migration a1c4e7f20b13 exist (``flask db upgrade``
       creates them; this script does not).
    2. Grandfathers every right that exists today: for each person and each
       institution they hold rights in (or, for verifiers, that owns a public
       location in their module), one ``agreement_grandfathered`` row at the
       level the right needs ('volunteer' or 'data'). Needs already covered are
       skipped, so a re-run adds only what changed in between.
    3. Locks the docs pages holding the texts (terms-of-use, privacy-policy,
       volunteer-verifier-agreement, data-user-agreement) if they exist and are
       not locked yet, with a 'lock' entry in their history.

Order on deploy: git pull -> flask db upgrade -> import the texts (flask docs
import) -> THIS SCRIPT with --apply -> kill -HUP. If the new code ran before step 2, every current
right would wait for a signature (the rule is fail-closed for unknown rights).

Read-only on ct_db / pam_db (owners of public locations).
"""
import sys
from collections import Counter

from sqlalchemy import inspect

from app import create_app
from app.extensions import db

TABLES = ('agreement_signatures', 'agreement_grandfathered', 'agreement_invites')


def main():
    apply = '--apply' in sys.argv
    app = create_app()
    with app.app_context():
        from app.agreements import core
        from app.agreements.models import AgreementGrandfathered
        from app.docs.models import DocPage, DocRevision
        from app.models import User

        print(f"Main database: {db.engine.url.render_as_string(hide_password=True)}")
        missing = [t for t in TABLES if t not in inspect(db.engine).get_table_names()]
        if missing:
            print(f"Missing tables: {', '.join(missing)}. Run `flask db upgrade` first.")
            sys.exit(1)

        owners = {}
        for module in core.MODULES:
            owners[module] = core._query_public_owners(module)
            print(f"Owners of public locations in {module}: {sorted(owners[module])}")

        users = User.query.order_by(User.id).all()
        rows = core.grandfather_snapshot(users, owners)
        by_kind = Counter(kind for _u, _i, kind in rows)
        people = len({u for u, _i, _k in rows})
        print(f"\nUsers: {len(users)}; grandfathered rows to add: {len(rows)} "
              f"for {people} people ({dict(by_kind)})")
        names = {u.id: u.username for u in users}
        for user_id, inst_id, kind in rows[:40]:
            print(f"  {names.get(user_id, user_id):<20} inst={inst_id:<4} {kind}")
        if len(rows) > 40:
            print(f"  ... and {len(rows) - 40} more")

        pages = DocPage.query.filter(DocPage.slug.in_(
            [s for group in core.DOC_SLUGS.values() for s in group])).all()
        to_lock = [p for p in pages if not p.locked]
        print(f"\nAgreement pages on the site: {sorted(p.slug for p in pages) or 'none'}; "
              f"to lock: {sorted(p.slug for p in to_lock) or 'none'}")

        if not apply:
            print("\nDRY RUN. Run with --apply to write.")
            return

        for user_id, inst_id, kind in rows:
            db.session.add(AgreementGrandfathered(user_id=user_id, institution_id=inst_id,
                                                  kind=kind))
        for page in to_lock:
            page.locked = True
            db.session.add(DocRevision(page_id=page.id, page_slug=page.slug, action='lock',
                                       note='Agreement text: locked by scripts.init_agreements'))
        db.session.commit()
        print(f"\nApplied: {len(rows)} grandfathered rows, {len(to_lock)} pages locked.")


if __name__ == '__main__':
    main()
