# 街巷留声 · 社区口述史录音馆

首页分为「街巷回忆」和「录音工具」。街巷回忆链接到独立的[试听页](http://127.0.0.1:8000/listen/)、[原稿页](http://127.0.0.1:8000/transcript/)和[录音片段搜索页](http://127.0.0.1:8000/search/)，访客无需登录。「管理登录」在页头，点击可进入[管理后台](http://127.0.0.1:8000/admin/)。

项目自带 5 段普通话合成演示录音：《东街的粮站》《河边的端午》《桥头的早市》《广场上的露天电影》和《巷口的修车铺》，每段配有原稿和三个可定位片段。试听页和原稿页可切换素材；搜索页可选单段录音或全部录音。比如选《巷口的修车铺》，输入「怎么找到自行车漏气的地方？」，结果会显示原文和起始时间，可以播放片段或跳到原稿对应段落。内置演示素材按关键词和常见说法匹配，新发布的素材支持中文语义搜索。

## 街巷素材管理

登录后台后，打开 [街巷素材管理](http://127.0.0.1:8000/admin/street_archive/recording/)；控制台上的「上传草稿」可直达上传页。

1. 填写标题、主题和简介，选择中文 16 位 PCM WAV（最长 5 分钟、最大 30 MB），保存草稿。
2. 点击「生成转写稿」。逐段试听，修正错字，然后点「保存并继续编辑」。
3. 点「发布到街巷回忆」。发布后，访客无需登录即可试听、查看原稿、搜索并播放相关片段。
4. 需要更正或暂时隐藏时，点「下架」。旧的原稿和音频链接也会失效；修改后可以再次发布。

首次升级先运行 `manage.py migrate`（使用项目虚拟环境的 Python），迁移会将内置演示导入 MySQL。以后新增素材直接用后台，不需要编辑 `samples/catalog.json` 或重启网站。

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

首页、管理后台和内置演示可在没有模型的情况下浏览。街巷后台生成转写稿需要 faster-whisper，发布时用 BGE 为转写稿建立语义索引；前台搜索新素材也用 BGE。使用独立录音工具或运行 AI 自检时同样需要这两套模型。将以下模型文件放入项目根目录的 models 文件夹。模型使用 CPU，无需 CUDA、在线 API 或独立安装 FFmpeg。

- [Systran/faster-whisper-base](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66)：将 config.json、model.bin、tokenizer.json、vocabulary.txt 放入 models/faster-whisper-base/。用于录音转写与时间戳提取。
- [Xenova/bge-small-zh-v1.5](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)：将 tokenizer.json 和 onnx/model_quantized.onnx 放入 models/bge-small-zh-v1.5/，保留 onnx 子目录。用于中文语义检索。

~~~powershell
./.venv/Scripts/python.exe -X utf8 scripts/check_environment.py
~~~

默认使用 samples/sample-zh.wav，可用 --audio "你的录音.wav" 指定其他录音。样音测试只验证模型能运行，不能代表真实访谈的识别准确率。

## 接手开发

环境安装看 [配置指南](docs/SETUP.md)；接手改代码前先按 [测试步骤](docs/SETUP.md#6-运行自动化测试) 跑一遍。修改前台、后台或录音处理时，可从下面的文件入口定位。需要保留旧电脑已有的账号和发布素材时，按 [数据库说明](docs/DATABASE.md) 迁移项目库及音频目录。

## 文件入口

- 后台首页：templates/admin/index.html，样式：static/archive/admin-dashboard.css。

- [MySQL 数据表](docs/DATABASE.md)：当前已建表、用途和检查命令。

- config/settings.py：Django 数据库、模板与静态资源配置。
- [搜索规则](config/fragment_search.py)、[公开素材视图](config/fragment_views.py)：读取已发布素材，提供试听、原稿和定位。
- [素材表结构](street_archive/models.py)、[后台管理](street_archive/admin.py)、[音频切片](street_archive/audio.py)：保存录音和转写片段，处理校对、发布、下架和播放。
- [录音工具处理逻辑](config/recording_tools.py)、[上传与播放视图](config/recording_tool_views.py)：上传校验、离线转写、语义检索、会话隔离和播放。
- templates/home.html、templates/listen.html、templates/transcript.html：公开首页、试听页和原稿页，共用 templates/archive_base.html。
- templates/admin/login.html：管理登录页。
- static/archive/、samples/：页面资源与合成样音。
- [更新记录](docs/CHANGELOG.md)：各版本的改动。

当前配置用于本地开发。未设置 DJANGO_SECRET_KEY 时，重启后需重新登录后台；部署时需要另行配置。
