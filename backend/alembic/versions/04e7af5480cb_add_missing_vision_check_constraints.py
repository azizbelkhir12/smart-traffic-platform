"""add missing vision check constraints

Revision ID: 04e7af5480cb
Revises: 9c19a6a4ff3d
Create Date: 2026-12-22 20:25:08.887361

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '04e7af5480cb'
down_revision: Union[str, Sequence[str], None] = '9c19a6a4ff3d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
