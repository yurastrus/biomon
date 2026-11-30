"""Print the weekly CT identification reminders without sending them (read-only).

For every subscribed ct_verifier with an email, computes the per-institution
breakdown that `flask send-id-reminders` would put into the letter and prints
it. Nothing is written and no mail is sent. Uses the database from .env
(locally that is PROD ct_db, read only).

Usage:
    venv/Scripts/python -m scripts.preview_id_reminders [username ...]
"""
import sys

from sqlalchemy.orm import sessionmaker

from app import create_app
from app.models import Role


def main():
    only = set(sys.argv[1:])
    app = create_app()
    with app.app_context():
        from app.camera_traps import notifications as n
        from app.camera_traps.database import get_ct_engine

        role = Role.query.filter_by(name='ct_verifier').first()
        users = [u for u in role.users.all() if u.email] if role else []
        if only:
            users = [u for u in users if u.username in only]
        Session = sessionmaker(bind=get_ct_engine())
        for u in sorted(users, key=lambda x: x.username):
            sess = Session()
            try:
                bd = n._pending_breakdown(sess, u)
            finally:
                sess.rollback()
                sess.close()
            subscribed = n._notifications_enabled(u, n.NOTIFICATION_KEY)
            would_send = subscribed and bd['total'] >= 10
            print(f"== {u.username} ({'SEND' if would_send else 'skip'}"
                  f"{'' if subscribed else ', opted out'})")
            print("\n".join(n._breakdown_lines(bd)))


if __name__ == '__main__':
    main()
