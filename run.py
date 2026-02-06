#!/usr/bin/env python3
"""DBI Tool 启动脚本"""
import sys
import os

# 添加项目路径到sys.path
project_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_dir)

# 显式导入以强制 PyInstaller 打包这些模块
# 1. 基础模块
import dbitool.config_loader
import dbitool.result_formatter
import dbitool.adapters.oracle
import dbitool.adapters.mysql_adapter
import dbitool.adapters.postgres_adapter

# 2. 依赖基础模块的模块
import dbitool.connection_manager

# 3. 依赖连接管理器的模块
import dbitool.sql_executor
import dbitool.shortcut_executor
import dbitool.builtin_commands

# 4. 顶层模块
import dbitool.command_handler
import dbitool.main

from dbitool.main import main

# 强制 PyInstaller 打包 cryptography 的所有必要子模块
# 这是解决 DPY-3016 错误的关键
try:
    import cryptography
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import serialization, hashes
    from cryptography.hazmat.primitives.asymmetric import rsa, padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except ImportError:
    pass

if __name__ == '__main__':
    main()
