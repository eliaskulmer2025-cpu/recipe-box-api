"""add prep_time_minutes to recipes

Revision ID: 524ab359812b
Revises: 6f0de779cad8
Create Date: 2026-12-30 19:47:41.435066

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '524ab359812b'
down_revision = '6f0de779cad8'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('recipes', schema=None) as batch_op:
        batch_op.add_column(sa.Column('prep_time_minutes', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('recipes', schema=None) as batch_op:
        batch_op.drop_column('prep_time_minutes')
