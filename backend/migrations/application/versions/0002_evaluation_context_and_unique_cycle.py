"""anomaly evaluation context and one evaluation per string and cycle

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-14 09:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('anomaly_evaluations', sa.Column('context_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.drop_index('ix_anomaly_evaluations_string_id_cycle_id', table_name='anomaly_evaluations')
    op.create_unique_constraint(op.f('uq_anomaly_evaluations_string_id_cycle_id'), 'anomaly_evaluations', ['string_id', 'cycle_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f('uq_anomaly_evaluations_string_id_cycle_id'), 'anomaly_evaluations', type_='unique')
    op.create_index('ix_anomaly_evaluations_string_id_cycle_id', 'anomaly_evaluations', ['string_id', 'cycle_id'], unique=False)
    op.drop_column('anomaly_evaluations', 'context_json')
