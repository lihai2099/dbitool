# Usage Guide

## Start
```bash
python run.py
python -m dbitool.main
```

指定数据库并执行单条 SQL：
```bash
python run.py -d 1 -e "SELECT * FROM users;"
python run.py -d 1 -f script.sql
```

## Common Commands
- `showdb` / `finddb <keyword>`：查看或搜索连接
- `switch <id|name>`：切换数据库
- `desc <table>`：查看表结构
- `gettabsql <table>` / `getviewsql <view>`：获取 DDL
- `findtab <pattern>` / `findobj <pattern>`：模糊搜索对象
- `showsql` / `findsql <keyword>`：列出或搜索快捷 SQL
- `setformat [auto|horizontal|vertical]`：切换结果显示格式
- `setdelimiter [delimiter]`：设置导入导出分隔符
- `autocommit [on|off]`：设置 DML 自动提交（会话级）
- `@file.sql`：执行 SQL 文件
- `load to <file> <sql>`：导出
- `load from <file> insert into <table> [(cols)]`：导入

## Multi-line SQL
- SQL 以分号 `;` 结束才执行。
- 内置命令/控制命令无需分号。
- 多行 SQL 会自动拼接执行。

## Oracle SQL*Plus 变量（仅 @file.sql）
- 脚本中支持 `&var` 和 `&&var` 交互替换（仅 Oracle）。
- `&var`：每条语句提示一次；`&&var`：整份脚本只提示一次。
- 不自动加引号，按输入原样替换。

## Oracle CDB/PDB
- `showpdbs`：查看 PDB
- `switchpdb <name>`：切换 PDB
- `goback`：返回 CDB$ROOT
- `currentpdb`：显示当前容器

## Import/Export Notes
- 导出文件首行包含列名；导入文件不包含列名。
- 文件编码为 UTF-8 with BOM，确保中文正常显示。
- 导入列数必须与目标列一致，空值保留分隔符位置。

## 打包
- pyinstaller -F -n dbitool --collect-all cryptography run.py 这个命令在centos7上验证过。如果不加--collect-all cryptography ，后面运行时会报错找不到这个类。
- 建议打包后再放到机器上运行，这样就不需要联网安装依赖库了。
