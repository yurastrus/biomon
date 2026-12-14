# SPDX-License-Identifier: AGPL-3.0-only
"""Agreements: signing deadlines

Revision ID: b7e2d4a91c05
Revises: a1c4e7f20b13
Create Date: 2026-12-14 20:00:00.000000

One table. Run BEFORE the new code (the model declares it). Windows of rights
already waiting for a signature open on the first request after deploy.
Idempotent: the table is created only if missing.
"""
from alembic import op
import sqlalchemy as sa


revision = 'b7e2d4a91c05'
down_revision = 'a1c4e7f20b13'
branch_labels = None
depends_on = None


def upgrade():
    if 'agreement_deadlines' in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        'agreement_deadlines',
        sa.Column('user_id', sa.Integer(),
                  sa.ForeignKey('user.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('institution_id', sa.Integer(),
                  sa.ForeignKey('institutions.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('opened_at', sa.DateTime(), nullable=False),
        sa.Column('deadline', sa.DateTime(), nullable=False),
        sa.Column('keeps_rights', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('expired_at', sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_table('agreement_deadlines')
