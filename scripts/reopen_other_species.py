# SPDX-License-Identifier: AGPL-3.0-only
"""
Send completed series whose accepted species include "Other species" back to
the identification queue.

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.reopen_other_species            # Windows
    venv/bin/python -m scripts.reopen_other_species --apply        # Linux

Since 2026-11-29 a series does not close while "Інший вид" (-2) is among its
accepted species (consensus.other_species_accepted): people should agree on a
general category (Bird, Mammal, ...) instead. Series closed under the old rule
are reopened here with utils.reopen_observation: status of the series and its
photos back to 'pending', the AI correctness flag cleared. Votes are kept.
Archived series are NOT touched: their photos are gone.

The nightly cleanup already skips these series (background_tasks.
_kept_by_consensus_ids), so there is no hurry between deploy and --apply.
"""
import sys

from sqlalchemy import text

from app import create_app
from app.camera_traps.consensus import OTHER_SPECIES_ID, consensus_ctes
from app.camera_traps.database import get_ct_session, close_ct_session
from app.camera_traps.utils import reopen_observation


def main():
    apply = '--apply' in sys.argv
    app = create_app()
    with app.app_context():
        session = get_ct_session()
        try:
            port = session.execute(text('SELECT inet_server_port()')).scalar()
            print(f"ct_db on server port {port} ({'SANDBOX' if port == 5544 else 'PRODUCTION'})")
            rows = session.execute(text(
                "WITH " + consensus_ctes(
                    """FROM identifications i JOIN photos p ON i.photo_id = p.id
                       JOIN observations o ON o.id = p.observation_id
                       WHERE o.status = 'completed'""") + """
                SELECT DISTINCT rc.observation_id, rc.voters, o.photo_count
                FROM RankedConsensus rc JOIN observations o ON o.id = rc.observation_id
                WHERE rc.species_id = :sp AND rc.accepted
                ORDER BY rc.observation_id"""),
                {'sp': OTHER_SPECIES_ID}).fetchall()
            print(f'Completed series with "Other species" accepted: {len(rows)} '
                  f'({sum(r[2] or 0 for r in rows)} photos)')
            for obs_id, voters, photos in rows[:50]:
                print(f'   series {obs_id}: {voters} verifiers, {photos} photos')
            if len(rows) > 50:
                print(f'   ... and {len(rows) - 50} more')
            if not apply:
                print('\nDRY RUN: nothing changed. Add --apply to reopen them.')
                session.rollback()
                return
            for obs_id, _voters, _photos in rows:
                reopen_observation(obs_id, db_session=session)
            session.commit()
            print(f'\nReopened {len(rows)} series.')
        finally:
            close_ct_session()


if __name__ == '__main__':
    main()
