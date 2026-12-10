"""Add unique usernames to existing accounts."""

import sqlalchemy as sa
from alembic import op

revision = "0002_usernames"
down_revision = "0001_initial"


def upgrade():
    op.add_column("users", sa.Column("username", sa.String(32)))
    users = sa.table("users", sa.column("id", sa.Integer), sa.column("username", sa.String(32)))
    op.execute(users.update().values(username=sa.literal("user_") + sa.cast(users.c.id, sa.String(20))))
    with op.batch_alter_table("users") as batch:
        batch.alter_column("username", existing_type=sa.String(32), nullable=False)
        batch.create_unique_constraint("uq_users_username", ["username"])


def downgrade():
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_username", type_="unique")
        batch.drop_column("username")
