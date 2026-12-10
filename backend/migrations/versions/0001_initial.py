"""Initial TestAgent schema."""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None


def upgrade():
    op.create_table("roles", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("name", sa.String(100), unique=True, nullable=False),
                    sa.Column("permissions", sa.JSON, nullable=False))
    op.create_table("users", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("email", sa.String(254), unique=True, nullable=False),
                    sa.Column("name", sa.String(100), nullable=False),
                    sa.Column("password", sa.String(255), nullable=False),
                    sa.Column("active", sa.Boolean, nullable=False), sa.Column("role_id", sa.Integer, sa.ForeignKey("roles.id")))
    for table in ("sessions", "password_resets"):
        op.create_table(table, sa.Column("token", sa.String(64), primary_key=True),
                        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
                        sa.Column("expires", sa.Integer, nullable=False))
        op.create_index(f"ix_{table}_user_id", table, ["user_id"])
    op.create_table("projects", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("name", sa.String(120), nullable=False), sa.Column("type", sa.String(16), nullable=False),
                    sa.Column("description", sa.String(1000), nullable=False), sa.Column("status", sa.String(20), nullable=False),
                    sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
                    sa.Column("created", sa.Integer, nullable=False))
    op.create_table("project_members", sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), primary_key=True),
                    sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True))
    op.create_table("ai_configs", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("kind", sa.String(20), nullable=False), sa.Column("name", sa.String(120), nullable=False),
                    sa.Column("enabled", sa.Boolean, nullable=False), sa.Column("details", sa.JSON, nullable=False),
                    sa.Column("created", sa.Integer, nullable=False))
    op.create_index("ix_ai_configs_kind", "ai_configs", ["kind"])
    op.create_table("audit_logs", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("kind", sa.String(20), nullable=False), sa.Column("actor", sa.String(254), nullable=False),
                    sa.Column("action", sa.String(80), nullable=False), sa.Column("target", sa.String(254), nullable=False),
                    sa.Column("success", sa.Boolean, nullable=False), sa.Column("ip", sa.String(64), nullable=False),
                    sa.Column("agent", sa.String(255), nullable=False), sa.Column("created", sa.Integer, nullable=False))
    for column in ("kind", "created"):
        op.create_index(f"ix_audit_logs_{column}", "audit_logs", [column])


def downgrade():
    for table in ("audit_logs", "ai_configs", "project_members", "projects", "password_resets", "sessions", "users", "roles"):
        op.drop_table(table)
