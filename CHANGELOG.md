# Changelog

All notable changes to this project will be documented in this file.

## [1.0.1] - 2026-03-13

### Added
- 快捷SQL配置现已支持在参数定义中通过 `default` 字段设置默认值；`showsql/findsql` 帮助菜单会同步显示该参数的默认设置。

### Optimized
- `showsql` 快捷键展示界面优化：将原有列表输出重构为带边框的双列表格格式（支持中英文对齐）。
- 性能优化：当使用非交互式命令行模式 (`-e` 单次执行或 `-f` 脚本模式) 时，跳过不必要的快捷SQL配置加载流程。
-  快捷SQL优化： 对于参数是数字的，不进行强制大写处理。


## [1.0.0] - 2026-02-06
- 初始版本发布
