"""Fill missing taxonomy (kingdom..genus) in pam_db.species.

Usage: python -m scripts.fill_pam_species_taxonomy [--apply]
Dry run by default. Only empty cells are filled, existing values never change.
Order of sources, so new rows agree with the ones already in the table:
  1. genus already in the table -> its family, order, class...
  2. otherwise GBIF species/match gives the family; if that family is already in
     the table, its order is used (the table keeps e.g. hawks in Falconiformes)
  3. otherwise everything from GBIF.
establishment_means is not touched: status in Ukraine is not taxonomy.
"""
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

RANKS = ["kingdom", "phylum", "class", "order_rank", "family", "genus"]
GBIF = "https://api.gbif.org/v1/species/match"


def gbif(name):
    r = requests.get(GBIF, params={"name": name, "kingdom": "Animalia"}, timeout=30)
    r.raise_for_status()
    return r.json()


def majority(rows, key):
    """{key value: Counter of (kingdom, phylum, class, order, family)}"""
    out = defaultdict(Counter)
    for r in rows:
        if r[key] and r["order_rank"]:
            out[r[key]][tuple(r[k] for k in RANKS[:5])] += 1
    return out


def main():
    load_dotenv()
    apply = "--apply" in sys.argv
    eng = create_engine(os.environ["PAM_DATABASE_URL"])
    cols = ", ".join(f'"{k}"' for k in RANKS)
    with eng.connect() as c:
        rows = [dict(r) for r in c.execute(text(
            f"select species_id, scientific_name, {cols} from species order by 2")).mappings()]
    by_genus, by_family = majority(rows, "genus"), majority(rows, "family")
    for label, d in (("genus", by_genus), ("family", by_family)):
        for k, v in d.items():
            if len(v) > 1:
                print(f"! {label} {k} is inconsistent in the table: {dict(v)}")

    todo = [r for r in rows if not all(r[k] for k in RANKS)]
    ask = [r["scientific_name"] for r in todo if r["scientific_name"].split()[0] not in by_genus]
    with ThreadPoolExecutor(6) as pool:
        matches = dict(zip(ask, pool.map(gbif, ask)))
    plan, problems = [], []
    for r in todo:
        genus = r["scientific_name"].split()[0]
        if genus in by_genus:
            tax, src = by_genus[genus].most_common(1)[0][0], "table:genus"
        else:
            m = matches[r["scientific_name"]]
            fam = m.get("family")
            if not fam or m.get("matchType") not in ("EXACT", "HIGHERRANK"):
                problems.append((r["scientific_name"], m.get("matchType"), fam))
                continue
            if fam in by_family:
                tax, src = by_family[fam].most_common(1)[0][0], "table:family"
            else:
                tax = ("Animalia", "Chordata", m.get("class"), m.get("order"), fam)
                src = "gbif"
            src += f" {m['matchType']} {m.get('order')}"
        new = dict(zip(RANKS, tax + (genus,)))
        plan.append((r["species_id"], new))
        print(f"{r['scientific_name']:28} {new['class']} {new['order_rank']} {new['family']}  [{src}]")
    print("to fill:", len(plan), "problems:", problems)

    if apply:
        sets = ", ".join(f"\"{k}\" = coalesce(nullif(trim(\"{k}\"), ''), :{k})" for k in RANKS)
        with eng.begin() as c:
            for sid, new in plan:
                c.execute(text(f"update species set {sets} where species_id = :sid"), {**new, "sid": sid})
        print("applied:", len(plan))


if __name__ == "__main__":
    main()
