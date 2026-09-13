"""add link_status to complaints

Revision ID: 3ebf87af65f8
Revises: e733fe71d4cc
Create Date: 2026-09-13 23:52:46.060234

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3ebf87af65f8'
down_revision: Union[str, Sequence[str], None] = 'e733fe71d4cc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('complaints', sa.Column('link_status', sa.Text(), nullable=True))
    op.create_check_constraint(
        'ck_complaints_link_status',
        'complaints',
        "link_status IS NULL OR link_status IN ('confirmed', 'rejected')",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_complaints_link_status', 'complaints', type_='check')
    op.drop_column('complaints', 'link_status')
