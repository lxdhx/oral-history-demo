# 更新记录

## 换机接手验证

- 从 GitHub 干净克隆 `3265f02`，重新安装依赖，在独立 MySQL 8.4 库中执行迁移并导入 5 段演示录音、15 个片段。验证 Windows 启停脚本、公开页面和后台入口。
- 新增测试专用配置 `config/settings_test.py`，用内存 SQLite 运行 15 项测试，无需为应用账号授予创建测试库的权限。网站默认仍使用 MySQL。
- 补充模型大文件的固定版本直链、SHA-256 和换机复制方法。验证时 Hugging Face 大文件遇到超时和 502，使用与官方哈希一致的本机模型文件后，AI 自检、独立录音工具及街巷发布流程通过。

## 街巷素材管理界面统一

- 素材列表、上传草稿、编辑校对和操作记录沿用录音馆的米白与墨绿色。列表用不同颜色标记草稿、已发布与已下架；编辑页将生成转写、发布、下架按钮放在页面上方，保留逐段播放器和保存按钮。
- 实现：管理控制台与素材页面共用 [页头模板](../templates/admin/console_header.html)；[素材模板](../templates/admin/street_archive/recording/) 继承 Django 后台原有的搜索、筛选、表单与操作记录，[admin-recordings.css](../static/archive/admin-recordings.css) 仅作用于素材管理页面。无新增依赖和数据库迁移。
- 验证：15 项自动化测试通过；使用本机 MySQL 检查控制台、素材列表、上传、详情和操作记录均能渲染，本地服务可返回新版样式文件。

## 街巷素材后台：上传、校对、发布与下架

- 管理控制台新增「街巷素材管理」。管理员上传 WAV 保存草稿，生成带时间戳的转写稿，逐段试听校对后发布。访客可以在「街巷回忆」试听、查看原稿，用自己的话搜索片段；下架后列表、搜索和旧的公开播放链接均不可用。独立录音工具的上传仍仅限当前会话。
- 实现：[models.py](../street_archive/models.py) 将录音和转写片段分别存入 MySQL 的两张表，上传的 WAV 保存在 `media/street-archive/`。两项迁移会建表并导入 5 段内置演示，保留原播放地址和时间戳。没有增加 Python 依赖。
- [admin.py](../street_archive/admin.py) 调用现有 faster-whisper 生成稿件；发布时用 BGE 为校对后的文字生成向量。修改下架素材的转写文字会清除对应旧向量，重新发布时更新。[fragment_views.py](../config/fragment_views.py) 只查询已发布素材；完整播放和片段播放也检查状态。演示素材保留关键词匹配。
- 换机安装步骤与表文件备份见 [配置指南](SETUP.md) 和 [MySQL 数据表](DATABASE.md)。
- 验证：15 项自动化测试通过（临时 SQLite 测试库，不影响项目 MySQL）。本机 MySQL 已执行两项迁移，确认有 5 段演示录音、15 个演示片段。另用真实 MySQL 和本地模型，把早市样音当作新素材走通上传、转写、校对、发布、语义搜索与音频切片；确认下架后旧播放链接返回 404，验证用的素材已回滚。

## 独立录音工具：上传、转写与定位

- 首页将「街巷回忆」演示内容与「录音工具」分开。工具页支持上传一段中文 WAV，查看自动转写稿，用自己的话找相关片段，并按原录音时间播放或回到对应转写段落。
- 实现：[recording_tools.py](../config/recording_tools.py) 校验音频，用 faster-whisper 提取分段文字和时间戳，再用 BGE 编码并按相似度筛选搜索结果。[recording_tool_views.py](../config/recording_tool_views.py) 将文件与当前 Django 会话绑定，按时间戳从上传的 WAV 切出片段。上传内容与公开素材分开，使用已有依赖和会话表。
- 验证：`./.venv/Scripts/python.exe manage.py test config.test_recording_tools config.test_fragment_search` 共 12 项测试通过。另用本地网站上传一段新合成的会议录音，用实际模型验证转写、改换说法搜索、片段音频、无结果提示、会话隔离和清除。

## 演示素材库与素材选择

- 新增端午、早市、露天电影、修车铺四段普通话合成演示录音。加上原有粮站样音，共 5 段录音、15 个片段。
- 试听和原稿页可选素材，互相跳转时保留所选录音；搜索可限定一段或查找全部录音，结果可打开对应原稿段落。
- 实现：[素材目录](../samples/catalog.json) 集中保存素材元数据、原稿、片段时间和匹配词。[fragment_search.py](../config/fragment_search.py) 从目录加载并按所选范围匹配；[fragment_views.py](../config/fragment_views.py) 按录音 ID 和片段 ID 返回音频。新增样音按段合成并拼接，时间根据拼接位置计算。无需新依赖或迁移。
- 验证：`./.venv/Scripts/python.exe manage.py test config.test_fragment_search` 的 8 项测试通过，核对 15 个片段与对应原始 WAV 的采样数据；通过本地网址验证全部 5 段录音的切换、单段和全库搜索、跳到对应原稿，以及选错素材时的无结果提示。

## 自然语言定位试用版

- 首页新增「找录音片段」入口。搜索目前覆盖《东街的粮站》的三个片段，结果显示原文和在完整录音里的起始时间，可直接播放命中的片段。
- 实现：[fragment_search.py](../config/fragment_search.py) 保存片段原文、起止毫秒和匹配词。用本地 faster-whisper 的词级时间戳划分片段，按原稿校正文案并在片段两端留少量余量。查询按关键词和常见说法匹配，「粮站」等宽泛提问会返回多个相关片段。
- [fragment_views.py](../config/fragment_views.py) 用 Django 表单接收问题；播放时用 Python 的 wave 模块从完整 WAV 按帧切出相应片段。网页搜索不调用模型，无新增依赖或数据库迁移。
- 验证：`./.venv/Scripts/python.exe manage.py test config.test_fragment_search` 的 6 项测试通过，覆盖常见问法、无匹配和 WAV 切片。重启后用本地地址验证首页入口，两个示例分别返回原录音约 2.35 秒和 6.75 秒开始的片段。

## 访客首页内容扩展

- 丰富访客功能说明，新增《东街的粮站》样音故事，扩写录音馆介绍，明确正式访谈和自然语言定位仍在筹备。
- 实现：在 [home.html](../templates/home.html) 的两个导航区块之间加入样音故事，继续沿用 #features 和 #about 锚点。用 [home.css](../static/archive/home.css) 调整区块间距和手机端单列布局，[archive_base.html](../templates/archive_base.html) 更新 CSS 版本。未增加新路由、依赖或数据库迁移。
- 验证：重启本地服务后确认首页包含两个锚点和样音故事，更新后的 CSS 可正常访问；Django 检查通过，试听页和原稿页仍可打开。

## 本地网站改为后台启动

- 双击 start.bat 后网站在后台运行，启动窗口退出不影响访问。停止网站时用 stop.bat。
- 实现：[start.bat](../start.bat) 先检查 MySQL，再调用 [local_server.py](../scripts/local_server.py) 创建不依附于 CMD 窗口的 Python 进程。服务绑定本机 8000 端口后用 Windows 事件通知启动脚本；stop.bat 沿用按项目目录命名的关闭事件。服务输出追加到本机 local-server.log，日志不纳入 Git。
- 无新增依赖或数据库迁移。
- 验证：启动脚本所在的 CMD 进程退出后，首页、试听页和原稿页仍可访问；重复启动不会再开一个服务，执行 stop.bat 后端口停止监听，并可再次启动。

## 首页功能区精简

- 首页功能区只保留面向访客的试听和原稿入口，管理员从右上角进入后台。
- 实现：在 [home.html](../templates/home.html) 删除管理卡片，[home.css](../static/archive/home.css) 将桌面网格改成两列，手机端仍是单列；[archive_base.html](../templates/archive_base.html) 保留页头的管理链接并更新样式版本。没有新增依赖或数据库迁移。
- README 补充现有录音素材及网页检索的实现进度。
- 验证：Django 检查通过；首页功能区恰有两个访客入口，管理入口只在页头，后台登录跳转和样音响应正常。

## 首页功能入口

- 首页介绍录音馆的用途，并链接到独立的试听页 (/listen/)、原稿页 (/transcript/) 和管理后台 (/admin/)。试听页和原稿页可互相跳转，也可返回首页。
- 正式访谈和网页搜索仍在筹备。
- 沿用现有配置，无新增依赖或数据库迁移。

实现：

- [config/urls.py](../config/urls.py) 用 Django 的 TemplateView 注册 /listen/ 和 /transcript/，分别渲染 [listen.html](../templates/listen.html) 和 [transcript.html](../templates/transcript.html)。[首页模板](../templates/home.html) 用 Django 的 url 标签引用这两个命名路由，替换原来的 #listen 和 #transcript 页内锚点。
- 三个公开页面继承 [archive_base.html](../templates/archive_base.html)，共用导航、页脚和 [home.css](../static/archive/home.css)。试听页用浏览器原生 audio 播放器请求 /demo/sample.wav；Django 通过 FileResponse 返回 samples/sample-zh.wav。原稿是模板内的固定样音文案，不是实时转写结果。

验证：用本机 8000 端口确认首页指向独立路由，试听页、原稿页、样式、插画和 WAV 均正常响应；未登录访问 /admin/ 会跳到登录页。Django 的数据库检查通过。

## 管理控制台改版

- 管理员登录后进入新版控制台，首页可查看用户和权限组入口及本人的近期操作。
- 沿用 Django 后台权限和管理表单，无新增依赖或数据库迁移。

实现：[templates/admin/index.html](../templates/admin/index.html) 继承 Django 后台基础模板，加载 [admin-dashboard.css](../static/archive/admin-dashboard.css)。模板根据当前账号的权限显示用户和权限组入口，实际访问权限仍由 Django 后台校验；近期操作通过 Django 的 get_admin_log 模板标签读取当前账号最近 10 条后台日志。

## Windows 启动脚本

- 新增 start.bat 和 stop.bat，可双击启动和关闭本地网站。

实现：[start.bat](../start.bat) 先用项目虚拟环境运行 Django 数据库检查，通过后调用 [local_server.py](../scripts/local_server.py) 监听 127.0.0.1:8000。脚本按项目路径生成专用的 Windows 事件名；[stop.bat](../stop.bat) 触发该事件，关闭由本项目启动脚本开启的服务。

## 配置说明与代码整理

- 补充新电脑的 Python、MySQL 安装入口和环境检查。
- 删除 Django 模板生成的重复注释，运行逻辑不变。

## 数据库切换到 MySQL

- 已用项目账号在 MySQL 8.4 完成初始迁移并核实 10 张内置表，详见 [数据库说明](DATABASE.md)。

- 新增本机 MySQL 交互初始化脚本，用已有建库账号创建项目库和专用账号，再自动迁移。

- Django 使用 MySQL 8.4、mysqlclient 和 utf8mb4；通过项目根目录的 .env 读取连接信息。
- 增加配置模板及 Windows 换机指南，说明如何建库、建账号、迁移和排查连接问题。
- 保留旧 SQLite 文件；数据库迁移不会自动导入历史数据。样音仍由文件提供。

实现：[config/settings.py](../config/settings.py) 加载项目根目录的 .env，再用 DB_* 字段配置 Django 的 MySQL 连接。[setup_local_mysql.py](../scripts/setup_local_mysql.py) 交互读取建库账号，创建项目库和仅有该库权限的应用账号，生成本机 .env，随后运行 Django 自带的 migrate 和数据库检查。已有 .env 时脚本会退出，不覆盖配置。

## 管理登录页改版

- 登录页采用与访客首页一致的米白与墨绿色，并提供返回录音馆的入口。
- 沿用 Django 的管理员认证、错误提示和登录后的跳转，无新增依赖或数据库迁移。

实现：用 [templates/admin/login.html](../templates/admin/login.html) 覆盖 Django 后台默认登录页，单独加载 [admin-login.css](../static/archive/admin-login.css)。表单继续提交到原来的 Django 登录视图，保留 CSRF、表单错误和登录成功后的 next 跳转。

## 首页改版 1

- 新增「街巷留声」访客首页、老街插画和移动端布局。
- 首页无需登录，可试听项目自带的约 11 秒普通话合成样音；管理登录入口独立保留。
- 配置 Django 模板和静态文件目录，沿用原有 Python 依赖、模型和 SQLite 数据库，无新增迁移。
- 网页上传、校订、审核和搜索仍在后续计划中；两项 AI 能力继续通过原自检脚本验证。

实现：根路由用 Django 的 render 渲染 [home.html](../templates/home.html)，样式和老街 SVG 由 Django 静态文件机制加载。当时播放器内嵌首页，后续移到了独立试听页。

## 初版 Demo

实现：[check_environment.py](../scripts/check_environment.py) 在网站之外自检两项 AI 能力：语义检索用 BGE 模型生成并归一化文本向量，再按余弦相似度给样例片段排序；中文转写用本地 faster-whisper 模型处理 WAV，输出分段文字及起止时间。自检脚本独立运行，网页没有调用这两项能力。
