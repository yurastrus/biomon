# SPDX-License-Identifier: AGPL-3.0-only
"""Agreements: signatures, grandfathered coverage, invites

Revision ID: a1c4e7f20b13
Revises: c3d9e1f27a40
Create Date: 2026-12-14 18:00:00.000000

Tables only. Seeding the grandfathered rows needs the module databases (owners
of public locations), so it is done by ``scripts/init_agreements.py --apply``,
which must run right after this migration and BEFORE the new code is loaded
(gunicorn HUP): otherwise every current right would wait for a signature.
Idempotent: a table is created only if missing.
"""
from alembic import op
import sqlalchemy as sa


revision = 'a1c4e7f20b13'
down_revision = 'c3d9e1f27a40'
branch_labels = None
depends_on = None


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade():
    existing = _tables()
    if 'agreement_signatures' not in existing:
        op.create_table(
            'agreement_signatures',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(),
                      sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('kind', sa.String(16), nullable=False),
            sa.Column('institution_ids', sa.JSON(), nullable=False),
            sa.Column('institution_names', sa.JSON(), nullable=False),
            sa.Column('documents', sa.JSON(), nullable=False),
            sa.Column('typed_name', sa.String(200), nullable=True),
            sa.Column('signed_at', sa.DateTime(), nullable=False),
            sa.Column('ip_address', sa.String(45), nullable=True),
            sa.Column('user_agent', sa.String(255), nullable=True),
        )
        op.create_index('ix_agreement_signatures_user_id', 'agreement_signatures', ['user_id'])
        op.create_index('ix_agreement_signatures_signed_at', 'agreement_signatures',
                        ['signed_at'])
    if 'agreement_grandfathered' not in existing:
        op.create_table(
            'agreement_grandfathered',
            sa.Column('user_id', sa.Integer(),
                      sa.ForeignKey('user.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('institution_id', sa.Integer(),
                      sa.ForeignKey('institutions.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('kind', sa.String(16), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
    if 'agreement_invites' not in existing:
        op.create_table(
            'agreement_invites',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(),
                      sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('invited_by_id', sa.Integer(),
                      sa.ForeignKey('user.id', ondelete='SET NULL'), nullable=True),
            sa.Column('invited_at', sa.DateTime(), nullable=False),
            sa.Column('institution_ids', sa.JSON(), nullable=False),
        )
        op.create_index('ix_agreement_invites_user_id', 'agreement_invites', ['user_id'])


def downgrade():
    existing = _tables()
    for name in ('agreement_invites', 'agreement_grandfathered', 'agreement_signatures'):
        if name in existing:
            op.drop_table(name)
