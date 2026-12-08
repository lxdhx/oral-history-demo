# Windows 开发环境配置

这是从 GitHub 下载项目或换电脑时的配置入口。以下 PowerShell 命令均在包含 manage.py 的项目根目录运行；SQL 则在 MySQL Workbench 的查询窗口或 mysql 客户端内运行。本机项目目录是 D:/BS/oral-history，换电脑时用实际路径。

## 1. 准备项目和运行环境

从 GitHub 私有仓库下载包含本配置指南的版本（需要仓库访问权限），解压或克隆到任意目录，再进入含 manage.py 的那一级。新环境需要能访问 PyPI；录音工具和 AI 自检另外需要模型文件。请先从官网下载并安装 [Python 3.10 64 位](https://www.python.org/downloads/release/python-31011/) 和 [MySQL Community Server 8.4](https://dev.mysql.com/downloads/mysql/)，在安装 MySQL 时记好有建库权限的账号及密码。Workbench 可选。

本项目使用 64 位 Python 3.10、Django 5.2 和 MySQL Community Server 8.4。MySQL Workbench 是客户端，不能代替 MySQL Server。不要复制旧电脑的 .venv；用 Python 3.10 重建。

~~~powershell
python -c "import sys, struct; assert sys.version_info[:2] == (3, 10) and struct.calcsize('P') == 8, '需要 64 位 Python 3.10'; print(sys.executable)"
python -m venv .venv
./.venv/Scripts/python.exe -m pip install --upgrade pip
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m pip check
~~~

Windows 上的 mysqlclient 提供 CPython 3.10 x64 预编译包。若 pip 试图从源码编译，可先确认使用的是 64 位 CPython 3.10，并更新该虚拟环境的 pip。

## 本机首次配置的快捷方式

安装依赖后，如果 MySQL 8.4 已在本机 3306 端口运行，且还没有项目库、项目账号或 .env，可在自己的 PowerShell 中运行：

~~~powershell
./.venv/Scripts/python.exe scripts/setup_local_mysql.py
~~~

按提示输入有建库和授权权限的 MySQL 账号及密码。脚本会生成独立的项目账号密码、写入被 Git 忽略的 .env、运行迁移和数据库检查。它不会保存建库账号的密码。成功后直接按第 4 节创建网站管理员并启动；自定义主机、端口或已有项目库时，请走下方手动配置步骤。

## 2. 建库与授予项目账号权限

启动 MySQL Server。Windows 服务名以实际安装为准，本机是 MySQL84。默认连接地址为 127.0.0.1:3306。用有建库和授权权限的 MySQL 账号登录 Workbench，执行下列 SQL。把密码占位符替换成你自己生成的强密码；不要照抄占位符。应用账户只授予项目库的权限，供 Django 迁移创建表和日常读写。

~~~sql
CREATE DATABASE IF NOT EXISTS oral_history CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'oral_history_app'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_YOUR_PASSWORD';
GRANT ALL PRIVILEGES ON oral_history.* TO 'oral_history_app'@'127.0.0.1';
~~~

如果库或账号已存在，先确认属于这个项目。账号已存在且密码可用时跳过 CREATE USER；不要删除库或重置其他项目的账号。自定义库名、用户名或端口时，下一步填入对应值。授权中的主机表示连接来源，以上示例适用于 Django 和 MySQL 在同一台电脑的情况。

## 3. 填写本机配置

~~~powershell
if (!(Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
~~~

在项目根目录编辑 .env（文件名没有 .txt），用 UTF-8 保存。DB_HOST、DB_PORT、DB_NAME、DB_USER 对应上一步的服务器、端口、库和账号；将 DB_PASSWORD 填成该 MySQL 账号的实际密码。建议用密码管理器生成随机密码。密码含空格或 # 时可加单引号；引号和反斜杠按 python-dotenv 语法转义。项目不会展开密码中的变量。操作系统环境变量优先于 .env，排查时注意终端是否有同名变量覆盖。可加稳定的 DJANGO_SECRET_KEY，避免服务重启后需要重新登录。

.env 保存真实密码，已被 Git 忽略。只共享 .env.example。MySQL 账号供程序连库，和用浏览器登录 Django 后台的账号不是一个东西。

## 4. 检查连接、建表并启动

登录后台后进入管理控制台，可按账号权限管理用户和权限组，并查看本人的近期操作。本次界面更新无需重装依赖或迁移数据库。

迁移后的表名和用途见 [MySQL 数据表](DATABASE.md)。

~~~powershell
./.venv/Scripts/python.exe manage.py check --database default
./.venv/Scripts/python.exe manage.py migrate
./.venv/Scripts/python.exe manage.py showmigrations
./.venv/Scripts/python.exe manage.py createsuperuser
./.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000
~~~

每条命令成功后再执行下一条。showmigrations 中内置应用的迁移应标为 [X]。首次使用才运行 createsuperuser，自设网站管理员用户名和密码。打开 [访客首页](http://127.0.0.1:8000/) 或 [管理后台](http://127.0.0.1:8000/admin/)。如旧预览还在运行，停止旧进程再启动新版；首页、后台和街巷回忆不需要 AI 模型。

完成首次配置和迁移后，日常双击项目根目录的 start.bat。脚本先检查 MySQL，再把网站启动到后台。启动成功后窗口会自动退出，仍可打开 [访客首页](http://127.0.0.1:8000/)。启动失败时窗口会保留提示；后台服务的输出和报错可在项目根目录的 local-server.log 查看。

在 [片段搜索页](http://127.0.0.1:8000/search/) 选《桥头的早市》，输入「几点开始摆摊？」可以检查原文、时间和片段播放器是否正常。试听、原稿和定位共用 `samples/catalog.json` 和目录内随项目提供的 WAV，不需要额外建表或安装语音合成工具。

要停站时双击 stop.bat。它只停止由本项目启动脚本开启的服务，不影响 MySQL。通过前面的 runserver 命令手动启动的服务，要在原窗口按 Ctrl+C 停止。若端口 8000 被旧服务占用，请先停止旧服务。改代码后可以先双击 stop.bat，再双击 start.bat；浏览器仍显示旧样式时按 Ctrl+F5 刷新。

## 5. 模型与 AI 自检

使用 [录音工具](http://127.0.0.1:8000/tools/) 前，按 [README 的模型文件清单](../README.md#ai-模型) 准备 `models/` 下的 faster-whisper 和 BGE 两套模型。服务不联网下载模型。首次试用可上传项目自带的 `samples/morning-market.wav`，转写完成后输入「早市几点出摊？」并播放结果。

录音工具用 Django 已有的会话表关联当前浏览器和录音，无需新增迁移。上传的音频与转写、检索数据保存在项目的 `media/recording-tools/`，不会进入 Git，也不会加入 `samples/catalog.json`。结果在 24 小时后不可访问；过期文件在下一次通过文件表单校验的上传时清理。用户也可用工具页的「清除我的录音和转写稿」删除当前结果。

如需单独验证两个模型是否正常，运行：

~~~powershell
./.venv/Scripts/python.exe -X utf8 scripts/check_environment.py
~~~

该脚本只检查本地模型和样音，不验证 MySQL。数据库应单独用第 4 节检查。

## 常见问题与迁移

| 现象 | 处理 |
| --- | --- |
| 2003 无法连接 | 确认 MySQL 服务已启动，检查 DB_HOST、DB_PORT；在 Windows 可用 Test-NetConnection 127.0.0.1 -Port 3306 测试。 |
| 1045 访问被拒绝 | 核对 DB_USER、DB_PASSWORD 和 MySQL 账号的主机部分。可用 mysql -h 127.0.0.1 -P 3306 -u oral_history_app -p oral_history 让客户端交互式询问密码。 |
| 1049 找不到库 | 确认已创建 DB_NAME 对应的库。 |
| 1142 权限不足 | 让有权限的用户检查项目库授权，应用账号不需要全局权限。 |
| 表不存在 | 确认连接的是项目库，再运行 manage.py migrate。 |

旧的 db.sqlite3 是历史文件，Django 现在只使用 MySQL，migrate 只建表，不会自动导入旧数据。当前初版检查过旧库，没有需要迁移的管理员、权限组或后台记录。以后换电脑若只要空库，按本页建库即可；如要保留账号或业务数据，用 MySQL Workbench 的 Data Export / Data Import 迁移项目库，并单独迁移有权转移的音频文件。不要将数据库导出、真实访谈、.env 或模型上传到 GitHub。

## 给接手项目的人或 AI

以本文件、.env.example、requirements.txt 和 config/settings.py 为准。配置步骤依次是装依赖、启动 MySQL、建项目库和账号、填 .env、检查连接、迁移、启动。从本地项目读取文件即可，不依赖旧对话或旧电脑的绝对路径。涉及真实密码时由用户在本机输入，不需要贴到对话里。只有数据库检查和迁移通过，才能确认 MySQL 已配置；首页打开不能证明数据库已连接。数据库更改和 GitHub 提交是两件事；每版需要用户明确同意后再提交或推送。
