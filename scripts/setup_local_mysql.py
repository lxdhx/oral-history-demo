"""Initialize the project's local MySQL database from an interactive terminal."""
import getpass
import os
from pathlib import Path
import secrets
import subprocess
import sys

import MySQLdb

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / '.env'


def migrate():
    env = os.environ.copy()
    for name in ('DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD'):
        env.pop(name, None)
    subprocess.run([sys.executable, 'manage.py', 'migrate', '--noinput'],
                   cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, 'manage.py', 'check', '--database', 'default'],
                   cwd=ROOT, env=env, check=True)
    print('MySQL 已连通，Django 数据表已就绪。')


def main():
    if ENV_FILE.exists():
        print('已存在 .env，保留现有配置。请核对它指向项目专用库后，按 docs/SETUP.md 手动检查和迁移。')
        return 1
    if not sys.stdin.isatty():
        print('请在你自己的 PowerShell 窗口交互运行此脚本。')
        return 1
    admin = input('有建库和授权权限的 MySQL 用户 [root]：').strip() or 'root'
    password = getpass.getpass('MySQL 密码（输入不显示）：')
    app_password = secrets.token_urlsafe(36)
    connection = MySQLdb.connect(host='127.0.0.1', port=3306, user=admin,
                                 passwd=password, charset='utf8mb4', connect_timeout=5)
    try:
        with connection.cursor() as cursor:
            cursor.execute('CREATE DATABASE oral_history CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci')
            cursor.execute("CREATE USER 'oral_history_app'@'127.0.0.1' IDENTIFIED BY %s", (app_password,))
            cursor.execute("GRANT ALL PRIVILEGES ON oral_history.* TO 'oral_history_app'@'127.0.0.1'")
    finally:
        connection.close()
    with ENV_FILE.open('x', encoding='utf-8') as config:
        config.write('DB_HOST=127.0.0.1\nDB_PORT=3306\nDB_NAME=oral_history\n'
                     'DB_USER=oral_history_app\nDB_PASSWORD=' + app_password +
                     '\nDJANGO_SECRET_KEY=' + secrets.token_urlsafe(48) + '\n')
    migrate()
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except MySQLdb.Error as exc:
        print(f'MySQL 操作失败（错误码 {exc.args[0]}）。未重置账号或删除已有数据库。'
              '如果部分步骤已执行，请按 docs/SETUP.md 核对后手动继续。', file=sys.stderr)
        raise SystemExit(1) from None
    except subprocess.CalledProcessError:
        print('已写入 .env，但建表或检查失败，请查看上方错误并按配置指南处理。', file=sys.stderr)
        raise SystemExit(1) from None
