# 社区口述史录音馆 · 本地开发环境

这是毕业设计的起始工程。首页、Django 后台入口、SQLite 和两种本地模型均可用于接下来的开发。录音上传、转写任务、校对审核、档案浏览和网页搜索是后续要开发的业务功能。

| 组件 | 用途 |
| --- | --- |
| Windows / Python 3.10 / .venv | 本项目的独立 Python 环境 |
| Django 5.2 | 网站页面、账号和后台 |
| SQLite | 开发阶段的数据库，由 Django 创建 |
| faster-whisper（多语言 base）/ PyAV | 在本机把录音转为带时间戳的文字 |
| BGE-small-zh-v1.5（ONNX 量化版）/ ONNX Runtime | 在本机按中文句子的意思匹配采访片段 |
| Django 模板 / HTML / CSS / JavaScript | 后续编写页面和音频播放器，暂不需要 Node.js |

模型放在本地的 `models/` 目录。通过 GitHub 克隆或下载项目后，请按下文准备模型。转写和检索默认通过 CPU 运行，不需要 CUDA、在线 API、额外安装系统 FFmpeg 或 MySQL。

## 启动

在本项目文件夹打开 PowerShell：

```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

浏览器打开 <http://127.0.0.1:8000/>。按 Ctrl+C 停止。如果要登录 <http://127.0.0.1:8000/admin/>，先另开终端运行 `.\.venv\Scripts\python.exe manage.py createsuperuser`，自行设置账号和密码。

## 自检

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe -X utf8 scripts/check_environment.py
```

自检脚本使用项目内的一段人工合成普通话样音，并用「以前居民去哪里买粮食？」检索三条示例。可加 `--audio "你的录音.wav"` 换成自己的录音。样音用来验证能否运行，不能代表真实访谈的识别准确率。

## 换电脑时

用 Python 3.10（64 位）重新创建环境：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
```

复制本项目的 `models/` 目录，或从下列模型页下载相同文件，保留所列相对路径：

- [Systran/faster-whisper-base](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66)：`config.json`、`model.bin`、`tokenizer.json`、`vocabulary.txt` → `models/faster-whisper-base/`。
- [Xenova/bge-small-zh-v1.5](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)：`tokenizer.json`、`onnx/model_quantized.onnx` → `models/bge-small-zh-v1.5/`。

当前配置用于本地开发。未设置 `DJANGO_SECRET_KEY` 时，每次重启会生成临时密钥，需要重新登录后台；上线时应通过环境变量提供固定密钥，并另设部署配置。
