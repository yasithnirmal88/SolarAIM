"""create plant_readings

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-08 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('plant_readings',
    sa.Column('plant_id', sa.Uuid(), nullable=False),
    sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ingestion_cycle_id', sa.Uuid(), nullable=False),
    sa.Column('source_key', sa.String(length=64), nullable=False),
    sa.Column('active_power_kw', sa.Double(), nullable=True),
    sa.Column('daily_yield_kwh', sa.Double(), nullable=True),
    sa.Column('total_yield_kwh', sa.Double(), nullable=True),
    sa.PrimaryKeyConstraint('observed_at', 'source_key', 'plant_id', name=op.f('pk_plant_readings'))
    )
    # Default indexes are off so the schema matches the model exactly.
    op.execute(
        "SELECT create_hypertable('plant_readings', by_range('observed_at'), "
        "create_default_indexes => false)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('plant_readings')
