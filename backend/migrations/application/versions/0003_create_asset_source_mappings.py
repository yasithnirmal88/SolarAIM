"""confirmed source identities for existing assets

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-23 23:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'asset_source_mappings',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('asset_type', sa.String(length=16), nullable=False),
        sa.Column('asset_id', sa.Uuid(), nullable=False),
        sa.Column('source_key', sa.String(length=64), nullable=False),
        sa.Column('source_asset_id', sa.String(length=200), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "asset_type IN ('plant', 'inverter', 'string')",
            name=op.f('ck_asset_source_mappings_asset_type'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_asset_source_mappings')),
        sa.UniqueConstraint(
            'source_key',
            'source_asset_id',
            name=op.f('uq_asset_source_mappings_source_key_source_asset_id'),
        ),
        sa.UniqueConstraint(
            'asset_type',
            'asset_id',
            'source_key',
            name=op.f(
                'uq_asset_source_mappings_asset_type_asset_id_source_key'
            ),
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('asset_source_mappings')
