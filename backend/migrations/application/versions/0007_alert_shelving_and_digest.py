"""alert shelving and hourly notification digest

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'alerts',
        sa.Column('shelved_until', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column('alerts', sa.Column('shelved_by', sa.Uuid(), nullable=True))
    op.add_column(
        'alerts',
        sa.Column('shelved_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        op.f('fk_alerts_shelved_by_users'),
        'alerts',
        'users',
        ['shelved_by'],
        ['id'],
    )
    op.add_column(
        'notification_history',
        sa.Column(
            'kind',
            sa.String(length=16),
            server_default=sa.text("'alert'"),
            nullable=False,
        ),
    )
    op.add_column(
        'notification_history',
        sa.Column('window_start', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        'notification_history',
        sa.Column('window_end', sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column(
        'notification_history', 'alert_id', existing_type=sa.Uuid(), nullable=True
    )
    op.create_check_constraint(
        op.f('ck_notification_history_kind'),
        'notification_history',
        "kind IN ('alert', 'digest')",
    )
    op.create_check_constraint(
        op.f('ck_notification_history_kind_target'),
        'notification_history',
        "(kind = 'alert' AND alert_id IS NOT NULL) OR "
        "(kind = 'digest' AND window_start IS NOT NULL "
        "AND window_end IS NOT NULL)",
    )
    op.create_index(
        'uq_notification_history_digest_window',
        'notification_history',
        ['recipient', 'window_start'],
        unique=True,
        postgresql_where=sa.text("kind = 'digest'"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        'uq_notification_history_digest_window',
        table_name='notification_history',
        postgresql_where=sa.text("kind = 'digest'"),
    )
    op.execute("DELETE FROM notification_history WHERE kind = 'digest'")
    op.drop_constraint(
        op.f('ck_notification_history_kind_target'),
        'notification_history',
        type_='check',
    )
    op.drop_constraint(
        op.f('ck_notification_history_kind'), 'notification_history', type_='check'
    )
    op.alter_column(
        'notification_history', 'alert_id', existing_type=sa.Uuid(), nullable=False
    )
    op.drop_column('notification_history', 'window_end')
    op.drop_column('notification_history', 'window_start')
    op.drop_column('notification_history', 'kind')
    op.drop_constraint(
        op.f('fk_alerts_shelved_by_users'), 'alerts', type_='foreignkey'
    )
    op.drop_column('alerts', 'shelved_at')
    op.drop_column('alerts', 'shelved_by')
    op.drop_column('alerts', 'shelved_until')
