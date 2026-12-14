# SPDX-License-Identifier: AGPL-3.0-only
"""Tables of the agreements package (main database).

Three small tables, all keyed by the host ``user`` table:

* ``agreement_signatures``: one row per act of signing. It records *what* was
  shown (docs page slug, revision id and language of every document), *for which
  institutions* (ids plus a name snapshot) and *who* signed (typed name, time,
  IP). This is the evidence; rows are never edited.
* ``agreement_grandfathered``: coverage granted without a signature to rights
  that existed when the mechanism went live (``scripts/init_agreements.py``).
  The admin's "request signature" button deletes these rows, after which the
  rights wait for a real signature.
* ``agreement_invites``: when the admin asked a person to sign (for the button
  label and the "asked on" hint). Pure log.
* ``agreement_deadlines`` (2026-12-14): the signing window of one need. A right
  granted without a signature gets 14 days; the admin's "request signature" on
  grandfathered rights gives 14 days during which they keep working. When the
  window closes unsigned, the institution's flags are cleared (the grant is
  gone) or, for a need that comes from a role only, the row is kept as expired
  so the banner stops asking. See ``core.sync_windows``.

Portable column types only (JSON, not ARRAY): the test suite runs on SQLite.
"""
from datetime import datetime

from app.extensions import db


def _now():
    return datetime.utcnow()


class AgreementSignature(db.Model):
    __tablename__ = 'agreement_signatures'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'),
                        nullable=False, index=True)
    #: 'terms', 'volunteer' or 'data' (see core.KINDS)
    kind = db.Column(db.String(16), nullable=False)
    #: institution ids the signature covers; [] for the terms of use
    institution_ids = db.Column(db.JSON, nullable=False, default=list)
    #: institution names as shown at signing, same order as institution_ids
    institution_names = db.Column(db.JSON, nullable=False, default=list)
    #: [{"slug": ..., "lang": ..., "revision_id": ...}] for every document shown
    documents = db.Column(db.JSON, nullable=False, default=list)
    typed_name = db.Column(db.String(200), nullable=True)
    signed_at = db.Column(db.DateTime, nullable=False, default=_now, index=True)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)

    user = db.relationship('User', foreign_keys=[user_id],
                           backref=db.backref('agreement_signatures',
                                              cascade='all, delete-orphan',
                                              order_by='AgreementSignature.signed_at'))

    def covers(self, institution_id):
        return int(institution_id) in {int(i) for i in (self.institution_ids or [])}

    def __repr__(self):
        return f'<AgreementSignature {self.id} user={self.user_id} {self.kind}>'


class AgreementGrandfathered(db.Model):
    __tablename__ = 'agreement_grandfathered'

    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'),
                        primary_key=True)
    institution_id = db.Column(db.Integer, db.ForeignKey('institutions.id', ondelete='CASCADE'),
                               primary_key=True)
    #: the agreement level the right needed at the snapshot ('volunteer'/'data')
    kind = db.Column(db.String(16), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    def __repr__(self):
        return (f'<AgreementGrandfathered user={self.user_id} '
                f'inst={self.institution_id} {self.kind}>')


class AgreementInvite(db.Model):
    __tablename__ = 'agreement_invites'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'),
                        nullable=False, index=True)
    invited_by_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'),
                              nullable=True)
    invited_at = db.Column(db.DateTime, nullable=False, default=_now)
    #: institution ids the request was about (for the log)
    institution_ids = db.Column(db.JSON, nullable=False, default=list)


class AgreementDeadline(db.Model):
    __tablename__ = 'agreement_deadlines'

    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'),
                        primary_key=True)
    institution_id = db.Column(db.Integer, db.ForeignKey('institutions.id', ondelete='CASCADE'),
                               primary_key=True)
    #: agreement level needed when the window opened ('volunteer'/'data')
    kind = db.Column(db.String(16), nullable=False)
    opened_at = db.Column(db.DateTime, nullable=False, default=_now)
    deadline = db.Column(db.DateTime, nullable=False)
    #: True for grandfathered rights after a request: they work until the deadline
    keeps_rights = db.Column(db.Boolean, nullable=False, default=False)
    #: set when the window closed unsigned and the need could not be removed
    expired_at = db.Column(db.DateTime, nullable=True)

    def __repr__(self):
        return (f'<AgreementDeadline user={self.user_id} inst={self.institution_id} '
                f'{self.kind} until={self.deadline:%Y-%m-%d}>')
