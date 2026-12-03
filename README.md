# 街巷留声 · 社区口述史录音馆

首页介绍录音馆，并链接到独立的[试听页](http://127.0.0.1:8000/listen/)、[原稿页](http://127.0.0.1:8000/transcript/)和[管理后台](http://127.0.0.1:8000/admin/)。访客无需登录即可试听和阅读；管理后台需要登录。录音上传、校对、审核和网页搜索尚未接入；可用自检脚本单独验证语音转写和语义检索。

## 配置与启动

已配置好环境后，在资源管理器中双击项目根目录的 start.bat 即可启动。窗口会显示首页和后台地址，使用时保持窗口开着。关闭网站时双击 stop.bat；MySQL 会继续运行。

项目使用 Windows、64 位 Python 3.10、Django 5.2 和 MySQL 8.4。首次配置或换电脑，请从 [配置指南](docs/SETUP.md) 开始：安装依赖 → 建库和项目账号 → 按 [.env.example](.env.example) 创建本机配置 → 验证连接并迁移 → 启动。依赖版本见 [requirements.txt](requirements.txt)，本地密码保存在 Git 忽略的 .env。确认迁移成功后，从项目根目录运行：

~~~powershell
./.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000
~~~

打开 [访客首页](http://127.0.0.1:8000/) 或 [管理后台](http://127.0.0.1:8000/admin/)。后台账号可用 manage.py createsuperuser 创建。它与连接 MySQL 的项目账号不同。旧的 db.sqlite3 保留在本机，新版使用 MySQL；关于历史数据见配置指南。

## AI 模型

网站首页、管理后台及试听不需要下载 AI 模型。若要运行 AI 自检，将以下模型文件放入项目根目录的 models 文件夹。模型使用 CPU，无需 CUDA、在线 API 或独立安装 FFmpeg。

- [Systran/faster-whisper-base](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66)：将 config.json、model.bin、tokenizer.json、vocabulary.txt 放入 models/faster-whisper-base/。用于录音转写与时间戳提取。
- [Xenova/bge-small-zh-v1.5](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)：将 tokenizer.json 和 onnx/model_quantized.onnx 放入 models/bge-small-zh-v1.5/，保留 onnx 子目录。用于中文语义检索。

~~~powershell
./.venv/Scripts/python.exe -X utf8 scripts/check_environment.py
~~~

默认使用 samples/sample-zh.wav，可用 --audio "你的录音.wav" 指定其他录音。样音测试只验证模型能运行，不能代表真实访谈的识别准确率。

## 文件入口

- 后台首页：templates/admin/index.html，样式：static/archive/admin-dashboard.css。

- [MySQL 数据表](docs/DATABASE.md)：当前已建表、用途和检查命令。

- config/settings.py：Django 数据库、模板与静态资源配置。
- templates/home.html、templates/listen.html、templates/transcript.html：公开首页、试听页和原稿页，共用 templates/archive_base.html。
- templates/admin/login.html：管理登录页。
- static/archive/、samples/：页面资源与合成样音。
- [更新记录](docs/CHANGELOG.md)：各版本的改动。

当前配置用于本地开发。未设置 DJANGO_SECRET_KEY 时，重启后需重新登录后台；部署时需要另行配置。
