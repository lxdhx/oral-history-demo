# MySQL 数据表

录音馆使用项目库 **oral_history**，本机已在 MySQL 8.4.13 上使用项目专用账号完成 Django 迁移和连接检查。新电脑先按 [配置指南](SETUP.md) 建库并配置连接，再运行 Django 迁移；表结构由代码中的迁移生成。

| 已建表 | 用途 |
| --- | --- |
| auth_user | 网站账号及管理员标记，密码字段保存哈希。 |
| auth_group | Django 用户组。 |
| auth_permission | Django 模型的操作权限。 |
| auth_user_groups | 用户与用户组的关联。 |
| auth_user_user_permissions | 直接授予用户的权限。 |
| auth_group_permissions | 授予用户组的权限。 |
| django_content_type | 记录 Django 应用及模型类型，供权限和后台等功能引用。 |
| django_admin_log | 记录 Django 管理后台对模型对象的新增、修改和删除。 |
| django_session | 保存网站会话，用于维持登录状态。 |
| django_migrations | 记录已执行的数据库迁移。 |
| street_archive_recording | 一条街巷录音。保存标题、主题、简介、时长、草稿/已发布/已下架状态、发布时间，以及上传文件的相对路径或内置 WAV 文件名。 |
| street_archive_segment | 一条转写片段。通过 `recording_id` 关联录音，保存起止毫秒、校对后的文字、演示素材匹配词和语义向量。片段标识在同一录音内唯一。 |

前 10 张表是 Django 内置表，后 2 张由 `street_archive.0001_initial` 创建。`0002_import_samples` 从 [演示素材目录](../samples/catalog.json) 导入原有 5 段合成录音及其 15 个片段，初始状态为已发布。`0003_long_stories` 从同一目录导入 3 段已发布的合成长录音及 36 个片段。两次数据迁移完成后共有 8 段演示录音、51 个片段。演示 WAV 保留在 `samples/`；后台上传的 WAV 保存到 `media/street-archive/`，不写入数据库，也不纳入 Git。需要保留自己添加的街巷素材时，备份 MySQL 项目库的同时也要备份这个目录，并在新机器恢复到相同的项目内相对路径。

`street_archive_segment.vector` 是已有的 JSON 字段。当前 BGE 模型为每个片段生成 512 维归一化向量。演示素材迁移后该字段初始为空，按[配置指南第 5 节](SETUP.md#5-模型与-ai-自检)运行 `manage.py index_recordings` 可补齐。后台修改转写文字会清空该片段的旧向量，发布时重新生成。公开搜索只读取已发布素材，临时计算的向量不会写回数据库。本次升级无需新表或结构迁移。

独立录音工具仍通过 `django_session` 关联当前浏览器。它的音频和处理结果保存在 `media/recording-tools/`，不会写入街巷素材表。建表不会创建网站管理员账号，首次登录前请按配置指南运行 `createsuperuser`。

在 Workbench 连接本机后，刷新 Schemas，展开 oral_history → Tables，或运行 SHOW TABLES FROM oral_history; 查看实际表名。也可以在项目根目录运行：

~~~powershell
./.venv/Scripts/python.exe manage.py check --database default
./.venv/Scripts/python.exe manage.py showmigrations
~~~
