# Windows 开发环境配置

这是从 GitHub 下载项目或换电脑时的配置入口。以下 PowerShell 命令均在包含 manage.py 的项目根目录运行；SQL 则在 MySQL Workbench 的查询窗口或 mysql 客户端内运行。本机项目目录是 D:/BS/oral-history，换电脑时用实际路径。

## 1. 准备项目和运行环境

从 [GitHub 仓库](https://github.com/lxdhx/oral-history-demo) 下载包含本配置指南的版本，解压或克隆到任意目录，再进入含 manage.py 的那一级。新环境需要能访问 PyPI；街巷素材转写和语义搜索、录音工具及 AI 自检另外需要模型文件。请先从官网下载并安装 [Python 3.10 64 位](https://www.python.org/downloads/release/python-31011/) 和 [MySQL Community Server 8.4](https://dev.mysql.com/downloads/mysql/)，在安装 MySQL 时记好有建库权限的账号及密码。Workbench 可选。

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

项目升级后先停止旧服务，再运行迁移。街巷素材的迁移会建表并导入 8 段内置演示录音及其 51 个片段。已有 5 段的旧库运行 `migrate` 时，`0003_long_stories` 只添加 3 段长录音和 36 个片段。不要删除项目提供的 `samples/` 目录，演示 WAV 文件仍从这里读取。迁移后的表名和用途见 [MySQL 数据表](DATABASE.md)。

~~~powershell
./.venv/Scripts/python.exe manage.py check --database default
./.venv/Scripts/python.exe manage.py migrate
./.venv/Scripts/python.exe manage.py showmigrations
./.venv/Scripts/python.exe manage.py createsuperuser
./.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000
~~~

每条命令成功后再执行下一条。showmigrations 中内置应用和 `street_archive` 下的 `0001_initial`、`0002_import_samples` 都应标为 [X]。首次使用才运行 createsuperuser，自设网站管理员用户名和密码。打开 [访客首页](http://127.0.0.1:8000/) 或 [管理后台](http://127.0.0.1:8000/admin/)。如旧预览还在运行，停止旧进程再启动新版；首页、后台和内置演示不依赖 AI 模型即可浏览。

完成首次配置和迁移后，日常双击项目根目录的 start.bat。脚本先检查 MySQL，再把网站启动到后台。启动成功后窗口会自动退出，仍可打开 [访客首页](http://127.0.0.1:8000/)。启动失败时窗口会保留提示；后台服务的输出和报错可在项目根目录的 local-server.log 查看。

在 [片段搜索页](http://127.0.0.1:8000/search/) 选《桥头的早市》，输入「几点开始摆摊？」可以检查原文、时间和片段播放器是否正常。演示原稿和时间戳由迁移导入 MySQL，播放使用项目自带的 WAV，无需安装语音合成工具。

要停站时双击 stop.bat。它只停止由本项目启动脚本开启的服务，不影响 MySQL。通过前面的 runserver 命令手动启动的服务，要在原窗口按 Ctrl+C 停止。若端口 8000 被旧服务占用，请先停止旧服务。改代码后可以先双击 stop.bat，再双击 start.bat；浏览器仍显示旧样式时按 Ctrl+F5 刷新。

### 试用街巷素材后台

1. 登录并打开 [街巷素材管理](http://127.0.0.1:8000/admin/street_archive/recording/)，点「上传草稿」，或在控制台点「上传草稿」。
2. 填标题、主题和简介，上传 `samples/morning-market.wav`，点「保存并继续编辑」。确认用访客窗口打开「听录音」仍找不到这条草稿。
3. 准备好第 5 节列出的模型，点「生成转写稿」，等待页面返回。逐段试听校对，点「保存并继续编辑」，再点「发布到街巷回忆」。
4. 用未登录的浏览器窗口查看新素材、原稿、搜索结果。点「下架」后，确认素材消失且原来的播放链接不可访问。试用真实访谈时，发布前请确认内容可以公开。

超级管理员可以完成全部操作。分配给普通后台账号时，启用「职员状态」，并在用户或权限组中授予 `street_archive` 下的 `add_recording`、`view_recording`、`change_recording`、`view_segment`、`change_segment` 权限。

## 5. 模型与 AI 自检

街巷后台用 faster-whisper 生成带时间戳的转写稿。发布时用 BGE 对校对后的文字生成搜索向量。仅使用街巷公开语义搜索时，准备好 [README 中列出的 BGE 文件](../README.md#ai-模型) 即可。

### 启用相邻句检索和重排

要复现新版效果，在项目根目录按下表放好两份额外的文件。仓库忽略 `models/`，换机时也可以从旧电脑复制整个 `models/bge-reranker-base/`。不要覆盖原有 `bge-small-zh-v1.5` 目录。

| 固定版本下载与目标路径 | 字节数 | SHA-256 |
| --- | ---: | --- |
| [models/bge-reranker-base/tokenizer.json](https://huggingface.co/Xenova/bge-reranker-base/resolve/280bcc27a84e0b898c251e06fddb25171bd9b101/tokenizer.json) | 17098079 | `48564c5c7d3fa64d85d95e65414a542385f88b0f128fd8d4163fd7a57f2be05c` |
| [models/bge-reranker-base/onnx/model_quantized.onnx](https://huggingface.co/Xenova/bge-reranker-base/resolve/280bcc27a84e0b898c251e06fddb25171bd9b101/onnx/model_quantized.onnx) | 279301077 | `dd98f3e67837d23210a6b7550c08cced4f61845b940ac45be3565840a10f3244` |

~~~powershell
Get-FileHash -Algorithm SHA256 models/bge-reranker-base/tokenizer.json,models/bge-reranker-base/onnx/model_quantized.onnx
./.venv/Scripts/python.exe -X utf8 scripts/check_environment.py
~~~

自检应显示“重排模型通过自检”。只加这个模型无需装新库、迁移或重建向量。用 `stop.bat` 关闭旧服务，再用 `start.bat` 启动。在全部演示录音中搜「谁开车？」应找到 00:15.94 的驾驶室片段，搜「谁开公交车」应无结果。要复测全部问题，按[评测说明](SEARCH_EVALUATION.md#相邻句检索与重排)运行脚本。

默认启用。若在 `.env` 写入 `SEARCH_RERANK_ENABLED=0` 并重启，或本地缺文件，搜索会使用旧版混合检索。运行出错时也会回退，日志可查 `Reranking unavailable`。向量模型另有独立的文字回退。网页能打开不代表重排已启用。

从 `2d31355` 更新后，无需更换模型、重建索引、安装新依赖或执行新迁移。重启后搜「观众在哪儿看水上竞速？」检查石阶看龙舟的片段；选《广场上的露天电影》搜「小朋友为啥要坐头排？」应先听到占座段。新版普通单句检索、动态门槛和播放位置纠偏随重排一起启用。按[实测说明](SEARCH_QUALITY.md)运行 `./.venv/Scripts/python.exe -B -X utf8 scripts/evaluate_search.py --quality` 可复测当前版本。

### 初始化片段向量

全新安装、升级旧库或恢复备份后，完成第 4 节的迁移，在项目根目录另开 PowerShell 运行以下命令。

~~~powershell
./.venv/Scripts/python.exe manage.py index_recordings
~~~

只处理已发布且缺少向量的片段。全新演示库首次应更新 51 个片段。已有 15 个索引的旧库升级后应补建 36 个，再次运行应为 0。后台发布新录音时自动建索引。更换语义模型后，停止旧服务，确认代码与新模型兼容，运行 `./.venv/Scripts/python.exe manage.py index_recordings --rebuild` 重建所有已发布片段的索引，再启动网站。

如果只缺索引，搜索时会临时计算并缓存，首次查询可能较慢，访客查询不会写入数据库。若页面提示「语义搜索暂时不可用」，可继续按原文和关键词查找。核对 BGE 文件和依赖，补建索引，重启网站后再试。

在仍有完整演示素材的库中，打开[片段搜索页](http://127.0.0.1:8000/search/)，选择「全部录音」，输入「船上的人靠什么信号统一动作？」。确认能找到《河边的端午》00:10.25，并能播放鼓点配合下桨的片段。更多问法见[检索对照表](SEARCH_EVALUATION.md)。

使用 [录音工具](http://127.0.0.1:8000/tools/) 前，按 [README 的模型文件清单](../README.md#ai-模型) 准备 `models/` 下的 faster-whisper、BGE-small 和可选 BGE-Reranker 模型。服务不联网下载模型。首次试用可上传项目自带的 `samples/morning-market.wav`，转写完成后输入「早市几点出摊？」并播放结果。

录音工具用 Django 已有的会话表关联当前浏览器和录音，无需新增迁移。上传的音频与转写、检索数据保存在项目的 `media/recording-tools/`，不会进入 Git，也不会加入 `samples/catalog.json`。结果在 24 小时后不可访问；过期文件在下一次通过文件表单校验的上传时清理。用户也可用工具页的「清除我的录音和转写稿」删除当前结果。

下列命令验证转写、向量和可选重排模型。

~~~powershell
./.venv/Scripts/python.exe -X utf8 scripts/check_environment.py
~~~

该脚本只检查本地模型和样音，不验证 MySQL。数据库应单独用第 4 节检查。

升级到句子匹配版本时，已有完整向量的数据库无需重建。重启本地服务后，在《巷口那部公用电话》里搜「父亲的工作是什么」，检查 00:59.67 处的木工原句是否高亮。句子向量由现有 BGE 模型在搜索时按需计算并临时缓存，数据库仍保存片段向量。

个人录音与街巷搜索共用 `config/fragment_search.py`。本次统一算法沿用现有依赖和个人录音 JSON 格式。旧录音可以直接搜索，重新上传才会使用新的简体中文转写提示。之前还没有长录音的库仍需完成第 4 节迁移和本节的 `index_recordings`。

验收时在个人录音工具上传 `samples/alley-phone.wav`，先问「哪里能打电话」，再问「父亲的工作是什么」。应分别定位到开头和约 1 分钟处。点击播放核对原声，自动转写可能出现同音字。若上传后模型暂不可用，已有转写稿仍能通过文字检索。

从已包含 8 段录音和统一检索的版本升级到礼物检索版本，重启服务即可。无需额外迁移、安装模型或重建索引。搜索“生日那天爸爸送了我什么”应依次出现 01:43.31 的礼物线索与 01:59.67 的后续补充。个人上传的时间以实际转写为准。见[答辩演示步骤](DEFENSE_SEARCH.md)。

从礼物检索版本升级到判断依据版本，沿用现有模型、数据库和片段索引。已通过 `start.bat` 启动的服务需要先运行 `stop.bat` 再启动。选《裁缝铺的蓝布帘》，搜“老师傅怎么知道有没有客人？”应在 00:00.00 看到铜钱响的原句高亮。若页面提示仅按文字查找，先核对 BGE 文件。见[检索对照](SEARCH_EVALUATION.md#裁缝铺的判断依据)。

### 模型下载慢或报错

README 的模型地址固定到具体版本；网页能打开，不代表大文件也能下载。若出现超时或 502，可用能访问 Hugging Face 的网络重试下表链接，或从旧电脑复制需要的完整模型目录。把文件按 README 中的目录结构放好，再运行 `scripts/check_environment.py`。不要把 HTML 错误页保存成模型文件。

| 大文件（官方直链） | 大小（字节） | SHA-256 |
| --- | ---: | --- |
| [faster-whisper 的 model.bin](https://huggingface.co/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/model.bin) | 145217532 | `d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9` |
| [BGE 的 onnx/model_quantized.onnx](https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/onnx/model_quantized.onnx) | 24010842 | `15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc` |

可以在 PowerShell 用 `Get-FileHash -Algorithm SHA256 -LiteralPath models/faster-whisper-base/model.bin` 核对哈希；BGE 文件同样检查。完整模型仍需要 README 列出的 JSON 和词表文件。

## 6. 运行自动化测试

从 `f1197bd` 更新到通用问句改写版，无需新模型、依赖、迁移或索引重建。重启服务后，在全部演示录音中搜「给车胎充气的工具在哪儿？」应首先看到修车铺 00:22.68，标注「问句改写」。需要上面的重排模型。用 `./.venv/Scripts/python.exe -B -X utf8 scripts/evaluate_search.py --rewrite` 对比改写前后结果，详见[对照报告](SEARCH_REWRITE.md)。

从通用问句改写版升级到证据验证版，同样无需更改 `.env`、模型、依赖、数据库或索引。已启动的服务先用 `stop.bat` 关闭，再用 `start.bat` 启动。选《巷口那部公用电话》，问「爸爸约在晚上几点来电？」应高亮晚上七点，问「爸爸在工地每天几点下班？」应无匹配片段。完整复测运行 `./.venv/Scripts/python.exe -B -X utf8 scripts/evaluate_evidence.py`，见[结果和适用范围](SEARCH_EVIDENCE.md)。

从证据验证版升级到通用对象关系上下文补查版，无需更换模型、安装新依赖、执行数据库迁移或重建索引。重启服务后，选《每周三来的流动图书车》，问「流动图书车是谁开的？」应返回老许从驾驶室下来的间接线索。补查只在同一录音内进行，不会把其他录音的人物混入结果。完整测试运行 `./.venv/Scripts/python.exe -B -X utf8 manage.py test config street_archive --settings=config.settings_test`，当前共 67 项。检索还增加了只在单次请求内生效的向量复用，不需要额外配置。

从对象关系补查版升级到答案存在性判断版，无需更换模型、安装新依赖、执行数据库迁移或重建索引。重启服务后，可在《东街的粮站》搜索「东街一共有多少户人家？」确认留空，在《每周三来的流动图书车》搜索「老许开车开了几年？」确认不会把借书时长当成开车时长，在《巷口那部公用电话》搜索「爸爸的工资是多少？」确认仍然留空。完整测试运行同一条命令，当前共 67 项。新检查只读取原句和问题，不修改数据库中的录音、片段或向量。

~~~powershell
./.venv/Scripts/python.exe manage.py test config street_archive --settings=config.settings_test
~~~

测试配置使用内存 SQLite，不连接 MySQL，也不需要下载模型。默认的 Django 测试命令会尝试创建 `test_oral_history`；按本指南配置的 MySQL 项目账号无权创建这个测试库，出现 1044 时直接改用上面的命令，不用扩大项目账号权限。MySQL 建表和连接要单独按第 4 节验证，真实模型按第 5 节验证。

## 常见问题与迁移

| 现象 | 处理 |
| --- | --- |
| 2003 无法连接 | 确认 MySQL 服务已启动，检查 DB_HOST、DB_PORT；在 Windows 可用 Test-NetConnection 127.0.0.1 -Port 3306 测试。 |
| 1045 访问被拒绝 | 核对 DB_USER、DB_PASSWORD 和 MySQL 账号的主机部分。可用 mysql -h 127.0.0.1 -P 3306 -u oral_history_app -p oral_history 让客户端交互式询问密码。 |
| 1049 找不到库 | 确认已创建 DB_NAME 对应的库。 |
| 1142 权限不足 | 让有权限的用户检查项目库授权，应用账号不需要全局权限。 |
| 表不存在 | 确认连接的是项目库，再运行 manage.py migrate。 |

旧的 db.sqlite3 是历史文件，Django 现在只使用 MySQL，migrate 会按项目迁移建表并导入内置演示，不会从 SQLite 导入旧账号或其他数据。当前初版检查过旧库，没有需要迁移的管理员、权限组或后台记录。以后换电脑若只要空库，按本页建库即可；如要保留账号或业务数据，用 MySQL Workbench 的 Data Export / Data Import 迁移项目库，并按原相对路径复制有权转移的 `media/street-archive/`。换机时如果计划导入完整项目库，先将备份导入空的项目数据库，再运行 `manage.py migrate` 补齐未执行的迁移，避免和提前导入的示例重复。不要将数据库导出、真实访谈、.env 或模型上传到 GitHub。

## 给接手项目的人或 AI

以本文件、.env.example、requirements.txt 和 config/settings.py 为准。配置步骤依次是装依赖、启动 MySQL、建项目库和账号、填 .env、检查连接、迁移、按第 5 节准备模型并补建索引、启动。跑测试用第 6 节的命令；继续开发前查看 README 的文件入口和 [更新记录](CHANGELOG.md)，区分历史版本的实现和当前代码。从本地项目读取文件即可，不依赖旧对话或旧电脑的绝对路径。涉及真实密码时由用户在本机输入，不需要贴到对话里。只有数据库检查和迁移通过，才能确认 MySQL 已配置；首页打开不能证明数据库已连接。数据库更改和 GitHub 提交是两件事；每版需要用户明确同意后再提交或推送。
