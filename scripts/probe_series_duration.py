"""Read-only probe: how long do CT series last (first to last frame)?

Splits closed series (completed/archived) by the consensus primary species:
  animal - a real species (id > 0) or a wild animal group (bird, mustelid...)
  empty  - consensus 'empty' (-1)
Humans, vehicles, domestic animals, 'other' and 'not identifiable' are left out.
Frames with the 1900 placeholder time (no EXIF) are ignored.

    venv/Scripts/python -m scripts.probe_series_duration [--institution-id 6] [--year 2025]
"""
import argparse
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.camera_traps.consensus import consensus_ctes

# Generic negative ids that are still wild animals.
ANIMAL_GROUP_IDS = [-30, -29, -28, -27, -25, -24, -23, -22, -21, -20, -18,
                    -17, -16, -15, -14, -13, -12, -9, -8]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--institution-id', type=int)
    ap.add_argument('--year', type=int)
    a = ap.parse_args()

    load_dotenv('.env')
    eng = create_engine(os.environ.get('CT_DATABASE_URI') or os.environ['CT_DATABASE_URL'])

    scope = ["o.status IN ('completed', 'archived')"]
    params = {'groups': ANIMAL_GROUP_IDS}
    if a.institution_id:
        scope.append("EXISTS (SELECT 1 FROM location_institutions li "
                     "WHERE li.location_id = o.location_id AND li.institution_id = :inst)")
        params['inst'] = a.institution_id
    if a.year:
        scope.append("DATE_PART('year', o.series_start_time) = :yr")
        params['yr'] = a.year

    sql = f"""
    WITH Scoped AS (
        SELECT o.id AS observation_id FROM observations o
        JOIN locations l ON l.id = o.location_id
        WHERE l.is_valid IS NOT FALSE AND {' AND '.join(scope)}
    ),
    {consensus_ctes('''FROM identifications i JOIN photos p ON i.photo_id = p.id
                       JOIN Scoped s ON s.observation_id = p.observation_id''',
                    'vote_count DESC, max_quantity DESC, species_id')},
    Dur AS (
        SELECT p.observation_id,
               EXTRACT(EPOCH FROM MAX(p.captured_at) - MIN(p.captured_at)) AS sec,
               COUNT(*) AS n_photos
        FROM photos p JOIN Scoped s ON s.observation_id = p.observation_id
        WHERE p.captured_at > '1901-01-01'
        GROUP BY p.observation_id
    ),
    Cls AS (
        SELECT d.*, CASE WHEN rc.species_id = -1 THEN 'empty'
                         WHEN rc.species_id > 0 OR rc.species_id = ANY(:groups) THEN 'animal'
                    END AS kind
        FROM Dur d JOIN RankedConsensus rc
          ON rc.observation_id = d.observation_id AND rc.rn = 1
    )
    SELECT kind, COUNT(*) n,
           ROUND(AVG(sec)::numeric, 1) mean_s,
           PERCENTILE_CONT(ARRAY[0.25, 0.5, 0.75, 0.9, 0.95, 0.99])
               WITHIN GROUP (ORDER BY sec) pct,
           MAX(sec) max_s,
           ROUND(100.0 * AVG((sec = 0)::int), 1) pct_zero,
           ROUND(100.0 * AVG((sec > 60)::int), 1) pct_gt_1min,
           ROUND(100.0 * AVG((sec > 300)::int), 1) pct_gt_5min,
           ROUND(100.0 * AVG((sec > 1800)::int), 1) pct_gt_30min,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY n_photos) med_photos,
           ROUND(AVG(n_photos)::numeric, 1) mean_photos
    FROM Cls WHERE kind IS NOT NULL GROUP BY kind ORDER BY kind
    """
    with eng.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        for r in c.execute(text(sql), params).mappings():
            p = [round(x) for x in r['pct']]
            print(f"{r['kind']}: n={r['n']}, mean={r['mean_s']} s, "
                  f"p25/50/75/90/95/99 = {p} s, max={int(r['max_s'])} s, "
                  f"0 s: {r['pct_zero']}%, >1 min: {r['pct_gt_1min']}%, "
                  f">5 min: {r['pct_gt_5min']}%, >30 min: {r['pct_gt_30min']}%, "
                  f"photos median {r['med_photos']}, mean {r['mean_photos']}")


if __name__ == '__main__':
    main()
