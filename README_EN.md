# DBI Tool

[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.x-blue.svg)
[![CI](https://github.com/OWNER/REPO/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/ci.yml)
<!-- Replace OWNER/REPO and workflow filename after publishing -->

A CLI database interaction tool for Oracle / MySQL / PostgreSQL with shortcuts, SQL execution, formatted output, and import/export.

中文说明：`README.md`

## Features
- Multi-database support: Oracle (11g+/CDB/PDB), MySQL, PostgreSQL
- Shortcut commands and shortcut SQL configuration
- Connection pooling and configuration validation
- Result formatting with smart pagination
- Import/export and automatic password encryption

## Quick Start
```bash
pip install -r requirements.txt
python run.py
```

Minimal examples:
```bash
python run.py -d 1 -e "SELECT 1;"
python run.py -d 1 -f script.sql
```

## Usage Examples
```bash
# List and switch databases
showdb
switch 1

# Common built-ins
showpdbs
switchpdb PDB1

# Export / Import
load to data.txt select * from users;
load from data.txt insert into users (id, name, email)
```

## Configuration
- DB connections: `config/databases.json`
- Shortcut SQL: `config/*_shortcuts.json`
- External SQL files: `config/sql/*.sql`

See `docs/config.md` for details.

## Documentation
- Usage: `docs/usage.md`
- Configuration: `docs/config.md`
- Oracle notes: `docs/oracle.md`
- FAQ: `docs/faq.md`
- Changelog: `CHANGELOG.md`

## Security Notes
- Do not commit real passwords.
- Passwords are auto-encrypted on first run; the key is stored at `~/.dbitool_key`.

## Contributing
Please read `CONTRIBUTING.md` first.

## License
MIT
