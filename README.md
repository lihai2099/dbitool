# DBI Tool

[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.x-blue.svg)
[![CI](https://github.com/OWNER/REPO/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/ci.yml)
<!-- Replace OWNER/REPO and workflow filename after publishing -->

一个支持 Oracle / MySQL / PostgreSQL 的命令行数据库交互工具，提供快捷命令、SQL 执行、结果格式化与数据导入导出。

English version: `README_EN.md`

## Features
- 多数据库支持：Oracle(11g+/CDB/PDB)、MySQL、PostgreSQL
- 快捷命令与快捷 SQL 配置
- 连接池与自动配置校验
- 结果格式化与智能分页
- 导入/导出与密码自动加密

## Quick Start
```bash
pip install -r requirements.txt
python run.py
```

最小可用示例：
```bash
python run.py -d 1 -e "SELECT 1;"
python run.py -d 1 -f script.sql
```

## Usage Examples
```bash
# 查看并切换数据库
showdb
switch 1

# 常用内置命令
showpdbs
switchpdb PDB1

# 导出 / 导入
load to data.txt select * from users;
load from data.txt insert into users (id, name, email)
```

## Configuration
- 数据库连接：`config/databases.json`
- 快捷 SQL：`config/*_shortcuts.json`
- 外部 SQL 文件：`config/sql/*.sql`

详细配置说明见 `docs/config.md`。

## Documentation
- 使用说明：`docs/usage.md`
- 配置指南：`docs/config.md`
- Oracle 特殊说明：`docs/oracle.md`
- 常见问题：`docs/faq.md`
- 更新记录：`CHANGELOG.md`

## Security Notes
- 不要提交真实密码到仓库。
- 密码会在首次运行时自动加密，密钥存放于 `~/.dbitool_key`。

## Contributing
请先阅读 `CONTRIBUTING.md`。

## License
MIT
