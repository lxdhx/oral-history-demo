# 街巷留声 · 社区口述史录音馆

首页分为「街巷回忆」和「录音工具」。街巷回忆链接到独立的[试听页](http://127.0.0.1:8000/listen/)、[原稿页](http://127.0.0.1:8000/transcript/)和[录音片段搜索页](http://127.0.0.1:8000/search/)，访客无需登录。「管理登录」在页头，点击可进入[管理后台](http://127.0.0.1:8000/admin/)。

项目自带 5 段普通话合成演示录音：《东街的粮站》《河边的端午》《桥头的早市》《广场上的露天电影》和《巷口的修车铺》，每段配有原稿和三个可定位片段。试听页和原稿页可切换素材；搜索页可选单段录音或全部录音。比如选《巷口的修车铺》，输入「怎么找到自行车漏气的地方？」，结果会显示原文和起始时间，可以播放片段或跳到原稿对应段落。街巷回忆的搜索使用关键词和常见说法匹配。正式访谈的收录、校对和审核尚未接入。

以后添加演示素材，把 WAV 放入 `samples/`，在 [素材目录](samples/catalog.json) 中增加一条记录。填写素材 ID、标题、主题、简介、文件名和总时长（毫秒），再给每个片段填写 ID、原文、起止毫秒和匹配词。素材 ID 在目录中唯一，片段 ID 在各自录音内唯一。改完后重启网站，三个页面会读取同一份目录，无需逐页改模板。

## 录音工具

打开 [录音工具](http://127.0.0.1:8000/tools/)，上传一段有中文讲话的 16 位 PCM WAV（最长 5 分钟、最大 30 MB）。转写完成后可以看完整转写稿，点击原稿时间试听该段，或用一句话搜索相关内容。每条结果带原录音起始时间，可直接播放片段并回到转写稿查看上下文。

后台在本机用 faster-whisper 转写，再用 BGE 给文字片段和提问计算相似度。首次处理会加载两个模型；短录音也可能出现识别错字或检索偏差。每个浏览器会话保留一段，上传新录音成功后替换旧结果；也可以手动清除。录音不会进入公开的街巷素材库，详见[配置指南](docs/SETUP.md#5-模型与-ai-自检)。

## 配置与启动

已配置好环境后，在资源管理器中双击项目根目录的 start.bat。启动成功后窗口会自动退出，网站继续在后台运行。用浏览器打开下方的本地地址即可。要停站时双击 stop.bat，MySQL 会继续运行。启动失败时窗口会停下来显示提示，服务日志在项目根目录的 local-server.log。

项目使用 Windows、64 位 Python 3.10、Django 5.2 和 MySQL 8.4。首次配置或换电脑，请从 [配置指南](docs/SETUP.md) 开始：安装依赖 → 建库和项目账号 → 按 [.env.example](.env.example) 创建本机配置 → 验证连接并迁移 → 启动。依赖版本见 [requirements.txt](requirements.txt)，本地密码保存在 Git 忽略的 .env。确认迁移成功后，从项目根目录运行：

~~~powershell
./.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000
~~~

打开 [访客首页](http://127.0.0.1:8000/) 或 [管理后台](http://127.0.0.1:8000/admin/)。后台账号可用 manage.py createsuperuser 创建。它与连接 MySQL 的项目账号不同。旧的 db.sqlite3 保留在本机，新版使用 MySQL；关于历史数据见配置指南。

## AI 模型

首页、管理后台和街巷回忆不需要模型。使用录音工具或运行 AI 自检时，将以下模型文件放入项目根目录的 models 文件夹。模型使用 CPU，无需 CUDA、在线 API 或独立安装 FFmpeg。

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
- [目录读取和匹配规则](config/fragment_search.py)、[素材页面、搜索和音频切片视图](config/fragment_views.py)：试听、原稿和定位的数据入口。
- [录音工具处理逻辑](config/recording_tools.py)、[上传与播放视图](config/recording_tool_views.py)：上传校验、离线转写、语义检索、会话隔离和播放。
- templates/home.html、templates/listen.html、templates/transcript.html：公开首页、试听页和原稿页，共用 templates/archive_base.html。
- templates/admin/login.html：管理登录页。
- static/archive/、samples/：页面资源与合成样音。
- [更新记录](docs/CHANGELOG.md)：各版本的改动。

当前配置用于本地开发。未设置 DJANGO_SECRET_KEY 时，重启后需重新登录后台；部署时需要另行配置。
