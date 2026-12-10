# TestAgent AI 测试平台

TestAgent 使用 Vue 3、Vite、FastAPI 和 SQLAlchemy。初次运行默认使用 SQLite。产品范围、截图分析与修订记录见 [一期需求](docs/requirements.md)。

## 本地运行

在仓库根目录执行。需要 Python 3.11+ 和 Node.js 22+。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/alembic upgrade head
.venv/bin/python -m backend.admin admin admin@example.com
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 3000
```

打开 `http://127.0.0.1:3000`。使用用户名和密码登录。管理员创建命令会交互读取密码。隔离的预览环境可用 `.venv/bin/python -m backend.admin --preview` 初始化演示账号，命令会交互读取预览密码。已有账号迁移后用户名为 `user_<用户 ID>`，可在用户管理查看。普通账号从注册页申请，管理员在「用户管理」中启用。通过「权限管理」创建授权角色，再分配给用户。管理员由部署命令创建。

前后端分开开发时，后端使用 `--port 8765`，另一个终端运行 `npm --prefix frontend run dev`。Vite 将 `/api` 代理给后端。API 文档位于 `/api/docs`。

## 密码找回

在服务环境配置 `PUBLIC_ORIGIN`（用户访问的完整源，如 `https://testagent.example.com`）、`SMTP_HOST`、`SMTP_FROM`。SMTP 使用 TLS，默认端口为 `465`，可用 `SMTP_PORT` 覆盖。SMTP 要求鉴权时，配置 `SMTP_USER` 与 `SMTP_PASSWORD`。密码重置链接有效期 30 分钟，使用一次后失效，并撤销旧会话。部署在 HTTPS 反向代理之后时，设置 `SECURE_COOKIE=1`，并确保公网只通过 HTTPS 访问。

## SQLite 与 MySQL

默认数据库为仓库根目录下的 `testagent.db`。通过 `DATABASE_URL` 覆盖，例如为 MySQL 8 设置 `mysql+pymysql://用户:密码@主机:3306/testagent?charset=utf8mb4`。在空的目标数据库上执行 `alembic upgrade head` 即可创建结构。连接字符串通过部署用的环境变量注入。已有 SQLite 数据需单独迁移、校验外键和行数后再切换连接。

模型中心记录协议、模型标识、地址及凭据环境变量名。MCP、Skills 和模型角色支持登记与绑定。当前版本的 AI 配置用于管理和审计，运行期调用由后续的测试执行模块接入。

## 验证

```bash
.venv/bin/python -m pytest -q
npm --prefix frontend run build
```

接口测试使用临时 SQLite 数据库，覆盖账号审批、登录与退出、会话保持、权限范围、项目成员隔离、审计记录、AI 配置绑定，以及一次性密码重置与会话撤销。
