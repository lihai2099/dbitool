# FAQ

**Q: 密码如何加密？**
A: 首次运行时会自动检测明文密码并加密，密钥存放在 `~/.dbitool_key`。

**Q: 如何新增快捷 SQL？**
A: 编辑 `config/*_shortcuts.json`，必要时把复杂 SQL 放到 `config/sql/` 并用 `sql_file` 引用。

**Q: 如何调整分页阈值？**
A: 修改 `dbitool/result_formatter.py` 的 `PAGE_SIZE` 常量。

