# SPDX-License-Identifier: AGPL-3.0-only
"""
Territory centroids for camera locations whose position is unknown
(ct_db.territory_centroids, see app/camera_traps/coord_quality.py).

For every institution whose territory boundary is in geodata (the partner
layers and Roztochia, matched by name exactly as the DOCX report suggests a
boundary, plus OVERRIDES below), the boundary is split into parts: polygons
closer than MERGE_GAP_M to each other form one part, so a park made of
isolated massifs (Carpathian BR, Rivne SNR, Zacharovanyi Krai) gets one point
per massif. Per part:

* the point is the centroid when it lies inside the part, otherwise the point
  of the part nearest to the centroid (a crescent-shaped massif has its
  centroid outside);
* the uncertainty is the distance from that point to the farthest point of the
  part, rounded up to 100 m (Darwin Core point-radius method). Every camera of
  the part is within it.

Parts smaller than MIN_PART_KM2 (slivers, enclaves of a few hectares) are
skipped and listed.

Run from the project root (DRY RUN by default, prints every institution, its
boundary and its parts; nothing is written):
    venv/Scripts/python -m scripts.build_territory_centroids
    venv/Scripts/python -m scripts.build_territory_centroids --apply
    ... --institution RSNR          # one institution (code or id)
    ... --merge-gap 5000            # metres between fragments of one part

--apply replaces the rows of each processed institution (upsert by part name,
stale parts deleted). Locations copy the values when they are created, they do
not reference these rows, so rebuilding never moves an existing location.
Needs scripts.init_coord_quality --apply first (the table).
"""
import math
import os
import sys
import types

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, '.env'))
sys.path.insert(0, ROOT)

MERGE_GAP_M = 5000
MIN_PART_KM2 = 1.0
ROUND_TO_M = 100

# Institution code -> boundary ref, where name matching is wrong or finds nothing.
# Refs as in app/camera_traps/report_kit.py (partner:<layer>:<id>, extra:<key>, dzk:<id>).
OVERRIDES = {
    'RSNR': 'extra:roztochya_rsnr',
    'YNNP': 'extra:roztochya_ynnp',
}

# Compass names for the part labels, from the whole territory's centroid.
_DIRECTIONS_UK = ('пн', 'пн-сх', 'сх', 'пд-сх', 'пд', 'пд-зх', 'зх', 'пн-зх')


def _to_laea():
    from pyproj import Transformer
    return Transformer.from_crs('EPSG:4326', 'EPSG:3035', always_xy=True).transform


def _to_wgs():
    from pyproj import Transformer
    return Transformer.from_crs('EPSG:3035', 'EPSG:4326', always_xy=True).transform


def split_parts(geom, merge_gap_m=MERGE_GAP_M):
    """Parts of a projected (metres) (Multi)Polygon: polygons closer than merge_gap_m are one part.

    Returns a list of geometries, largest first.
    """
    from shapely.ops import unary_union
    polys = [g for g in getattr(geom, 'geoms', [geom]) if not g.is_empty]
    if not polys:
        return []
    halo = unary_union([p.buffer(merge_gap_m / 2.0) for p in polys])
    groups = list(getattr(halo, 'geoms', [halo]))
    parts = []
    for grp in groups:
        members = [p for p in polys if p.intersects(grp)]
        if members:
            parts.append(unary_union(members))
    parts.sort(key=lambda p: -p.area)
    return parts


def part_point(part):
    """(point inside or on the part, radius in metres to its farthest point, rounded up)."""
    from shapely.ops import nearest_points
    c = part.centroid
    point = c if part.contains(c) else nearest_points(part, c)[0]
    radius = point.hausdorff_distance(part)
    radius = int(math.ceil(radius / ROUND_TO_M) * ROUND_TO_M) or ROUND_TO_M
    return point, radius


def direction(from_point, to_point):
    dx, dy = to_point.x - from_point.x, to_point.y - from_point.y
    if math.hypot(dx, dy) < 1:
        return ''
    angle = (math.degrees(math.atan2(dx, dy)) + 360) % 360   # 0 = north, clockwise
    return _DIRECTIONS_UK[int((angle + 22.5) // 45) % 8]


def centroids_for(geom_wgs, base_name, merge_gap_m=MERGE_GAP_M, min_part_km2=MIN_PART_KM2):
    """([row dict], [skipped (area_km2)]) for one territory in WGS84."""
    from shapely.ops import transform
    geom = transform(_to_laea(), geom_wgs)
    parts = split_parts(geom, merge_gap_m)
    kept = [p for p in parts if p.area / 1e6 >= min_part_km2]
    skipped = [round(p.area / 1e6, 3) for p in parts if p.area / 1e6 < min_part_km2]
    whole_c = geom.centroid
    back = _to_wgs()
    rows = []
    for i, part in enumerate(kept, start=1):
        point, radius = part_point(part)
        lon, lat = back(point.x, point.y)
        area = part.area / 1e6
        if len(kept) == 1:
            name = base_name
        else:
            where = direction(whole_c, part.centroid)
            name = f'{base_name}, масив {i} ({where + ", " if where else ""}{area:.0f} км²)'
        rows.append({'part_name': name, 'latitude': round(lat, 5), 'longitude': round(lon, 5),
                     'uncertainty_m': radius, 'area_km2': round(area, 2)})
    return rows, skipped


def _institutions(main_url, only):
    eng = create_engine(main_url)
    with eng.connect() as conn:
        rows = conn.execute(text(
            'SELECT id, code, name_uk, name_en FROM institutions ORDER BY name_uk')).fetchall()
    if only:
        rows = [r for r in rows if str(r.id) == only or (r.code or '').upper() == only.upper()]
    return rows


def main():
    from app.camera_traps import report_kit as rk

    apply = '--apply' in sys.argv
    only = sys.argv[sys.argv.index('--institution') + 1] if '--institution' in sys.argv else None
    gap = int(sys.argv[sys.argv.index('--merge-gap') + 1]) if '--merge-gap' in sys.argv else MERGE_GAP_M

    geo_uri = os.environ.get('GEODATA_DATABASE_URI')
    if not geo_uri:
        sys.exit('GEODATA_DATABASE_URI not set')
    fake_app = types.SimpleNamespace(config={'GEODATA_DATABASE_URI': geo_uri})
    groups = rk.list_boundaries(fake_app, 'uk')
    if not groups:
        sys.exit('geodata has no boundary layers (or is unreachable)')

    plan = []   # (institution row, ref, rows)
    for inst in _institutions(os.environ['DATABASE_URL'], only):
        ref = OVERRIDES.get((inst.code or '').upper()) or rk.suggest_boundary(
            groups, [inst.name_en, inst.name_uk, inst.code])
        if not ref:
            print(f'-- {inst.code or inst.id:10s} {inst.name_uk}: no boundary, skipped')
            continue
        geom, bname = rk.load_boundary(fake_app, ref)
        if geom is None:
            print(f'!! {inst.code or inst.id:10s} {inst.name_uk}: boundary {ref} empty, skipped')
            continue
        rows, skipped = centroids_for(geom, inst.name_uk, merge_gap_m=gap)
        print(f'== {inst.code or inst.id:10s} {inst.name_uk}  <-  {ref} ({bname}); '
              f'{len(rows)} part(s)' + (f', skipped slivers {skipped} km²' if skipped else ''))
        for r in rows:
            print(f'     {r["latitude"]:.5f}, {r["longitude"]:.5f}  ±{r["uncertainty_m"]:>6} m  '
                  f'{r["area_km2"]:>8.1f} km²  {r["part_name"]}')
        for r in rows:
            r['boundary_ref'] = ref
        plan.append((inst, ref, rows))

    if not apply:
        print(f'\ndry run: {len(plan)} institution(s), '
              f'{sum(len(p[2]) for p in plan)} point(s); --apply to write')
        return

    ct = create_engine(os.environ['CT_DATABASE_URL'])
    with ct.begin() as conn:
        for inst, ref, rows in plan:
            names = [r['part_name'] for r in rows]
            conn.execute(text(
                'DELETE FROM territory_centroids WHERE institution_id = :i '
                'AND NOT (part_name = ANY(:n))'), {'i': inst.id, 'n': names})
            for r in rows:
                conn.execute(text("""
                    INSERT INTO territory_centroids
                        (institution_id, part_name, latitude, longitude, uncertainty_m,
                         area_km2, boundary_ref)
                    VALUES (:i, :part_name, :latitude, :longitude, :uncertainty_m,
                            :area_km2, :boundary_ref)
                    ON CONFLICT (institution_id, part_name) DO UPDATE SET
                        latitude = EXCLUDED.latitude, longitude = EXCLUDED.longitude,
                        uncertainty_m = EXCLUDED.uncertainty_m, area_km2 = EXCLUDED.area_km2,
                        boundary_ref = EXCLUDED.boundary_ref
                """), dict(r, i=inst.id))
        total = conn.execute(text('SELECT COUNT(*) FROM territory_centroids')).scalar()
    print(f'\napplied: {len(plan)} institution(s); territory_centroids now holds {total} row(s)')


if __name__ == '__main__':
    main()
