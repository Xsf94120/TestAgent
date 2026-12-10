import hashlib
import logging
import os
import re
import secrets
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode, urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints
from sqlalchemy import Connection, delete, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError

from backend.db import ROOT, configs, engine, logs, members, projects, resets, roles, sessions, users

app = FastAPI(title="TestAgent", docs_url="/api/docs", openapi_url="/api/openapi.json")
passwords = PasswordHasher()
dummy_password = passwords.hash(secrets.token_urlsafe())
COOKIE = "testagent_session"
PERMISSIONS = {"project.create": "创建项目", "ai.manage": "管理 AI 配置", "audit.read": "查看审计日志"}
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32,
                                           pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]
Kind = Literal["models", "mcp", "skills", "profiles"]


class AccountIdentity(BaseModel):
    username: Username
    name: Name
    email: EmailStr


class Registration(AccountIdentity):
    password: Password


class SignIn(BaseModel):
    username: Username
    password: Annotated[str, Field(min_length=1, max_length=128)]
    remember: bool = False


class EmailInput(BaseModel):
    email: EmailStr


class ResetInput(BaseModel):
    token: Annotated[str, Field(min_length=32, max_length=128)]
    password: Password


class UserInput(BaseModel):
    name: Name
    active: bool
    role_id: int | None = None


class RoleInput(BaseModel):
    name: Name
    permissions: list[str] = Field(default_factory=list, max_length=10)


class ProjectInput(BaseModel):
    name: Name
    type: Literal["Web", "API", "App", "其他"]
    description: str = Field(default="", max_length=1000)
    status: Literal["未开始", "进行中", "已完成", "已归档"] = "未开始"
    owner_id: int | None = None
    member_ids: list[int] = Field(default_factory=list, max_length=100)


class ConfigInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    enabled: bool = True


class ModelInput(ConfigInput):
    protocol: Literal["OpenAI 兼容", "Anthropic 兼容"]
    endpoint: str = Field(max_length=500)
    model: Name
    secret_ref: str = Field(default="", pattern=r"^(?:[A-Z][A-Z0-9_]{0,79})?$")


class McpInput(ConfigInput):
    transport: Literal["Streamable HTTP", "SSE"]
    endpoint: str = Field(max_length=500)
    description: str = Field(default="", max_length=1000)


class SkillInput(ConfigInput):
    version: Name
    description: str = Field(min_length=1, max_length=10000)


class ProfileInput(ConfigInput):
    model_id: int
    prompt: str = Field(min_length=1, max_length=10000)
    mcp_ids: list[int] = Field(default_factory=list, max_length=100)
    skill_ids: list[int] = Field(default_factory=list, max_length=100)


def now():
    return int(time.time())


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def database():
    with engine.begin() as connection:
        yield connection


DB = Annotated[Connection, Depends(database)]


def row(connection, statement):
    item = connection.execute(statement).mappings().first()
    return dict(item) if item else None


def rows(connection, statement):
    return [dict(item) for item in connection.execute(statement).mappings()]


def fail(status, message):
    raise HTTPException(status, message)


def audit(connection, request, kind, actor, action, target="", success=True):
    connection.execute(insert(logs).values(kind=kind, actor=actor, action=action, target=target,
                                           success=success, ip=client_ip(request),
                                           agent=request.headers.get("user-agent", "")[:255], created=now()))


def client_ip(request):
    return request.client.host[:64] if request.client else ""


def rate_limit(connection, request, action, email, limit=8):
    recent = connection.scalar(select(func.count()).select_from(logs).where(
        logs.c.created >= now() - 900, logs.c.action == action,
        or_(logs.c.ip == client_ip(request), logs.c.actor == email)))
    if recent >= limit:
        fail(429, "请求过于频繁，请稍后重试")


def public_user(user):
    return {key: user[key] for key in ("id", "username", "email", "name", "active", "role_id")}


def current(request: Request, connection: DB):
    token = request.cookies.get(COOKIE)
    user = None
    if token:
        user = row(connection, select(users).join(sessions).where(
            sessions.c.token == digest(token), sessions.c.expires > now(), users.c.active.is_(True)))
    if user is None:
        fail(401, "请登录后继续")
    role = row(connection, select(roles).where(roles.c.id == user["role_id"]))
    return {**public_user(user), "permissions": role["permissions"] if role else []}


Current = Annotated[dict, Depends(current)]


def allows(user, permission):
    return "*" in user["permissions"] or permission in user["permissions"]


def require(user, permission):
    if not allows(user, permission):
        fail(403, "当前账号没有此权限")


@app.middleware("http")
async def enforce_origin(request: Request, call_next):
    if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
        origin = request.headers.get("origin")
        expected = os.getenv("PUBLIC_ORIGIN", str(request.base_url).rstrip("/"))
        if ((origin and origin.rstrip("/") != expected.rstrip("/"))
                or request.headers.get("sec-fetch-site") == "cross-site"):
            return JSONResponse({"detail": "请求来源无效"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, error):
    return JSONResponse({"detail": [{"loc": item["loc"], "msg": item["msg"]} for item in error.errors()]},
                        status_code=422)


@app.exception_handler(IntegrityError)
async def integrity_error(_request, _error):
    return JSONResponse({"detail": "数据冲突，请刷新后重试"}, status_code=409)


@app.get("/api/health")
def health(connection: DB):
    connection.scalar(select(1))
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=201)
def register(data: Registration, request: Request, connection: DB):
    email = data.email.lower()
    username = data.username.lower()
    if username == "admin" or re.fullmatch(r"user_[0-9]+", username):
        fail(409, "此用户名已保留，请选择其他用户名")
    rate_limit(connection, request, "注册申请", username)
    if connection.scalar(select(users.c.id).where(users.c.username == username)):
        fail(409, "用户名已被使用")
    if not connection.scalar(select(users.c.id).where(users.c.email == email)):
        connection.execute(insert(users).values(name=data.name, username=username, email=email,
                                                password=passwords.hash(data.password), active=False))
    audit(connection, request, "operations", username, "注册申请")
    return {"message": "申请已提交，请等待管理员启用账号"}


@app.post("/api/auth/login")
def login(data: SignIn, request: Request, response: Response, connection: DB):
    username = data.username.lower()
    rate_limit(connection, request, "登录失败", username)
    user = row(connection, select(users).where(users.c.username == username))
    try:
        valid = passwords.verify(user["password"] if user else dummy_password, data.password)
    except VerificationError:
        valid = False
    if not user or not valid or not user["active"]:
        audit(connection, request, "login", username, "登录失败", success=False)
        return JSONResponse({"detail": "用户名或密码有误，或账号尚未启用"}, status_code=401)
    token = secrets.token_urlsafe(32)
    duration = 30 * 86400 if data.remember else 12 * 3600
    previous = request.cookies.get(COOKIE)
    connection.execute(delete(sessions).where(or_(sessions.c.expires <= now(), sessions.c.token == digest(previous or ""))))
    connection.execute(insert(sessions).values(token=digest(token), user_id=user["id"], expires=now() + duration))
    audit(connection, request, "login", username, "登录成功")
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=duration if data.remember else None,
                        secure=os.getenv("SECURE_COOKIE", "0") == "1" or request.url.scheme == "https")
    return {"message": "登录成功"}


@app.get("/api/auth/me")
def me(user: Current):
    return user


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, connection: DB, user: Current):
    connection.execute(delete(sessions).where(sessions.c.token == digest(request.cookies[COOKIE])))
    audit(connection, request, "login", user["username"], "退出登录")
    response.delete_cookie(COOKIE)
    return {"message": "已退出登录"}


def send_reset(email, token):
    link = os.environ["PUBLIC_ORIGIN"].rstrip("/") + "/reset#" + urlencode({"token": token})
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = email
    message["Subject"] = "TestAgent 密码重置"
    message.set_content(f"请在 30 分钟内打开以下链接重置密码。\n{link}")
    with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "465")), timeout=8) as server:
        if os.getenv("SMTP_USER"):
            server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        server.send_message(message)


@app.post("/api/auth/forgot")
def forgot(data: EmailInput, request: Request, connection: DB):
    email = data.email.lower()
    if not all(os.getenv(key) for key in ("SMTP_HOST", "SMTP_FROM", "PUBLIC_ORIGIN")):
        fail(503, "密码重置邮件尚未配置，请联系管理员")
    rate_limit(connection, request, "申请重置密码", email, 4)
    audit(connection, request, "login", email, "申请重置密码")
    user = row(connection, select(users.c.id).where(users.c.email == email, users.c.active.is_(True)))
    if user:
        token = secrets.token_urlsafe(32)
        try:
            send_reset(email, token)
        except (OSError, smtplib.SMTPException, KeyError, ValueError):
            logging.getLogger(__name__).warning("SMTP password reset delivery failed")
        else:
            connection.execute(delete(resets).where(or_(resets.c.user_id == user["id"], resets.c.expires <= now())))
            connection.execute(insert(resets).values(token=digest(token), user_id=user["id"], expires=now() + 1800))
    return {"message": "如果账号可用，重置链接将发送至该邮箱"}


@app.post("/api/auth/reset")
def reset(data: ResetInput, request: Request, connection: DB):
    token = digest(data.token)
    item = row(connection, select(resets).join(users).where(
        resets.c.token == token, resets.c.expires > now(), users.c.active.is_(True)))
    if not item or not connection.execute(delete(resets).where(resets.c.token == token)).rowcount:
        fail(400, "重置链接无效或已过期")
    connection.execute(update(users).where(users.c.id == item["user_id"]).values(password=passwords.hash(data.password)))
    connection.execute(delete(sessions).where(sessions.c.user_id == item["user_id"]))
    audit(connection, request, "login", str(item["user_id"]), "完成密码重置")
    return {"message": "密码已更新，请重新登录"}


@app.get("/api/users")
def list_users(connection: DB, user: Current):
    require(user, "*")
    people = rows(connection, select(users, roles.c.name.label("role_name"), roles.c.permissions).outerjoin(
        roles, users.c.role_id == roles.c.id).order_by(users.c.id.desc()))
    return [public_user(person) | {"role_name": person["role_name"], "protected": "*" in (person["permissions"] or [])}
            for person in people]


@app.get("/api/people")
def list_people(connection: DB, user: Current):
    if allows(user, "*") or allows(user, "project.create") or connection.scalar(
            select(projects.c.id).where(projects.c.owner_id == user["id"]).limit(1)):
        return rows(connection, select(users.c.id, users.c.name).where(users.c.active.is_(True)).order_by(users.c.name))
    return [{"id": user["id"], "name": user["name"]}]


@app.put("/api/users/{identity}")
def edit_user(identity: int, data: UserInput, request: Request, connection: DB, user: Current):
    require(user, "*")
    target = row(connection, select(users).where(users.c.id == identity))
    if not target:
        fail(404, "用户不存在")
    role = row(connection, select(roles).where(roles.c.id == data.role_id))
    if data.role_id is not None and not role:
        fail(422, "权限角色不存在")
    old_role = row(connection, select(roles).where(roles.c.id == target["role_id"]))
    if old_role and "*" in old_role["permissions"]:
        fail(409, "管理员账号通过部署命令维护")
    if role and "*" in role["permissions"]:
        fail(409, "管理员账号通过部署命令维护")
    if not data.active and connection.scalar(select(projects.c.id).where(projects.c.owner_id == identity).limit(1)):
        fail(409, "请先转移此账号负责的项目")
    connection.execute(update(users).where(users.c.id == identity).values(**data.model_dump()))
    if not data.active:
        connection.execute(delete(sessions).where(sessions.c.user_id == identity))
        connection.execute(delete(resets).where(resets.c.user_id == identity))
    audit(connection, request, "operations", user["username"], "更新用户", target["username"])
    return {"message": "用户已更新"}


@app.get("/api/roles")
def list_roles(connection: DB, user: Current):
    require(user, "*")
    return {"items": rows(connection, select(roles).order_by(roles.c.id)), "permissions": PERMISSIONS}


@app.post("/api/roles")
@app.put("/api/roles/{identity}")
def save_role(data: RoleInput, request: Request, connection: DB, user: Current, identity: int = 0):
    require(user, "*")
    if set(data.permissions) - PERMISSIONS.keys():
        fail(422, "权限项无效")
    values = {"name": data.name, "permissions": sorted(set(data.permissions))}
    if identity:
        role = row(connection, select(roles).where(roles.c.id == identity))
        if not role:
            fail(404, "角色不存在")
        if "*" in role["permissions"]:
            fail(409, "内置管理员角色不可修改")
        connection.execute(update(roles).where(roles.c.id == identity).values(**values))
    else:
        identity = connection.execute(insert(roles).values(**values)).inserted_primary_key[0]
    audit(connection, request, "operations", user["username"], "保存权限角色", data.name)
    return {"id": identity}


def project_scope(user):
    if allows(user, "*"):
        return projects.c.id.is_not(None)
    return or_(projects.c.owner_id == user["id"], projects.c.id.in_(
        select(members.c.project_id).where(members.c.user_id == user["id"])))


def project_details(connection, item):
    item["members"] = rows(connection, select(users.c.id, users.c.name, users.c.active).join(
        members, members.c.user_id == users.c.id).where(members.c.project_id == item["id"]).order_by(users.c.name))
    item["member_ids"] = [person["id"] for person in item["members"]]
    return item


@app.get("/api/projects")
def list_projects(connection: DB, user: Current):
    return rows(connection, select(projects, users.c.name.label("owner_name")).join(
        users, users.c.id == projects.c.owner_id).where(project_scope(user)).order_by(projects.c.id.desc()))


@app.get("/api/projects/{identity}")
def get_project(identity: int, connection: DB, user: Current):
    item = row(connection, select(projects, users.c.name.label("owner_name")).join(
        users, users.c.id == projects.c.owner_id).where(project_scope(user), projects.c.id == identity))
    if not item:
        fail(404, "项目不存在")
    return project_details(connection, item)


@app.post("/api/projects")
@app.put("/api/projects/{identity}")
def save_project(data: ProjectInput, request: Request, connection: DB, user: Current, identity: int = 0):
    if identity:
        existing = get_project(identity, connection, user)
        if existing["owner_id"] != user["id"]:
            require(user, "*")
        owner_id = data.owner_id or existing["owner_id"]
    else:
        require(user, "project.create")
        owner_id = data.owner_id or user["id"]
        if owner_id != user["id"]:
            require(user, "*")
    member_ids = set(data.member_ids) - {owner_id}
    people = member_ids | {owner_id}
    active = set(connection.scalars(select(users.c.id).where(users.c.id.in_(people), users.c.active.is_(True))))
    previous_members = set(existing["member_ids"]) if identity else set()
    if owner_id not in active or people - active - previous_members:
        fail(422, "负责人及成员必须是已启用账号")
    values = data.model_dump(exclude={"member_ids", "owner_id"}) | {"owner_id": owner_id}
    if identity:
        connection.execute(update(projects).where(projects.c.id == identity).values(**values))
        connection.execute(delete(members).where(members.c.project_id == identity))
    else:
        identity = connection.execute(insert(projects).values(**values, created=now())).inserted_primary_key[0]
    if member_ids:
        connection.execute(insert(members), [{"project_id": identity, "user_id": member} for member in member_ids])
    audit(connection, request, "operations", user["username"], "保存项目", f"#{identity} {data.name}")
    return {"id": identity}


@app.get("/api/config/{kind}")
def list_configs(kind: Kind, connection: DB, user: Current):
    require(user, "ai.manage")
    return rows(connection, select(configs).where(configs.c.kind == kind).order_by(configs.c.id.desc()))


@app.post("/api/config/{kind}")
@app.put("/api/config/{kind}/{identity}")
def save_config(kind: Kind, data: ModelInput | McpInput | SkillInput | ProfileInput,
                request: Request, connection: DB, user: Current, identity: int = 0):
    require(user, "ai.manage")
    expected = {"models": ModelInput, "mcp": McpInput, "skills": SkillInput, "profiles": ProfileInput}
    if not isinstance(data, expected[kind]):
        fail(422, "配置字段与配置类型不一致")
    details = data.model_dump(exclude={"name", "enabled"})
    if "endpoint" in details:
        try:
            endpoint = urlsplit(details["endpoint"])
            valid = endpoint.scheme == "https" and endpoint.hostname and not (
                endpoint.username or endpoint.password or endpoint.query or endpoint.fragment)
        except ValueError:
            valid = False
        if not valid:
            fail(422, "请输入不含凭据、查询参数和片段的 HTTPS 地址")
    if isinstance(data, ProfileInput):
        bindings = {"models": {data.model_id}, "mcp": set(data.mcp_ids), "skills": set(data.skill_ids)}
        for target_kind, ids in bindings.items():
            found = set(connection.scalars(select(configs.c.id).where(configs.c.kind == target_kind, configs.c.id.in_(ids))))
            if found != ids:
                fail(422, "引用的配置不存在")
    values = {"name": data.name, "enabled": data.enabled, "details": details}
    if identity:
        result = connection.execute(update(configs).where(configs.c.id == identity, configs.c.kind == kind).values(**values))
        if not result.rowcount:
            fail(404, "配置不存在")
    else:
        identity = connection.execute(insert(configs).values(**values, kind=kind, created=now())).inserted_primary_key[0]
    audit(connection, request, "operations", user["username"], f"更新配置 {kind}", data.name)
    return {"id": identity}


@app.get("/api/logs/{kind}")
def list_logs(kind: Literal["login", "operations"], connection: DB, user: Current,
              q: str = Query("", max_length=120), page: int = Query(1, ge=1, le=100000),
              success: bool | None = None, since: int | None = None, before: int | None = None):
    require(user, "audit.read")
    filters = [logs.c.kind == kind]
    if q:
        filters.append(or_(*(column.contains(q, autoescape=True) for column in (logs.c.actor, logs.c.action, logs.c.target))))
    if success is not None:
        filters.append(logs.c.success == success)
    if since is not None:
        filters.append(logs.c.created >= since)
    if before is not None:
        filters.append(logs.c.created < before)
    total = connection.scalar(select(func.count()).select_from(logs).where(*filters))
    items = rows(connection, select(logs).where(*filters).order_by(logs.c.id.desc()).limit(10).offset((page - 1) * 10))
    return {"items": items, "total": total}


@app.get("/api/overview")
def overview(connection: DB, user: Current):
    project_items = list_projects(connection, user)
    can_audit = allows(user, "audit.read")
    can_manage_ai = allows(user, "ai.manage")
    return {
        "projects": len(project_items),
        "active_projects": sum(item["status"] == "进行中" for item in project_items),
        "models": connection.scalar(select(func.count()).select_from(configs).where(configs.c.kind == "models")) if can_manage_ai else None,
        "members": connection.scalar(select(func.count()).select_from(users).where(users.c.active.is_(True))) if allows(user, "*") else None,
        "recent_projects": project_items[:5],
        "activity": list_logs("operations", connection, user, q="", page=1, success=None, since=None)["items"][:5] if can_audit else [],
    }


DIST = ROOT / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            fail(404, "接口不存在")
        return FileResponse(DIST / "index.html")
