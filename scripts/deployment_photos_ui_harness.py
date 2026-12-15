"""Local UI harness for deployment photos on service visits (CT and PAM).

Builds on pam_locations_ui_harness (SQLite main DB, fake PAM connection, fake
CT session; touches no real database) and replaces the photo table with an
in-memory store. Uploads go through the real image pipeline (resize, EXIF
strip) and are written to a temporary folder.

    venv/Scripts/python scripts/deployment_photos_ui_harness.py
    http://127.0.0.1:5088/__login, then
      /uk/pam/manage-locations        (pick a location, "Сервіс")
      /uk/camera-traps/manage-locations
      /uk/pam/service-plan  /uk/camera-traps/service-plan  /uk/sdm/service-plan
"""
import io
import os
import sys
import tempfile
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scripts.pam_locations_ui_harness as base  # noqa: E402  (applies its patches, builds app)
from app.camera_traps import deployment_photos as ct_photos  # noqa: E402
from app.pam import deployment_photos as pam_photos  # noqa: E402

app = base.app
ROOT = tempfile.mkdtemp(prefix='deployment_photos_harness_')
app.config['DEPLOYMENT_PHOTOS_PATH'] = ROOT
NOW = datetime.now()


# ── sample pictures (a trunk, a strap, a green box) ──────────────────────
def sample_jpeg(seed, w=1600, h=1200):
    from PIL import Image, ImageDraw
    img = Image.new('RGB', (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):          # sky-to-forest-floor gradient
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(90 + 60 * t), int(130 + 40 * (1 - t)), int(80 + 30 * t)))
    for k in range(7):          # background trunks
        x = (seed * 137 + k * 233) % w
        d.rectangle([x, 0, x + 28 + k * 3, h], fill=(70 + k * 5, 55, 40))
    cx = w // 2 + (seed % 3 - 1) * 180
    d.rectangle([cx - 90, 0, cx + 90, h], fill=(95, 72, 50))            # main trunk
    d.rectangle([cx - 95, h // 2 - 10, cx + 95, h // 2 + 10], fill=(30, 30, 30))   # strap
    box = (60, 90, 50) if seed % 2 else (45, 45, 45)
    d.rectangle([cx - 60, h // 2 - 80, cx + 60, h // 2 + 80], fill=box, outline=(20, 20, 20), width=6)
    d.ellipse([cx - 18, h // 2 - 50, cx + 18, h // 2 - 14], fill=(10, 10, 10))
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=88)
    return buf.getvalue()


# ── in-memory photo table, one per module ────────────────────────────────
class Store:
    def __init__(self, mod):
        self.mod = mod
        self.rows = {}
        self.next_id = 1

    def add(self, conn=None, *, visit_id, location_id, user_id, data, original_name, root, when=None):
        if len([r for r in self.rows.values() if r.visit_id == visit_id]) >= self.mod.MAX_PHOTOS_PER_VISIT:
            raise self.mod.PhotoError('limit')
        full, thumb, w, h = self.mod.process_image(data)
        key = os.urandom(16).hex()
        self.mod.write_files(root, location_id, visit_id, key, full, thumb)
        row = SimpleNamespace(id=self.next_id, visit_id=visit_id, location_id=location_id, file_key=key,
                              user_id=user_id, uploaded_at=datetime.now(),
                              visit_datetime=when or visit_date(visit_id))
        self.rows[row.id] = row
        self.next_id += 1
        return {'id': row.id, 'visit_id': visit_id, 'location_id': location_id, 'file_key': key,
                'width': w, 'height': h}

    def get(self, conn, photo_id):
        return self.rows.get(photo_id)

    def delete(self, conn, photo_id):
        self.rows.pop(photo_id, None)

    def by_visit(self, conn, visit_ids):
        out = {}
        for r in sorted(self.rows.values(), key=lambda r: r.id):
            if r.visit_id in visit_ids:
                out.setdefault(r.visit_id, []).append(r)
        return out

    def latest(self, conn, location_ids, per_location=8):
        out = {}
        for r in sorted(self.rows.values(), key=lambda r: (r.visit_datetime, -r.id), reverse=True):
            if r.location_id in location_ids and len(out.get(r.location_id, [])) < per_location:
                out.setdefault(r.location_id, []).append(r)
        return out

    def patch(self):
        m = self.mod
        patch.object(m, 'table_exists', return_value=True).start()
        patch.object(m, 'add_photo', side_effect=self.add).start()
        patch.object(m, 'get_photo', side_effect=self.get).start()
        patch.object(m, 'delete_photo_row', side_effect=self.delete).start()
        patch.object(m, 'photos_by_visit', side_effect=self.by_visit).start()
        patch.object(m, 'latest_by_location', side_effect=self.latest).start()


# Visits: location L has visits 100*L + 1 (install, 40 days ago) and 100*L + 2 (routine, 9 days ago).
def visit_date(visit_id):
    return NOW - timedelta(days=40 if visit_id % 100 == 1 else 9)


def visit_location(visit_id):
    return visit_id // 100


PAM, CT = Store(pam_photos), Store(ct_photos)
PAM.patch()
CT.patch()

with app.app_context():
    from app.models import User
    uid = User.query.filter_by(username='harness_admin').one().id
for store, locs in ((PAM, (1, 2, 3, 5)), (CT, (1, 2, 4))):
    for loc in locs:
        for v, n in ((100 * loc + 1, 2), (100 * loc + 2, 1 + loc % 3)):
            for k in range(n):
                store.add(visit_id=v, location_id=loc, user_id=uid,
                          data=sample_jpeg(loc * 10 + v % 100 * 3 + k), original_name=f'IMG_{v}_{k}.jpg',
                          root=ROOT)


# ── PAM: service history and visit lookups on the fake connection ────────
def pam_history(loc):
    rows = []
    for v, purpose, pid in ((100 * loc + 2, 'Планове обслуговування', 1), (100 * loc + 1, 'Встановлення', 2)):
        rows.append(SimpleNamespace(
            id=v, visit_datetime=visit_date(v), is_operational=True, comments=None, user_id=uid,
            visit_purpose_id=pid, battery_type_id=1, sd_card_status_id=3, recording_hours_per_day=6,
            device_type_id=1 if pid == 2 else None, device_info='SM Micro 2' if pid == 2 else None,
            purpose=purpose, battery_info='Літієві батарейки AA', sd_card_info='Замінено'))
    return rows


_orig_execute = base.fake_execute


def fake_execute(stmt, params=None, *a, **k):
    sql = str(stmt)
    if 'LEFT JOIN location_institutions li ON l.location_id' in sql:
        # The base harness predates the blurred coordinates (lat_public, lon_public).
        return base._result([SimpleNamespace(
            location_id=i, location_name=f'Локація {i}', location_name_en=f'Location {i}',
            lat=49.8 + i / 100, lon=24.0 + i / 100, lat_public=49.8 + i / 100, lon_public=24.0 + i / 100,
            institution_id=1) for i in range(1, 25)])
    if 'JOIN visit_purposes vp ON sv.visit_purpose_id' in sql:
        return base._result(pam_history(params['location_id']))
    if 'SELECT location_id, user_id FROM service_visits WHERE id' in sql:
        v = params['id']
        return base._result(one=SimpleNamespace(location_id=visit_location(v), user_id=uid))
    if 'SELECT location_id FROM service_visits WHERE id' in sql:
        r = base._result()
        r.scalar.return_value = visit_location(params['id'])
        return r
    return _orig_execute(stmt, params, *a, **k)


base.conn.execute.side_effect = fake_execute


# ── CT: service history, visit lookup, service plan rows ─────────────────
def ct_visit(v):
    purpose = MagicMock()
    purpose.get_name.return_value = 'Встановлення' if v % 100 == 1 else 'Планове обслуговування'
    battery = MagicMock()
    battery.get_name.return_value = 'Літієві AA'
    return SimpleNamespace(id=v, location_id=visit_location(v), user_id=uid, visit_datetime=visit_date(v),
                           visit_purpose=purpose, visit_purpose_id=1 if v % 100 == 1 else 2,
                           is_camera_operational=True, battery_type=battery, battery_type_id=1,
                           sd_card_changed=v % 100 == 2, photos_on_card=1840 if v % 100 == 2 else None,
                           comments='Камера на дубі біля стежки, ремінь чорний.' if v % 100 == 1 else None)


_orig_ct_query = base.fake_ct_query


def fake_ct_query(model, *rest):
    from app.camera_traps.models import ServiceVisit
    if model is ServiceVisit:
        q = MagicMock()
        holder = {}

        def flt(*conds):
            # filter(ServiceVisit.location_id == N): read N from the clause.
            try:
                holder['loc'] = conds[0].right.value
            except Exception:  # noqa: BLE001
                holder['loc'] = 1
            return q
        q.filter.side_effect = flt
        q.order_by.return_value = q
        q.limit.return_value = q
        q.all.side_effect = lambda: [ct_visit(100 * holder.get('loc', 1) + 2),
                                     ct_visit(100 * holder.get('loc', 1) + 1)]
        return q
    return _orig_ct_query(model, *rest)


base.ct_session.query.side_effect = fake_ct_query
base.ct_session.get.side_effect = lambda model, v: ct_visit(v)

STATUSES = ['overdue', 'critical', 'warning', 'ok', 'ok', 'stopped']


def ct_plan(session, lang_code, today, *, managed_ids):
    items = []
    photos = CT.latest(None, list(range(1, 13)))
    for i in range(1, 13):
        st = STATUSES[i % 6]
        visit_by = today + timedelta(days=(i % 6 - 2) * 9)
        items.append({
            'module': 'ct', 'key': f'ct:{i}', 'id': i, 'name': f'Локація CT {i}',
            'latitude': 49.82 + (i % 4) / 40, 'longitude': 23.5 + (i // 4) / 12, 'inst_ids': [1],
            'status': st, 'status_reason': 'Прогноз за часом', 'visit_by': visit_by.strftime('%d.%m.%Y'),
            'visit_by_iso': visit_by.isoformat(), 'last_visit_date': (today - timedelta(days=9)).strftime('%d.%m.%Y'),
            'limiting': 'time', 'device': 'Browning BTC-8E', 'battery': 'Літієві AA',
            'battery_since': (today - timedelta(days=40)).strftime('%d.%m.%Y'), 'card_since': None,
            'last_recording': (today - timedelta(days=12)).strftime('%d.%m.%Y'),
            'battery_days_left': None, 'sd_card_days_left': None, 'card_gb': None, 'hours_per_day': None,
            'lost_days': None, 'predicted_photos': 900 + i * 40, 'photos_on_card': None,
            'photos_on_card_date': None,
            'photos': [ct_photos.photo_json(p, lang_code, p.visit_datetime) for p in photos.get(i, [])],
        })
    return items


patch('app.camera_traps.routes.load_ct_service_plan', side_effect=ct_plan).start()
patch('app.camera_traps.service_plan.load_service_plan', side_effect=ct_plan).start()


if __name__ == '__main__':
    print('Photos in', ROOT)
    app.run(port=int(os.environ.get('PORT', 5088)), debug=False, use_reloader=False)
