# SPDX-License-Identifier: AGPL-3.0-only
"""Opt-out for the weekly PAM verification reminder

Revision ID: c8e4f1a6b2d3
Revises: b7e2d4a91c05
Create Date: 2026-12-15 12:00:00.000000

``notify_pam_pending`` gets ``server_default=true`` so every existing account is
subscribed: the column is an opt-OUT, and a migration must not unsubscribe
anybody (same as notify_ct_pending in e5c31b8a7d94).
"""
from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c8e4f1a6b2d3'
down_revision = 'b7e2d4a91c05'
branch_labels = None
depends_on = None


def upgrade():
    if not context.is_offline_mode():
        existing = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('user')}
        if 'notify_pam_pending' in existing:
            return  # already applied outside Alembic
    with op.batch_alter_table('user', schema=None) as batch_op:
        batch_op.add_column(sa.Column('notify_pam_pending', sa.Boolean(),
                                      nullable=False, server_default=sa.true()))


def downgrade():
    with op.batch_alter_table('user', schema=None) as batch_op:
        batch_op.drop_column('notify_pam_pending')
