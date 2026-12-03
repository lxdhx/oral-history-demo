# 更新记录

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
