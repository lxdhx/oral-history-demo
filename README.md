# 街巷留声 · 社区口述史录音馆

首页分为「街巷回忆」和「录音工具」。街巷回忆链接到独立的[试听页](http://127.0.0.1:8000/listen/)、[原稿页](http://127.0.0.1:8000/transcript/)和[录音片段搜索页](http://127.0.0.1:8000/search/)，访客无需登录。「管理登录」在页头，点击可进入[管理后台](http://127.0.0.1:8000/admin/)。

项目自带 8 段普通话合成演示录音，共 51 个可定位片段。原有 5 段短录音各有 3 个片段，新加的 3 篇原创街巷故事各有 12 个片段。下表列出可用于检索演示的问法。

| 长录音 | 时长 | 试着问 | 目标时间 |
| --- | --- | --- | --- |
| [巷口那部公用电话](http://127.0.0.1:8000/listen/?recording=alley-phone) | 03:03 | 谁替爸爸写了生日留言？ | 01:43.31 |
| [裁缝铺的蓝布帘](http://127.0.0.1:8000/listen/?recording=tailor-shop) | 03:06 | 为什么要给大衣加个内袋？ | 02:01.37 |
| [每周三来的流动图书车](http://127.0.0.1:8000/listen/?recording=library-cart) | 03:24 | 书屋钥匙由谁保管？ | 02:47.86 |

试听页和原稿页可切换素材；搜索页可选单段录音或全部录音。比如选《巷口的修车铺》，输入「怎么找到自行车漏气的地方？」，结果会显示原文和起始时间，可以播放片段或跳到原稿对应段落。内置样音和管理员发布的录音一起按原文、关键词和语义排序，最多显示 5 条并标出匹配依据。比如搜「船上的人靠什么信号统一动作？」可以定位到《河边的端午》里讲鼓点的片段。详见[改版前后 35 题对照](docs/SEARCH_EVALUATION.md)。

街巷搜索和个人录音工具共用[检索与排序代码](config/fragment_search.py)，会尝试在原稿中标出与地点、职业、金额、礼物或判断依据相关的句子。选《巷口那部公用电话》，搜「哪里能打电话」可以听小卖部和投币电话亭两段，搜「父亲的工作是什么」可以听到爸爸在外地做木工的原句。播放器从所在片段的开头播放。

后台和个人录音工具都要求单个文件不超过 5 分钟且不超过 30 MB（31,457,280 字节）。支持 16 位 PCM WAV，单声道或双声道，采样率 8–96 kHz。录制人声可选用 16 kHz 单声道，5 分钟约 9.6 MB。

试试在《巷口那部公用电话》中搜“生日那天爸爸送了我什么”。结果先标出新鞋，再补充鞋里那半张火车票。换成“生日那天发生了什么”可听到停电的经过。详见[生日礼物案例与分数对照](docs/DEFENSE_SEARCH.md#生日礼物案例)。

试试在《裁缝铺的蓝布帘》中搜“老师傅怎么知道有没有客人？”，第一段会高亮铜钱声与有人进门的关系。换成“老师傅怎么量客人的尺寸？”时，首条是 00:44.82 的软尺片段。见[答辩示例](docs/DEFENSE_SEARCH.md#裁缝铺案例)和[检索历次改动](docs/DEFENSE_STUDY_GUIDE.md#67-如何把历次检索改动讲成一个完整过程)。

公开检索和个人上传共用相邻句检索与主题问法扩展。试搜「谁开车」，播放 00:15.94 左右老许从驾驶室下来的片段。它提供间接线索。对于家庭、工作和居住等问题，程序会生成几种等价问法，再从原句中寻找线索。重排需要额外的本地模型，详见[安装与自检](docs/SETUP.md#5-模型与-ai-自检)和[67 题对照](docs/SEARCH_EVALUATION.md#相邻句检索与重排)。

启用重排后，普通提问会同时比较原稿中的整段和单句。例如「观众在哪儿看水上竞速？」可以找到石阶上看龙舟的片段。整段和重排一致且领先时，系统可以保留部分低于常规门槛的结果。见[换说法、零重字和新题实测](docs/SEARCH_QUALITY.md)。

原问题的排序不够明确时，启用重排的系统还会尝试最多两种口语、近义词或句式改写。在全部录音中试搜「裁衣时拿什么给面料做记号？」，应先看到裁缝铺 00:59.45 的划粉片段，匹配依据为「问句改写」。见[改写原理、局限和复测](docs/SEARCH_REWRITE.md)。

搜索结果还会根据原问题核对证据。选《巷口那部公用电话》，问「爸爸约在晚上几点来电？」可看到高亮原句；问「爸爸在工地每天几点下班？」不会把来电时间当作下班时间。只想浏览时可以直接搜「电话」。标有「间接线索」的条目需展开查看、回听核实。见[证据验证、测试题和失败案例](docs/SEARCH_EVIDENCE.md)。本次无需新模型、依赖、数据库迁移或重建索引。

是非问句也可定位到否定或反驳提问的原话。试搜「第一次办借书证有没有带照片？」可回听「我没带照片」；搜「火车上一共查了几次票？」可找到「查了三回票」。见 [80 道易错题实测与复测方法](docs/SEARCH_EVIDENCE.md)。

## 答辩准备

[毕业设计任务书（DOC）](docs/4任务书-丽水学院.doc)和[可编辑稿（DOCX）](docs/附件4-毕业设计任务书.docx)采用丽水学院人工智能学院 2027 届任务书模板，沿用开题报告题目。个人信息、签字及审核意见留空。

先看[完整答辩学习手册](docs/DEFENSE_STUDY_GUIDE.md)，它按“网站做什么、为什么改、怎么实现、怎么验证、老师怎么问”解释项目。再看[开场白与三分钟演示](docs/DEFENSE_SEARCH.md)。

先看[开场白与三分钟演示](docs/DEFENSE_SEARCH.md)，再按老师的提问查阅[检索改进过程](docs/DEFENSE_SEARCH.md#检索改进过程)、[系统设计与工作量](docs/DEFENSE_SEARCH.md#系统设计与工作量)和[测试结果与局限](docs/DEFENSE_SEARCH.md#测试结果与局限)。各版本遇到的问题、实现方法与验证记录见[更新记录](docs/CHANGELOG.md)。

## 街巷素材管理

登录后台后，打开 [街巷素材管理](http://127.0.0.1:8000/admin/street_archive/recording/)；控制台上的「上传草稿」可直达上传页。

1. 填写标题、主题和简介，选择中文 16 位 PCM WAV（最长 5 分钟、最大 30 MB），保存草稿。
2. 点击「生成转写稿」。逐段试听，修正错字，然后点「保存并继续编辑」。
3. 点「发布到街巷回忆」。发布后，访客无需登录即可试听、查看原稿、搜索并播放相关片段。
4. 需要更正或暂时隐藏时，点「下架」。旧的原稿和音频链接也会失效；修改后可以再次发布。

首次升级先运行 `manage.py migrate`（使用项目虚拟环境的 Python），迁移会将内置演示导入 MySQL。准备好 BGE 后，在项目根目录执行 `./.venv/Scripts/python.exe manage.py index_recordings` 补建已发布片段的索引。以后新增素材直接用后台，不需要编辑 `samples/catalog.json` 或重启网站。

## 录音工具

打开 [录音工具](http://127.0.0.1:8000/tools/)，上传一段有中文讲话的 16 位 PCM WAV（最长 5 分钟、最大 30 MB）。转写完成后可以看完整转写稿，点击原稿时间试听该段，或用一句话搜索相关内容。每条结果带原录音起始时间，可直接播放片段并回到转写稿查看上下文。

后台在本机用 faster-whisper 转写，再用 BGE 给文字片段和提问计算相似度。个人录音仅搜索当前会话的转写稿。公开素材可附加校订过的原稿和关键词，自动转写的错字与分段差异会影响定位结果。见[同稿和真实上传对比](docs/SEARCH_EVALUATION.md#统一检索后的验证)。首次处理会加载转写和向量模型，首次需要重排时再加载可选的第三个模型；短录音也可能出现识别错字或检索偏差。每个浏览器会话保留一段，上传新录音成功后替换旧结果；也可以手动清除。录音不会进入公开的街巷素材库，详见[配置指南](docs/SETUP.md#5-模型与-ai-自检)。

## 配置与启动

已配置好环境后，在资源管理器中双击项目根目录的 start.bat。启动成功后窗口会自动退出，网站继续在后台运行。用浏览器打开下方的本地地址即可。要停站时双击 stop.bat，MySQL 会继续运行。启动失败时窗口会停下来显示提示，服务日志在项目根目录的 local-server.log。

项目使用 Windows、64 位 Python 3.10、Django 5.2 和 MySQL 8.4。首次配置或换电脑，请从 [配置指南](docs/SETUP.md) 开始：安装依赖 → 建库和项目账号 → 按 [.env.example](.env.example) 创建本机配置 → 验证连接并迁移 → 启动。依赖版本见 [requirements.txt](requirements.txt)，本地密码保存在 Git 忽略的 .env。确认迁移成功后，从项目根目录运行：

~~~powershell
./.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000
~~~

打开 [访客首页](http://127.0.0.1:8000/) 或 [管理后台](http://127.0.0.1:8000/admin/)。后台账号可用 manage.py createsuperuser 创建。它与连接 MySQL 的项目账号不同。旧的 db.sqlite3 保留在本机，新版使用 MySQL；关于历史数据见配置指南。

## AI 模型

首页、管理后台和内置演示可在没有模型的情况下浏览。街巷后台生成转写稿需要 faster-whisper，发布时用 BGE 为转写稿建立语义索引。街巷搜索用 BGE 比较提问和全部候选片段。模型不可用时，页面会提示当前仅按文字查找。独立录音工具和基础 AI 自检需要转写与向量模型，第三个重排模型可选。将以下模型文件放入项目根目录的 models 文件夹。模型使用 CPU，无需 CUDA、在线 API 或独立安装 FFmpeg。

- [Systran/faster-whisper-base](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66)：将 config.json、model.bin、tokenizer.json、vocabulary.txt 放入 models/faster-whisper-base/。用于录音转写与时间戳提取。
- [Xenova/bge-small-zh-v1.5](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)：将 tokenizer.json 和 onnx/model_quantized.onnx 放入 models/bge-small-zh-v1.5/，保留 onnx 子目录。用于中文语义检索。
- 可选重排模型 Xenova/bge-reranker-base。下载 [tokenizer.json](https://huggingface.co/Xenova/bge-reranker-base/resolve/280bcc27a84e0b898c251e06fddb25171bd9b101/tokenizer.json) 和 [onnx/model_quantized.onnx](https://huggingface.co/Xenova/bge-reranker-base/resolve/280bcc27a84e0b898c251e06fddb25171bd9b101/onnx/model_quantized.onnx)，放到 `models/bge-reranker-base/` 下，保留 `onnx` 子目录。缺少它时继续使用原有混合检索。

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
- [录音工具处理逻辑](config/recording_tools.py)、[上传与播放视图](config/recording_tool_views.py)：上传校验、离线转写、生成向量、会话隔离和播放。
- templates/home.html、templates/listen.html、templates/transcript.html：公开首页、试听页和原稿页，共用 templates/archive_base.html。
- templates/admin/login.html：管理登录页。
- static/archive/、samples/：页面资源与合成样音。
- [更新记录](docs/CHANGELOG.md)：各版本的改动。

当前配置用于本地开发。未设置 DJANGO_SECRET_KEY 时，重启后需重新登录后台；部署时需要另行配置。
