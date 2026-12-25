"""Correct known taxonomy errors in pam_db.species (2026-12-25).

Usage: python -m scripts.fix_pam_species_taxonomy_errors [--apply]
Dry run by default (runs the updates, then rolls back). Idempotent.
"""
import os
import sys

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# (column, misspelled, correct)
TYPOS = [
    ("family", "Charadridae", "Charadriidae"),
    ("family", "Gruide", "Gruidae"),
    ("family", "Certhidae", "Certhiidae"),
    ("family", "Coracidae", "Coraciidae"),
    ("family", "Hirundidae", "Hirundinidae"),
    ("order_rank", "Upupiiformes", "Upupiformes"),
]
# species: (order, family)
PLACEMENT = {
    "Tetrax tetrax": ("Otidiformes", "Otididae"),
    "Remiz pendulinus": ("Passeriformes", "Remizidae"),
    "Plectrophenax nivalis": ("Passeriformes", "Calcariidae"),
    "Arenaria interpres": ("Charadriiformes", "Scolopacidae"),
}


def main():
    load_dotenv()
    with create_engine(os.environ["PAM_DATABASE_URL"]).connect() as c:
        for name, (order, family) in PLACEMENT.items():
            old = c.execute(text("select order_rank, family from species where scientific_name = :n"), {"n": name}).fetchall()
            n = c.execute(text("update species set order_rank = :o, family = :f where scientific_name = :n"),
                          {"o": order, "f": family, "n": name}).rowcount
            print(f"{name}: {old} -> {order}/{family} ({n} row)")
        for col, bad, good in TYPOS:
            ids = [r[0] for r in c.execute(text(
                f"update species set {col} = :g where {col} = :b returning scientific_name"), {"g": good, "b": bad})]
            print(f"{col} {bad} -> {good}: {len(ids)} {ids}")
        split = c.execute(text("select genus, count(distinct (order_rank, family)) from species group by 1 having count(distinct (order_rank, family)) > 1")).fetchall()
        fams = c.execute(text("select family, count(distinct order_rank) from species group by 1 having count(distinct order_rank) > 1")).fetchall()
        print("genera in two families:", split, "| families in two orders:", fams)
        if "--apply" in sys.argv:
            c.commit()
            print("applied")
        else:
            c.rollback()
            print("dry run, rolled back")


if __name__ == "__main__":
    main()
