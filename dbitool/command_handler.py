"""命令处理模块"""
from typing import List, Dict
from .connection_manager import ConnectionManager
from .result_formatter import ResultFormatter
from .builtin_commands import BuiltinCommands
from .shortcut_executor import ShortcutExecutor
from .sql_executor import SQLExecutor
from .settings_manager import SettingsManager
from .data_exporter import DataExporter
from .data_importer import DataImporter
from .utils import check_and_handle_transaction, display_width, pad_to_width


class CommandHandler:
    """命令处理器 - 统一处理所有命令"""
    
    def __init__(self, conn_manager: ConnectionManager, shortcuts: List[Dict], 
                 formatter: ResultFormatter, databases: List[Dict], silent: bool = False):
        self.conn_manager = conn_manager
        self.formatter = formatter
        self.databases = databases
        self.silent = silent
        
        # 初始化设置管理器
        self.settings_manager = SettingsManager()
        
        # 初始化各个执行器
        self.builtin_commands = BuiltinCommands(conn_manager, formatter, self.settings_manager)
        self.shortcut_executor = ShortcutExecutor(shortcuts, conn_manager, formatter)
        self.sql_executor = SQLExecutor(conn_manager, formatter, silent=silent)
        self.data_exporter = DataExporter(conn_manager, self.settings_manager)
        self.data_importer = DataImporter(conn_manager, self.settings_manager)
    
    def is_immediate_command(self, command: str) -> bool:
        """
        判断是否为立即执行命令（不需要分号）
        包括：退出命令、切换命令、内置命令、快捷 SQL、SQL 文件执行、Shell 命令
        注意：load to/from 不再作为立即执行命令，因为它们可能包含多行 SQL
        """
        if not command:
            return False
        
        # 0. Shell 命令（以!开头）
        if command.strip().startswith('!'):
            return True
            
        cmd_lower = command.lower()
        first_word = cmd_lower.split()[0] if cmd_lower.split() else ""
        
        # 1. 基础控制命令
        if first_word in ('exit', 'quit', 'switch', 'showsql', 'showdb', 'finddb', 'findsql', 'clear', 'help', 'cd'):
            return True
        
        # 2. SQL 文件执行
        if command.startswith('@'):
            return True
            
        # 3. 内置命令
        if self.builtin_commands.is_builtin_command(command):
            return True
            
        # 4. 快捷 SQL
        if self.shortcut_executor.is_shortcut(command):
            return True
            
        return False
    
    def handle(self, command: str) -> bool:
        """
        处理命令
        返回值: True表示继续运行，False表示退出
        """
        command = command.strip()
        
        if not command:
            return True
        
        # 检查退出命令
        if command.lower() in ('exit', 'quit'):
            # 在退出前检查是否有未提交的事务
            check_and_handle_transaction(self.conn_manager)
            return False
        
        # 检查Shell命令（以!开头）
        if command.startswith('!'):
            shell_cmd = command[1:].strip()
            if shell_cmd:
                self._execute_shell_command(shell_cmd)
            else:
                print("用法: !<shell命令>")
                print("示例: !ls -lrt")
                print("示例: !dir")
            return True
        
        # 获取第一个单词作为命令
        cmd_parts = command.split(maxsplit=1)
        first_word = cmd_parts[0].lower() if cmd_parts else ""
        
        # 检查cd命令（改变工作目录）
        if first_word == 'cd':
            path = cmd_parts[1].strip().rstrip(';').strip() if len(cmd_parts) > 1 else None
            self._change_directory(path)
            return True
        
        # 检查切换数据库命令
        if first_word == 'switch':
            if len(cmd_parts) > 1:
                # 如果带参数，尝试直接切换
                try:
                    db_id = int(cmd_parts[1])
                    self._switch_database_by_id(db_id)
                except ValueError:
                    print("错误: switch 命令参数必须是数据库ID")
            else:
                # 不带参数，进入交互模式
                self._switch_database()
            return True
        
        # 检查showsql命令
        if first_word == 'showsql':
            sqlkey = cmd_parts[1].strip().rstrip(';').strip() if len(cmd_parts) > 1 else ""
            self.shortcut_executor.show_shortcuts(sqlkey)
            return True
        
        # 检查showdb命令
        if first_word == 'showdb':
            self._show_databases()
            return True
        
        # 检查finddb命令
        if first_word == 'finddb':
            keyword = cmd_parts[1].strip().rstrip(';').strip() if len(cmd_parts) > 1 else ""
            self._find_databases(keyword)
            return True
        
        # 检查findsql命令
        if first_word == 'findsql':
            keyword = cmd_parts[1].strip().rstrip(';').strip() if len(cmd_parts) > 1 else ""
            self.shortcut_executor.find_shortcuts(keyword)
            return True
            

        
        # 检查数据导出命令 (load to)
        if command.lower().startswith('load to '):
            self._handle_load_to(command)
            return True
        
        # 检查数据导入命令 (load from)
        if command.lower().startswith('load from '):
            self._handle_load_from(command)
            return True
        
        # 1. 检查是否为SQL文件执行命令（以@开头）

        if command.startswith('@'):
            filepath = command[1:].strip()
            self.sql_executor.execute_file(filepath)
            return True
        
        # 2. 检查是否为内置命令
        if self.builtin_commands.is_builtin_command(command):
            self.builtin_commands.execute(command)
            return True
        
        # 3. 检查是否为快捷SQL
        if self.shortcut_executor.is_shortcut(command):
            self.shortcut_executor.execute(command)
            return True
        
        # 4. 验证是否为有效的SQL或未知命令
        if self._is_likely_invalid_command(command):
            first_word = command.split()[0].lower() if command.split() else ""
            print(f"错误: 未知命令 '{first_word}'")
            print("提示: 输入 'help' 查看可用命令列表")
            
            # 提供相似命令建议
            suggestions = self._get_command_suggestions(first_word)
            if suggestions:
                print(f"您是否想输入: {', '.join(suggestions)}?")
            return True
        
        # 5. 作为普通SQL执行
        self.sql_executor.execute_sql(command)
        return True
    
    def _is_likely_invalid_command(self, command: str) -> bool:
        """
        判断输入是否可能是一个无效的命令
        返回True表示可能是无效命令，False表示可能是有效的SQL
        """
        if not command:
            return False
        
        # 获取第一个单词
        first_word = command.split()[0].lower()
        
        # 常见的 SQL 关键字（开头）
        sql_keywords = {
            'select', 'insert', 'update', 'delete', 'create', 'drop', 'alter',
            'truncate', 'grant', 'revoke', 'commit', 'rollback', 'savepoint',
            'merge', 'call', 'explain', 'analyze', 'with', 'set', 'show',
            'describe', 'use', 'begin', 'declare', 'exec', 'execute', 'kill'
        }
        
        return first_word not in sql_keywords

    def _get_command_suggestions(self, input_word: str) -> List[str]:
        """
        根据输入的错误命令，提供相似的命令建议
        """
        all_commands = [
            'desc', 'gettabsql', 'getviewsql', 'findtab', 'findobj',
            'showsql', 'findsql', 'showdb', 'finddb', 'switch',
            'help', 'clear', 'setformat', 'exit', 'quit',
            'showpdbs', 'switchpdb', 'currentpdb'
        ]
        
        suggestions = []
        
        # 简单的相似度匹配：检查是否包含相同的子串
        for cmd in all_commands:
            # 如果命令包含输入的前几个字符，或输入包含命令的前几个字符
            if (len(input_word) >= 3 and input_word[:3] in cmd) or \
               (len(cmd) >= 3 and cmd[:3] in input_word):
                suggestions.append(cmd)
        
        return suggestions[:3]  # 最多返回3个建议
    
    def _switch_database(self) -> None:
        """切换数据库连接"""
        print("\n========== 可用的数据库连接 ==========\n")
        
        # 按类型分组
        db_groups = {}
        for db in self.databases:
            db_type = db.get('type', 'unknown').lower()
            if db_type == 'postgres':
                db_type = 'postgresql'
            if db_type not in db_groups:
                db_groups[db_type] = []
            db_groups[db_type].append(db)
        
        # 按顺序显示各类型
        type_order = ['oracle', 'mysql', 'postgresql']
        type_names = {'oracle': 'Oracle', 'mysql': 'MySQL', 'postgresql': 'PostgreSQL'}
        
        current_db_name = self.conn_manager.get_db_name()
        
        for db_type in type_order:
            if db_type not in db_groups:
                continue
            
            print(f"【{type_names[db_type]}】")
            for db in db_groups[db_type]:
                desc = db.get('description', '')
                priority = db.get('priority', 0)
                priority_info = f"[优先级:{priority}]" if priority != 0 else ""
                current_mark = "*" if db.get('name') == current_db_name else " "
                # 使用显示宽度对齐
                name_padded = pad_to_width(db['name'], 30)
                desc_padded = pad_to_width(desc, 40)
                print(f" {current_mark}[{db['id']}] {name_padded} - {desc_padded} {priority_info}")
            print()
        
        try:
            choice = input("请输入数据库编号（回车取消）: ").strip()
            if not choice:
                return
            
            db_id = int(choice)
            selected_db = next((db for db in self.databases if db['id'] == db_id), None)
            
            if not selected_db:
                print("无效的编号")
                return
            
            # 检查是否有未提交的事务
            check_and_handle_transaction(self.conn_manager)

            # 重新连接
            print(f"正在连接到 {selected_db['name']}...")
            self.conn_manager.connect(selected_db)
            self.formatter.set_display_mode('auto')
            print(f"已连接到: {selected_db['name']}")
            
            # 重新加载快捷SQL
            from .config_loader import ConfigLoader
            
            config_dir = ConfigLoader.get_config_dir()
            config_loader = ConfigLoader(config_dir)
            shortcuts = config_loader.load_shortcuts(selected_db['type'])
            self.shortcut_executor = ShortcutExecutor(shortcuts, self.conn_manager, self.formatter)

            
        except ValueError:
            print("请输入有效的数字编号")
        except KeyboardInterrupt:
            print("\n已取消切换")
        except Exception as e:
            print(f"切换数据库失败: {e}")

    def _switch_database_by_id(self, db_id: int) -> None:
        """根据ID切换数据库"""
        selected_db = next((db for db in self.databases if db['id'] == db_id), None)
        
        if not selected_db:
            print(f"错误: 无效的数据库编号 {db_id}")
            return
        
        try:
            # 检查是否有未提交的事务
            check_and_handle_transaction(self.conn_manager)

            # 连接数据库
            print(f"正在连接到 {selected_db['name']}...")
            self.conn_manager.connect(selected_db)
            self.formatter.set_display_mode('auto')
            print(f"已连接到: {selected_db['name']}")
            
            # 重新加载快捷SQL
            from .config_loader import ConfigLoader
            
            config_dir = ConfigLoader.get_config_dir()
            config_loader = ConfigLoader(config_dir)
            shortcuts = config_loader.load_shortcuts(selected_db['type'])
            self.shortcut_executor = ShortcutExecutor(shortcuts, self.conn_manager, self.formatter)
            print(f"已加载 {len(shortcuts)} 个快捷SQL命令")

            
        except Exception as e:
            print(f"切换数据库失败: {e}")
    
    def _show_databases(self) -> None:
        """显示所有数据库连接（按类型分组）"""
        print("\n========== 已配置的数据库连接 ==========\n")
        
        if not self.databases:
            print("未配置任何数据库连接")
            return
        
        # 按类型分组
        db_groups = {}
        for db in self.databases:
            db_type = db.get('type', 'unknown').lower()
            if db_type == 'postgres':
                db_type = 'postgresql'
            if db_type not in db_groups:
                db_groups[db_type] = []
            db_groups[db_type].append(db)
        
        # 按顺序显示各类型
        type_order = ['oracle', 'mysql', 'postgresql']
        type_names = {'oracle': 'Oracle', 'mysql': 'MySQL', 'postgresql': 'PostgreSQL'}
        
        for db_type in type_order:
            if db_type not in db_groups:
                continue
            
            dbs = db_groups[db_type]
            type_name = type_names.get(db_type, db_type.upper())
            
            print(f"\n=== {type_name} 数据库 ===")
            print()
            
            # 计算列宽
            max_name_len = max(len(db.get('name', '')) for db in dbs)
            max_host_len = max(len(db.get('host', '')) for db in dbs)
            
            # 打印表头
            print(f"{'ID':<4} {'名称':<{max_name_len}} {'主机':<{max_host_len}} {'权重':<6} {'描述'}")
            print("-" * (4 + max_name_len + max_host_len + 6 + 30 + 15))
            
            # 打印数据
            for db in dbs:
                current = " ★" if db.get('name') == self.conn_manager.get_db_name() else "  "
                db_id = f"[{db['id']}]"
                name = db.get('name', '')
                host = db.get('host', '')
                priority = db.get('priority', 0)
                priority_str = str(priority) if priority > 0 else "-"
                desc = db.get('description', '')
                
                print(f"{db_id:<4}{current} {name:<{max_name_len}} {host:<{max_host_len}} {priority_str:<6} {desc}")
        
        print(f"\n共 {len(self.databases)} 个数据库连接")
        print("提示: 使用 'switch' 命令切换数据库，★ 表示当前连接")
    
    def _find_databases(self, keyword: str) -> None:
        """搜索数据库连接（按类型分组）"""
        if not keyword:
            print("用法: finddb <关键字>")
            print("示例: finddb 生产")
            return
        
        # 搜索匹配的数据库
        keyword_lower = keyword.lower()
        matches = []
        
        for db in self.databases:
            # 在名称、类型、主机、描述中搜索
            if (keyword_lower in db.get('name', '').lower() or
                keyword_lower in db.get('type', '').lower() or
                keyword_lower in db.get('host', '').lower() or
                keyword_lower in db.get('description', '').lower()):
                matches.append(db)
        
        if not matches:
            print(f"未找到包含 '{keyword}' 的数据库连接")
            return
        
        print(f"\n========== 搜索结果: '{keyword}' ==========\n")
        
        # 按类型分组
        db_groups = {}
        for db in matches:
            db_type = db.get('type', 'unknown').lower()
            if db_type == 'postgres':
                db_type = 'postgresql'
            if db_type not in db_groups:
                db_groups[db_type] = []
            db_groups[db_type].append(db)
        
        # 按顺序显示各类型
        type_order = ['oracle', 'mysql', 'postgresql']
        type_names = {'oracle': 'Oracle', 'mysql': 'MySQL', 'postgresql': 'PostgreSQL'}
        
        for db_type in type_order:
            if db_type not in db_groups:
                continue
            
            dbs = db_groups[db_type]
            type_name = type_names.get(db_type, db_type.upper())
            
            print(f"\n=== {type_name} 数据库 ===")
            print()
            
            # 计算列宽
            max_name_len = max(len(db.get('name', '')) for db in dbs)
            max_host_len = max(len(db.get('host', '')) for db in dbs)
            
            # 打印表头
            print(f"{'ID':<4} {'名称':<{max_name_len}} {'主机':<{max_host_len}} {'权重':<6} {'描述'}")
            print("-" * (4 + max_name_len + max_host_len + 6 + 30 + 15))
            
            # 打印数据
            for db in dbs:
                current = " ★" if db.get('name') == self.conn_manager.get_db_name() else "  "
                db_id = f"[{db['id']}]"
                name = db.get('name', '')
                host = db.get('host', '')
                priority = db.get('priority', 0)
                priority_str = str(priority) if priority > 0 else "-"
                desc = db.get('description', '')
                
                print(f"{db_id:<4}{current} {name:<{max_name_len}} {host:<{max_host_len}} {priority_str:<6} {desc}")
        
        print(f"\n找到 {len(matches)} 个匹配的数据库连接")


    
    def _save_database_config(self) -> bool:
        """保存数据库配置到文件"""
        try:
            import json
            from .config_loader import ConfigLoader
            
            config_dir = ConfigLoader.get_config_dir()
            config_file = f"{config_dir}/databases.json"
            
            # 构建配置数据
            config_data = {
                "databases": self.databases
            }
            
            # 写入文件
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)
            
            return True
        except Exception as e:
            print(f"保存配置失败: {e}")
            return False
    
    def _handle_load_to(self, command: str) -> None:
        """处理 load to 命令 (数据导出)"""
        # 解析命令：load to <filename> <sql>
        # 支持多行 SQL，需要正确解析
        
        # 使用正则表达式匹配 "load to" 后面的内容
        import re
        
        # 匹配模式：load to + 空格 + 文件名 + 空格 + SQL(可能包含多行)
        match = re.match(r'load\s+to\s+(\S+)\s+(.+)', command, re.IGNORECASE | re.DOTALL)
        
        if not match:
            print("错误：load to 命令格式不正确")
            print("用法：load to <文件名> <查询 SQL>")
            print("示例：load to output.txt select * from users;")
            return
        
        filename = match.group(1).strip()
        sql = match.group(2).strip()
        
        # 移除 SQL 末尾的分号（如果存在）
        if sql.endswith(';'):
            sql = sql[:-1].strip()
        
        if not sql:
            print("错误：缺少 SQL 查询语句")
            print("用法：load to <文件名> <查询 SQL>")
            return
        
        self.data_exporter.export(filename, sql)
    
    def _handle_load_from(self, command: str) -> None:
        """处理 load from 命令 (数据导入)"""
        # 解析命令：load from <filename> insert into <table> [(<columns>)]
        # 支持多行 SQL
        import re
        
        try:
            # 使用正则表达式匹配
            # 模式：load from + 空格 + 文件名 + 空格 + INSERT INTO ...
            match = re.match(r'load\s+from\s+(\S+)\s+(insert\s+into\s+.+)', command, re.IGNORECASE | re.DOTALL)
            
            if not match:
                print("错误：load from 命令格式不正确")
                print("用法：load from <文件名> insert into <表名> [(<列名列表>)]")
                print("示例：load from data.txt insert into users")
                print("示例：load from data.txt insert into users (id, name, email)")
                return
            
            filename = match.group(1).strip()
            sql_part = match.group(2).strip()
            
            # 移除末尾的分号（如果存在）
            if sql_part.endswith(';'):
                sql_part = sql_part[:-1].strip()
            
            # 提取 INSERT INTO 后面的部分
            insert_match = re.match(r'insert\s+into\s+(\S+)(?:\s*\(([^)]+)\))?', sql_part, re.IGNORECASE | re.DOTALL)
            
            if not insert_match:
                print("错误：无法解析 INSERT INTO 语句")
                return
            
            table_name = insert_match.group(1).strip()
            columns_str = insert_match.group(2)
            
            columns = None
            if columns_str:
                # 解析列名列表
                columns = [col.strip() for col in columns_str.split(',')]
            
            if not filename or not table_name:
                print("错误：缺少文件名或表名")
                return
            
            self.data_importer.import_data(filename, table_name, columns)
            
        except Exception as e:
            print(f"解析命令失败：{e}")
            print("用法：load from <文件名> insert into <表名> [(<列名列表>)]")
    
    def _change_directory(self, path: str = None) -> None:
        """改变工作目录"""
        import os
        
        try:
            if path is None:
                # 无参数，切换到用户主目录
                path = os.path.expanduser('~')
            else:
                # 展开 ~ 和环境变量
                path = os.path.expanduser(path)
                path = os.path.expandvars(path)
            
            # 改变目录
            os.chdir(path)
            
            # 显示新的工作目录
            new_dir = os.getcwd()
            print(f"当前目录: {new_dir}")
            
        except FileNotFoundError:
            print(f"错误: 目录不存在: {path}")
        except PermissionError:
            print(f"错误: 没有权限访问目录: {path}")
        except Exception as e:
            print(f"切换目录失败: {e}")
    
    def _execute_shell_command(self, shell_cmd: str) -> None:
        """执行Shell命令"""
        import subprocess
        import os
        import shlex
        
        # 交互式命令列表（需要直接连接终端）
        interactive_commands = {
            'vi', 'vim', 'nvim', 'nano', 'emacs',  # 编辑器
            'less', 'more',                         # 分页器
            'top', 'htop',                          # 系统监控
            'man',                                  # 手册
            'ssh', 'telnet',                        # 远程连接
            'python', 'python3', 'ipython',         # 交互式解释器
            'mysql', 'psql', 'sqlplus',             # 数据库客户端
            'ftp', 'sftp'                           # 文件传输
        }
        
        try:
            # 提取命令的第一个单词（命令名）
            try:
                # 尝试使用shlex解析（处理引号等）
                parts = shlex.split(shell_cmd)
                cmd_name = os.path.basename(parts[0]) if parts else ''
            except:
                # 如果解析失败，使用简单分割
                cmd_name = shell_cmd.split()[0] if shell_cmd.split() else ''
                cmd_name = os.path.basename(cmd_name)
            
            # 检查是否是交互式命令
            is_interactive = cmd_name.lower() in interactive_commands
            
            if is_interactive:
                # 交互式命令：直接连接到终端
                print(f"执行交互式命令: {shell_cmd}")
                result = subprocess.call(
                    shell_cmd,
                    shell=True,
                    cwd=os.getcwd()
                )
                
                # 只显示非零返回码
                if result != 0:
                    print(f"\n命令执行失败，返回码: {result}")
            else:
                # 非交互式命令：捕获输出
                result = subprocess.run(
                    shell_cmd,
                    shell=True,
                    capture_output=True,
                    text=True,
                    cwd=os.getcwd()
                )
                
                # 输出标准输出
                if result.stdout:
                    print(result.stdout, end='')
                
                # 输出标准错误
                if result.stderr:
                    print(result.stderr, end='')
                
                # 如果命令执行失败，显示返回码
                if result.returncode != 0:
                    print(f"\n命令执行失败，返回码: {result.returncode}")
                    
        except Exception as e:
            print(f"执行Shell命令失败: {e}")

