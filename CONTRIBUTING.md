# Contributing

感谢你的贡献！

## Setup
```bash
pip install -r requirements.txt
python run.py
```

## Development Notes
- 主要入口：`run.py` 与 `dbitool/main.py`
- 适配器位置：`dbitool/adapters/`
- 配置文件：`config/`

## Testing
- 目前没有自动化测试套件。
- 修改命令/适配器后，请手动验证：连接、SQL 执行、DML 提示、分页、快捷 SQL。

## Style
- Python 4 空格缩进
- 函数/模块使用 `snake_case`，类使用 `CapWords`
- 用户提示文本与周边风格保持一致

## Commits & PRs
- Commit 信息简短直观（常见中文动词短语，如“导入导出功能”）。
- PR 请包含：变更说明、测试方式、是否涉及配置/行为变更。
- 若 CLI 输出变化明显，请附示例截图或文本。
