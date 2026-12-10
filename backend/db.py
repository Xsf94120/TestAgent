import os
from pathlib import Path

from sqlalchemy import Boolean, Column, ForeignKey, Integer, JSON, MetaData, String, Table, create_engine, event

ROOT = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'testagent.db'}")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
metadata = MetaData()

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

roles = Table("roles", metadata, Column("id", Integer, primary_key=True),
              Column("name", String(100), unique=True, nullable=False),
              Column("permissions", JSON, nullable=False))
users = Table("users", metadata, Column("id", Integer, primary_key=True),
              Column("email", String(254), unique=True, nullable=False),
              Column("username", String(32), unique=True, nullable=False),
              Column("name", String(100), nullable=False), Column("password", String(255), nullable=False),
              Column("active", Boolean, nullable=False), Column("role_id", ForeignKey("roles.id")))
sessions = Table("sessions", metadata, Column("token", String(64), primary_key=True),
                 Column("user_id", ForeignKey("users.id"), nullable=False, index=True),
                 Column("expires", Integer, nullable=False))
resets = Table("password_resets", metadata, Column("token", String(64), primary_key=True),
               Column("user_id", ForeignKey("users.id"), nullable=False, index=True),
               Column("expires", Integer, nullable=False))
projects = Table("projects", metadata, Column("id", Integer, primary_key=True),
                 Column("name", String(120), nullable=False), Column("type", String(16), nullable=False),
                 Column("description", String(1000), nullable=False), Column("status", String(20), nullable=False),
                 Column("owner_id", ForeignKey("users.id"), nullable=False), Column("created", Integer, nullable=False))
members = Table("project_members", metadata,
                Column("project_id", ForeignKey("projects.id"), primary_key=True),
                Column("user_id", ForeignKey("users.id"), primary_key=True))
configs = Table("ai_configs", metadata, Column("id", Integer, primary_key=True),
                Column("kind", String(20), nullable=False, index=True), Column("name", String(120), nullable=False),
                Column("enabled", Boolean, nullable=False), Column("details", JSON, nullable=False),
                Column("created", Integer, nullable=False))
logs = Table("audit_logs", metadata, Column("id", Integer, primary_key=True),
             Column("kind", String(20), nullable=False, index=True), Column("actor", String(254), nullable=False),
             Column("action", String(80), nullable=False), Column("target", String(254), nullable=False),
             Column("success", Boolean, nullable=False), Column("ip", String(64), nullable=False),
             Column("agent", String(255), nullable=False), Column("created", Integer, nullable=False, index=True))
