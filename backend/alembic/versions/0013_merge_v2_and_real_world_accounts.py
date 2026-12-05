"""Merge FinSight v2 intelligence and real-world accounts/family branches.

Revision ID: 0013_merge_v2_and_real_world_accounts
Revises: 0012_finsight_v2_intelligence, 0012_real_world_accounts_family
Create Date: 2026-12-05
"""
from typing import Sequence, Union

revision: str = "0013_merge_v2_and_real_world_accounts"
down_revision: Union[str, Sequence[str], None] = (
    "0012_finsight_v2_intelligence",
    "0012_real_world_accounts_family",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
