from secrets import token_urlsafe

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select

from backend import db, main


@pytest.fixture
def clients(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(db, "engine", engine)
    command.upgrade(Config("alembic.ini"), "head")
    password = token_urlsafe()
    with engine.begin() as connection:
        role = connection.execute(insert(db.roles).values(name="系统管理员", permissions=["*"])).inserted_primary_key[0]
        connection.execute(insert(db.users).values(name="管理员", username="admin", email="admin@example.com", active=True,
                                                   password=main.passwords.hash(password), role_id=role))
    with TestClient(main.app) as admin, TestClient(main.app) as member, TestClient(main.app) as outsider:
        assert admin.post("/api/auth/login", json={"username": "admin", "password": password}).status_code == 200
        yield admin, member, outsider, password


def register(client, email, password):
    assert client.post("/api/auth/register", json={"name": "测试成员", "username": email.split("@")[0], "email": email, "password": password}).status_code == 201


def test_approval_permissions_and_project_scope(clients):
    admin, member, outsider, password = clients
    credentials = {"username": "MEMBER", "password": password, "remember": True}
    register(member, "member@example.com", password)
    assert member.post("/api/auth/login", json=credentials).status_code == 401
    person = next(user for user in admin.get("/api/users").json() if user["username"] == "member")
    role = admin.post("/api/roles", json={"name": "测试经理", "permissions": ["project.create"]}).json()["id"]
    assert admin.put(f"/api/users/{person['id']}", json={"name": person["name"], "active": True, "role_id": role}).status_code == 200
    login = member.post("/api/auth/login", json=credentials)
    assert login.status_code == 200
    assert "Max-Age=2592000" in login.headers["set-cookie"]
    assert "HttpOnly" in login.headers["set-cookie"]
    assert member.get("/api/logs/login").status_code == 403
    project = admin.post("/api/projects", json={"name": "回归测试", "type": "API", "member_ids": [person["id"]]})
    identity = project.json()["id"]
    assert member.get(f"/api/projects/{identity}").json()["name"] == "回归测试"
    assert member.put(f"/api/projects/{identity}", json={"name": "越权修改", "type": "API"}).status_code == 403
    register(outsider, "other@example.com", password)
    other = next(user for user in admin.get("/api/users").json() if user["email"] == "other@example.com")
    assert admin.put(f"/api/users/{other['id']}", json={"name": other["name"], "active": True}).status_code == 200
    assert outsider.post("/api/auth/login", json={"username": other["username"], "password": password}).status_code == 200
    assert outsider.get("/api/projects").json() == []
    assert outsider.get(f"/api/projects/{identity}").status_code == 404
    assert admin.get("/api/logs/login", params={"success": "false"}).json()["total"] == 1
    assert admin.get("/api/logs/operations", params={"q": "回归测试"}).json()["total"] == 1
    assert member.post("/api/auth/logout").status_code == 200
    assert member.get("/api/auth/me").status_code == 401


def test_config_library_and_validated_bindings(clients):
    admin, _, _, _ = clients
    model = admin.post("/api/config/models", json={"name": "评审模型", "endpoint": "https://models.example.com/v1",
                       "protocol": "OpenAI 兼容", "model": "review-model", "secret_ref": "MODEL_API_KEY"})
    mcp = admin.post("/api/config/mcp", json={"name": "项目资料", "endpoint": "https://mcp.example.com/mcp",
                     "transport": "Streamable HTTP"})
    skill = admin.post("/api/config/skills", json={"name": "测试设计", "version": "1.0", "description": "检查需求边界"})
    assert [result.status_code for result in (model, mcp, skill)] == [200, 200, 200]
    profile = {"name": "质量评审员", "model_id": model.json()["id"], "prompt": "评审测试用例",
               "mcp_ids": [mcp.json()["id"]], "skill_ids": [skill.json()["id"]]}
    response = admin.post("/api/config/profiles", json=profile)
    assert response.status_code == 200
    assert admin.get("/api/config/profiles").json()[0]["details"]["skill_ids"] == profile["skill_ids"]
    assert admin.post("/api/config/profiles", json=profile | {"model_id": 999}).status_code == 422
    assert admin.post("/api/config/mcp", json={"name": "无效地址", "endpoint": "https://example.com/?secret=1",
                                             "transport": "SSE"}).status_code == 422


def test_reset_is_single_use_and_revokes_session(clients, monkeypatch):
    admin, member, _, password = clients
    delivered = {}
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_FROM", "noreply@example.com")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://testserver")
    monkeypatch.setattr(main, "send_reset", lambda email, token: delivered.update(email=email, token=token))
    assert admin.post("/api/auth/forgot", json={"email": "admin@example.com"}).status_code == 200
    with main.engine.connect() as connection:
        assert connection.scalar(select(db.resets.c.token)) != delivered["token"]
    replacement = token_urlsafe()
    reset = {"token": delivered["token"], "password": replacement}
    assert member.post("/api/auth/reset", json=reset).status_code == 200
    assert admin.get("/api/auth/me").status_code == 401
    assert member.post("/api/auth/reset", json=reset).status_code == 400
    account = {"username": "admin"}
    assert admin.post("/api/auth/login", json=account | {"password": password}).status_code == 401
    assert admin.post("/api/auth/login", json=account | {"password": replacement}).status_code == 200
    assert admin.post("/api/auth/logout", headers={"origin": "https://other.example.com"}).status_code == 403
    invalid = member.post("/api/auth/reset", json={"token": "short", "password": "secret"})
    assert invalid.status_code == 422
    assert "secret" not in invalid.text


def test_username_migration_preserves_accounts_and_projects(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    monkeypatch.setattr(db, "engine", engine)
    config = Config("alembic.ini")
    command.upgrade(config, "0001_initial")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO users (id, email, name, password, active) VALUES (7, 'old@example.com', 'Old account', 'hash', 1)"
        )
        connection.execute(insert(db.projects).values(name="旧项目", type="API", description="", status="进行中",
                                                       owner_id=7, created=0))
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert connection.scalar(select(db.users.c.username)) == "user_7"
        assert connection.scalar(select(db.users.c.password)) == "hash"
        assert connection.scalar(select(db.projects.c.owner_id)) == 7
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
