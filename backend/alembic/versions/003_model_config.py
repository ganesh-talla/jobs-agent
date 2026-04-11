"""add model_config table

Revision ID: 003_model_config
Revises: 002_token_usage
Create Date: 2026-04-10

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_model_config"
down_revision: Union[str, None] = "002_token_usage"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "model_config",
        sa.Column("id", sa.Integer(), nullable=False),          # always 1
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="openai"),
        sa.Column("api_key", sa.Text(), nullable=True),
        sa.Column("base_url", sa.String(length=512), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=False, server_default="gpt-4o-mini"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("model_config")
