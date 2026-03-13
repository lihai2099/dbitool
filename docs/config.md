# Configuration Guide

## databases.json
路径：`config/databases.json`

最小示例：
```json
{
  "databases": [
    {
      "id": 1,
      "name": "MyDB",
      "type": "mysql",
      "host": "127.0.0.1",
      "port": 3306,
      "database": "app",
      "username": "user",
      "password": "your_password",
      "description": "local"
    }
  ]
}
```

常用字段：
- `id`：唯一 ID
- `name`：显示名称
- `type`：`oracle` / `mysql` / `postgresql`
- `host` / `port` / `username` / `password`
- `description`：可选描述

数据库特有字段：
- Oracle：`service_name`、`mode`(`traditional|cdb|pdb`)、`sys_mode`、`force_thick_mode`、`oracle_client_lib_dir`
- MySQL/PostgreSQL：`database`
- PostgreSQL：`sslmode`

> 密码会在首次运行时自动加密并写回配置文件。

## Shortcut SQL
路径：`config/*_shortcuts.json`

字段说明：
- `sqlkey`：命令名
- `sql`：SQL 内容
- `sql_file`：外部 SQL 文件相对路径（如 `sqls/xxx.sql`）
- `parameter` / `condition`：可选参数与条件拼接
- `default`：参数的默认值（当用户命令行未输入该参数时自动使用）
- `describe`：描述
- `{CONDITION}`：可选占位符，指定条件插入位置（不需要手动写 WHERE/AND）

多条件可选参数写法（SQL 本身不带 WHERE）：
- 使用 `parameters` 数组定义多个条件（包含 `name`, `condition`, `required`, `default` 等）
- 每个 `condition` 以 `AND` 开头（如 `" AND owner="`）
- 当 SQL 中没有 WHERE 时，会自动把第一个 AND 替换为 WHERE

示例：
```json
{
  "sqlkey": "objcount2",
  "sql": "SELECT owner, object_type, COUNT(*) cnt FROM dba_objects",
  "parameters": [
    { "name": "owner", "condition": " AND owner=", "required": false },
    { "name": "object_type", "condition": " AND object_type=", "required": false, "default": "TABLE" }
  ],
  "describe": "统计对象数量（owner/object_type 可选）"
}
```

提示：如果只想传第二个参数，请使用命名参数形式（如 `objcount2 object_type=TABLE`），位置参数无法跳过前面的参数。

`{CONDITION}` 占位符说明：
- 如果 SQL 中包含 `{CONDITION}`，程序会把拼接出的条件替换到该位置
- 当没有任何参数时，`{CONDITION}` 会被移除
- 多参数场景下，只有**第一个**参数会替换 `{CONDITION}`，后续参数会按智能规则追加

示例：
```json
{
  "sqlkey": "sess",
  "sql": "SELECT sid, username FROM v$session {CONDITION} ORDER BY sid",
  "parameters": [
    { "name": "username", "condition": " AND username=", "required": false },
    { "name": "status", "condition": " AND status=", "required": false }
  ]
}
```

## External SQL Files
- 统一放在 `config/sql/`
- 文件中不要以分号结尾

## Settings
- `config/settings.json`：保存分隔符等持久化设置
