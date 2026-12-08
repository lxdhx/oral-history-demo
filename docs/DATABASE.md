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

目前这 10 张表均为 Django 内置表。本版没有访谈、录音或转写业务表；合成样音、原稿和时间标注从 [samples 目录](../samples/catalog.json) 读取。独立录音工具也没有新建业务表：`django_session` 记录当前浏览器对应的录音编号，上传音频和处理结果保存在 `media/recording-tools/`。建表不会创建网站管理员账号，首次登录前请按配置指南运行 createsuperuser。

在 Workbench 连接本机后，刷新 Schemas，展开 oral_history → Tables，或运行 SHOW TABLES FROM oral_history; 查看实际表名。也可以在项目根目录运行：

~~~powershell
./.venv/Scripts/python.exe manage.py check --database default
./.venv/Scripts/python.exe manage.py showmigrations
~~~
