"""Fill missing Ukrainian names in pam_db.species from an Excel list.

Usage: python -m scripts.fill_pam_species_uk_names "<xlsx>" [--apply]
Matches species.scientific_name (latin) to sci_name; uses REVISED_ALTERNATE_COM_NAME.
Only fills empty name_ua; never overwrites. Dry run by default.
"""
import os, sys
import openpyxl
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
path = sys.argv[1]
apply = "--apply" in sys.argv
ws = openpyxl.load_workbook(path, read_only=True).active
rows = ws.iter_rows(values_only=True)
hdr = next(rows)
ci, cn = hdr.index("sci_name"), hdr.index("REVISED_ALTERNATE_COM_NAME")
uk = {}
for r in rows:
    if r[ci] and r[cn]:
        uk.setdefault(str(r[ci]).strip().lower(), str(r[cn]).strip())

eng = create_engine(os.environ["PAM_DATABASE_URL"])
with eng.begin() as c:
    cols = [r[0] for r in c.execute(text("select column_name from information_schema.columns where table_name='species' order by ordinal_position"))]
    print("columns:", cols)
    lat = next(x for x in ("scientific_name", "latin_name", "name_lat", "sci_name") if x in cols)
    ua = next(x for x in ("name_ua", "name_uk", "common_name_uk", "ukrainian_name") if x in cols)
    miss = c.execute(text(f"select species_id,{lat} from species where {ua} is null or trim({ua})=''")).fetchall()
    print("missing:", len(miss))
    hit, nohit = [], []
    for i, l in miss:
        n = uk.get((l or "").strip().lower())
        (hit if n else nohit).append((i, l, n))
    print("matched:", len(hit), "unmatched:", len(nohit))
    for h in hit: print("  +", h)
    for h in nohit: print("  -", h[:2])
    if apply:
        for i, l, n in hit:
            c.execute(text(f"update species set {ua}=:n where species_id=:i and ({ua} is null or trim({ua})='')"), {"n": n, "i": i})
        print("applied", len(hit))
