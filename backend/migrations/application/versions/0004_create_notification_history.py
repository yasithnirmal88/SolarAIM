"""delivery history for confirmed-alert notifications

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-27 02:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'notification_history',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('alert_id', sa.Uuid(), nullable=False),
        sa.Column('channel', sa.String(length=32), nullable=False),
        sa.Column('recipient', sa.String(length=320), nullable=False),
        sa.Column(
            'status',
            sa.String(length=16),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            'attempts',
            sa.Integer(),
            server_default=sa.text('0'),
            nullable=False,
        ),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('email')",
            name=op.f('ck_notification_history_channel'),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed')",
            name=op.f('ck_notification_history_status'),
        ),
        sa.CheckConstraint(
            'attempts >= 0',
            name=op.f('ck_notification_history_attempts_non_negative'),
        ),
        sa.ForeignKeyConstraint(
            ['alert_id'],
            ['alerts.id'],
            name=op.f('fk_notification_history_alert_id_alerts'),
            ondelete='RESTRICT',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_notification_history')),
    )
    op.create_index(
        'ix_notification_history_alert_id',
        'notification_history',
        ['alert_id'],
        unique=False,
    )
    op.create_index(
        'ix_notification_history_pending',
        'notification_history',
        ['created_at'],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        'ix_notification_history_pending', table_name='notification_history'
    )
    op.drop_index(
        'ix_notification_history_alert_id', table_name='notification_history'
    )
    op.drop_table('notification_history')
