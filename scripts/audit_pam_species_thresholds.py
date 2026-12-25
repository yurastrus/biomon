# SPDX-License-Identifier: AGPL-3.0-only
"""Species at audio_min_confidence 0.1: detections and human verdicts (read only).

    python -m scripts.audit_pam_species_thresholds [out.csv]

A segment counts as yes/no by the majority of its yes/no votes; ties count as neither.
Only segments with a yes/no vote are counted. ``yes90`` / ``n90``: the same among
segments with confidence >= 0.9.
"""
import csv
import os
import sys

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

SQL = """
WITH d AS (
    SELECT species_id, count(*) AS det, count(*) FILTER (WHERE confidence >= 0.5) AS det50,
           count(*) FILTER (WHERE confidence >= 0.9) AS det90
    FROM detections GROUP BY 1),
seg AS (
    SELECT s.id, s.species_id, s.confidence_level AS conf,
           count(*) FILTER (WHERE v.verification_result = 1) AS y,
           count(*) FILTER (WHERE v.verification_result = 0) AS n
    FROM segments s JOIN segment_verifications v ON v.segment_id = s.id GROUP BY 1, 2, 3),
v AS (
    SELECT species_id, count(*) FILTER (WHERE y > n) AS yes, count(*) FILTER (WHERE n > y) AS no,
           count(*) FILTER (WHERE y > n AND conf >= 0.9) AS yes90,
           count(*) FILTER (WHERE y <> n AND conf >= 0.9) AS n90
    FROM seg GROUP BY 1)
SELECT sp.species_id, sp.scientific_name, sp.common_name_uk, sp.audio_min_confidence AS thr,
       sp.establishment_means, sp.redbook2021, sp."class",
       coalesce(d.det, 0) AS det, coalesce(d.det50, 0) AS det50, coalesce(d.det90, 0) AS det90,
       coalesce(v.yes, 0) AS yes, coalesce(v.no, 0) AS no, coalesce(v.yes90, 0) AS yes90, coalesce(v.n90, 0) AS n90
FROM species sp LEFT JOIN d USING (species_id) LEFT JOIN v USING (species_id)
WHERE sp.audio_min_confidence < 0.9 ORDER BY det
"""


def main():
    load_dotenv()
    with create_engine(os.environ['PAM_DATABASE_URL']).connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        rows = [dict(r) for r in c.execute(text(SQL)).mappings()]
    if len(sys.argv) > 1:
        with open(sys.argv[1], 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    for r in rows:
        print('|'.join(str(v) for k, v in r.items() if k not in ('species_id', 'thr')))


if __name__ == '__main__':
    main()
