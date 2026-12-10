import argparse
import getpass

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import insert, select

from backend.db import engine, roles, users
from backend.main import AccountIdentity, Password, passwords


def main():
    parser = argparse.ArgumentParser(description="创建管理员")
    parser.add_argument("username", nargs="?")
    parser.add_argument("email", nargs="?")
    parser.add_argument("--name", default="平台管理员")
    parser.add_argument("--preview", action="store_true", help="为隔离的预览数据库初始化 admin")
    args = parser.parse_args()
    if args.preview:
        if args.username or args.email:
            parser.error("--preview 使用指定的预览账号")
        username, email = "admin", "admin@example.com"
    else:
        if not args.username or not args.email:
            parser.error("请提供用户名和邮箱")
        username, email = args.username, args.email
    try:
        data = AccountIdentity(username=username, email=email, name=args.name)
        password = getpass.getpass("密码：")
        if args.preview:
            if not 8 <= len(password) <= 128:
                parser.error("预览密码须为 8–128 个字符")
        else:
            password = TypeAdapter(Password).validate_python(password)
    except ValidationError:
        parser.error("请检查用户名、邮箱和密码格式")
    username, email = data.username.lower(), data.email.lower()
    with engine.begin() as connection:
        existing = connection.execute(select(users.c.active, roles.c.permissions).outerjoin(roles).where(
            users.c.username == username)).mappings().first()
        if existing:
            if args.preview and existing["active"] and "*" in (existing["permissions"] or []):
                print("预览管理员已存在")
                return
            parser.error("该用户名已有账号")
        if connection.scalar(select(users.c.id).where(users.c.email == email)):
            parser.error("该邮箱已有账号，请使用另一个邮箱")
        role = connection.execute(select(roles).where(roles.c.name == "系统管理员")).mappings().first()
        if role and "*" not in role["permissions"]:
            parser.error("系统管理员角色名称已被占用")
        role_id = role["id"] if role else connection.execute(
            insert(roles).values(name="系统管理员", permissions=["*"])).inserted_primary_key[0]
        connection.execute(insert(users).values(username=username, email=email, name=data.name,
                                                password=passwords.hash(password),
                                                active=True, role_id=role_id))
    print("管理员账号已创建")


if __name__ == "__main__":
    main()
